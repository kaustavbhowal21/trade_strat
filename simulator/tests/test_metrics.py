"""Unit tests for PerformanceMetrics and end-to-end Phase 2 integration."""

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd
import pytest

from backend.config import Settings
from backend.models.backtest import BacktestConfig, EquityPoint, IndicatorConfig, TradeRecord
from backend.services.backtester import EventDrivenBacktester
from backend.services.cache import MarketDataCache
from backend.services.indicators import bars_to_dataframe, compute_indicators_map
from backend.services.market_data import MarketDataService
from backend.services.metrics import compute_performance_metrics


def test_metrics_hand_calculated_drawdown_trades_and_monthly_returns() -> None:
    curve = [
        EquityPoint(timestamp=1_704_067_200, time="2024-01-15", equity=11_000.0, cash=0.0, position_qty=10.0, close=110.0, benchmark_equity=10_500.0, drawdown_pct=0.0),
        EquityPoint(timestamp=1_705_276_800, time="2024-01-29", equity=8_800.0, cash=0.0, position_qty=10.0, close=88.0, benchmark_equity=9_500.0, drawdown_pct=-20.0),
        EquityPoint(timestamp=1_706_832_000, time="2024-02-02", equity=9_900.0, cash=0.0, position_qty=10.0, close=99.0, benchmark_equity=10_000.0, drawdown_pct=-10.0),
        EquityPoint(timestamp=1_708_041_600, time="2024-02-16", equity=12_100.0, cash=12_100.0, position_qty=0.0, close=121.0, benchmark_equity=11_000.0, drawdown_pct=0.0),
    ]
    trades = [
        TradeRecord(
            trade_id=1, side="long", entry_timestamp=1, entry_time="2024-01-15", entry_price=100.0,
            exit_timestamp=2, exit_time="2024-01-29", exit_price=90.0, quantity=10.0,
            gross_pnl=-100.0, commission_paid=5.0, slippage_cost=2.0, net_pnl=-105.0,
            return_pct=-10.5, holding_bars=1, exit_reason="stop_loss",
        ),
        TradeRecord(
            trade_id=2, side="long", entry_timestamp=3, entry_time="2024-02-02", entry_price=100.0,
            exit_timestamp=4, exit_time="2024-02-16", exit_price=122.0, quantity=10.0,
            gross_pnl=220.0, commission_paid=5.0, slippage_cost=2.0, net_pnl=215.0,
            return_pct=21.5, holding_bars=1, exit_reason="signal",
        ),
        TradeRecord(
            trade_id=3, side="long", entry_timestamp=4, exit_timestamp=5, entry_time="2024-02-16",
            exit_time="2024-02-16", entry_price=100.0, exit_price=111.0, quantity=10.0,
            gross_pnl=110.0, commission_paid=5.0, slippage_cost=1.0, net_pnl=105.0,
            return_pct=10.5, holding_bars=1, exit_reason="take_profit",
        ),
    ]

    metrics = compute_performance_metrics(
        initial_capital=10_000.0,
        equity_curve=curve,
        trades=trades,
        interval="1d",
    )

    assert metrics.total_return_pct == pytest.approx(21.0)
    assert metrics.benchmark_return_pct == pytest.approx(10.0)
    assert metrics.excess_return_pct == pytest.approx(11.0)
    assert metrics.max_drawdown_pct == pytest.approx(20.0)
    assert metrics.max_drawdown_duration_bars == 2  # Jan 29 & Feb 02 underwater
    assert metrics.total_trades == 3
    assert metrics.winning_trades == 2
    assert metrics.losing_trades == 1
    assert metrics.win_rate_pct == pytest.approx(200.0 / 3.0)
    assert metrics.profit_factor == pytest.approx((215.0 + 105.0) / 105.0)
    assert metrics.expectancy == pytest.approx((215.0 + 105.0 - 105.0) / 3.0)
    assert metrics.max_consecutive_wins == 2
    assert metrics.max_consecutive_losses == 1
    assert metrics.exposure_pct == pytest.approx(75.0)

    # Monthly compounding check: Jan (10000->8800 = -12%), Feb (8800->12100 = +37.5%).
    assert [(m.year, m.month) for m in metrics.monthly_returns] == [(2024, 1), (2024, 2)]
    assert metrics.monthly_returns[0].return_pct == pytest.approx(-12.0)
    assert metrics.monthly_returns[1].return_pct == pytest.approx(37.5)

    # Strict JSON safety (no NaN / Inf).
    json.loads(metrics.model_dump_json())


def test_metrics_handles_empty_or_flat_curves_safely() -> None:
    empty_metrics = compute_performance_metrics(
        initial_capital=10_000.0,
        equity_curve=[],
        trades=[],
    )
    assert empty_metrics.total_return_pct == 0.0
    assert empty_metrics.sharpe_ratio == 0.0
    json.loads(empty_metrics.model_dump_json())


def test_phase1_and_phase2_pipeline_integration(tmp_path: Path) -> None:
    class _FakeTicker:
        def history(self, **kwargs) -> pd.DataFrame:
            dates = pd.date_range("2024-01-01", periods=40, freq="D", tz="UTC")
            closes = [100.0 + (i if i < 20 else 40 - i) for i in range(40)]
            return pd.DataFrame(
                {
                    "Open": [c - 0.5 for c in closes],
                    "High": [c + 1.0 for c in closes],
                    "Low": [c - 1.0 for c in closes],
                    "Close": closes,
                    "Volume": [50_000 for _ in closes],
                },
                index=dates,
            )

    settings = Settings(data_dir=tmp_path, cache_db_path=tmp_path / "int.sqlite3")
    svc = MarketDataService(
        settings=settings,
        cache=MarketDataCache(settings.cache_db_path),
        ticker_factory=lambda _: _FakeTicker(),
        now_fn=lambda: datetime(2024, 3, 1, tzinfo=timezone.utc),
    )

    data = svc.fetch_ohlcv("AAPL", interval="1d", start="2024-01-11", end="2024-02-09", warmup_bars=10)
    assert data.warmup_bars == 10

    df = bars_to_dataframe(data.bars)
    ind_map = compute_indicators_map(
        df,
        [
            IndicatorConfig(id="sma", params={"period": 3}, alias="fast"),
            IndicatorConfig(id="sma", params={"period": 8}, alias="slow"),
        ],
    )
    fast = ind_map["fast"]["value"]
    slow = ind_map["slow"]["value"]
    signals = [
        None if (pd.isna(f) or pd.isna(s)) else (1 if f > s else 0)
        for f, s in zip(fast, slow)
    ]

    result = EventDrivenBacktester().run(
        data.bars,
        signals,
        BacktestConfig(initial_capital=10_000.0, warmup_bars=data.warmup_bars),
    )
    assert result.evaluation_bars == 30
    assert result.metrics.total_trades >= 1
    json.loads(result.model_dump_json())
