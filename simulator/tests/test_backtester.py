"""Unit tests for EventDrivenBacktester and VectorizedBacktester."""

from datetime import datetime, timedelta, timezone

import pytest

from backend.models.backtest import BacktestConfig
from backend.models.market_data import OHLCVBar
from backend.services.backtester import (
    BacktestValidationError,
    EventDrivenBacktester,
    VectorizedBacktester,
)


def _bars_from_ohlc(rows: list[tuple[float, float, float, float]]) -> list[OHLCVBar]:
    base = datetime(2024, 1, 1, tzinfo=timezone.utc)
    result: list[OHLCVBar] = []
    for i, (o, h, l, c) in enumerate(rows):
        dt = base + timedelta(days=i)
        result.append(
            OHLCVBar(
                timestamp=int(dt.timestamp()),
                time=dt.strftime("%Y-%m-%d"),
                open=o,
                high=h,
                low=l,
                close=c,
                volume=10_000,
            )
        )
    return result


def test_event_driven_next_open_prevents_lookahead_and_computes_exact_pnl() -> None:
    # Bar 0: signal=1 -> queued for Bar 1 open (100.0)
    # Bar 1: enter at 100.0, Bar 2: signal=0 -> queued for Bar 3 open (120.0)
    bars = _bars_from_ohlc(
        [
            (95.0, 98.0, 94.0, 97.0),
            (100.0, 106.0, 99.0, 105.0),
            (105.0, 118.0, 104.0, 115.0),
            (120.0, 122.0, 118.0, 119.0),
        ]
    )
    signals = [1, None, 0, None]
    cfg = BacktestConfig(
        initial_capital=10_000.0,
        commission_bps=10.0,  # 0.1%
        slippage_bps=50.0,    # 0.5%
        fixed_commission=0.0,
        position_sizing="percent_equity",
        position_size_value=1.0,
        allow_fractional_shares=True,
    )

    res = EventDrivenBacktester().run(bars, signals, cfg)
    assert len(res.trades) == 1
    trade = res.trades[0]
    assert trade.side == "long"
    assert trade.entry_time == "2024-01-02"
    assert trade.exit_time == "2024-01-04"
    assert trade.entry_price == pytest.approx(100.0 * 1.005)
    assert trade.exit_price == pytest.approx(120.0 * 0.995)

    qty = (10_000.0 / 1.001) / (100.0 * 1.005)
    assert trade.quantity == pytest.approx(qty)
    assert res.open_position is None
    assert res.metrics.final_equity == pytest.approx(10_000.0 + trade.net_pnl)

    # Zero look-ahead check: changing Bar 3 high/low/close cannot alter equity at Bar 0..2.
    modified_bars = list(bars)
    modified_bars[3] = OHLCVBar(
        timestamp=bars[3].timestamp,
        time=bars[3].time,
        open=bars[3].open,
        high=999.0,
        low=1.0,
        close=500.0,
        volume=10_000,
    )
    res_mod = EventDrivenBacktester().run(modified_bars, signals, cfg)
    for i in range(3):
        assert res_mod.equity_curve[i].equity == pytest.approx(res.equity_curve[i].equity)


def test_stop_loss_gap_through_take_profit_and_reentry_block() -> None:
    # Bar 0: signal=1 -> enters Bar 1 open (100).
    # Bar 2: gaps down to open=88 (below 5% SL=95) -> fills at 88, blocks re-entry while signal stays 1.
    # Bar 3: signal=0 clears block; Bar 4: signal=1 re-enters at Bar 5 open (100).
    # Bar 6: hits 10% TP (110).
    bars = _bars_from_ohlc(
        [
            (99.0, 101.0, 98.0, 100.0),
            (100.0, 102.0, 99.0, 101.0),
            (88.0, 92.0, 87.0, 90.0),
            (91.0, 93.0, 90.0, 92.0),
            (95.0, 98.0, 94.0, 97.0),
            (100.0, 105.0, 99.0, 104.0),
            (105.0, 112.0, 104.0, 111.0),
        ]
    )
    signals = [1, 1, 1, 0, 1, None, None]
    cfg = BacktestConfig(
        initial_capital=10_000.0,
        commission_bps=0.0,
        slippage_bps=0.0,
        stop_loss_pct=0.05,
        take_profit_pct=0.10,
    )

    res = EventDrivenBacktester().run(bars, signals, cfg)
    assert len(res.trades) == 2
    assert res.trades[0].exit_reason == "stop_loss"
    assert res.trades[0].exit_price == pytest.approx(88.0)
    assert res.trades[0].exit_time == "2024-01-03"

    # Blocked on Bar 3 while signal stayed 1, re-entered only after Bar 3's 0 -> Bar 4's 1.
    assert res.trades[1].entry_time == "2024-01-06"
    assert res.trades[1].exit_reason == "take_profit"
    assert res.trades[1].exit_price == pytest.approx(110.0)


def test_short_selling_and_position_reversal() -> None:
    bars = _bars_from_ohlc(
        [
            (100.0, 101.0, 99.0, 100.0),
            (100.0, 102.0, 95.0, 96.0),
            (96.0, 97.0, 88.0, 90.0),
            (90.0, 95.0, 89.0, 94.0),
            (94.0, 102.0, 93.0, 100.0),
        ]
    )
    # Short at Bar 1 open (100), reverse to Long at Bar 3 open (90).
    signals = [-1, None, 1, None, 0]

    # When allow_short=False, -1 means flat (no short trade).
    res_long_only = EventDrivenBacktester().run(
        bars,
        signals,
        BacktestConfig(initial_capital=10_000.0, commission_bps=0.0, slippage_bps=0.0, allow_short=False),
    )
    assert all(t.side != "short" for t in res_long_only.trades)

    res_short = EventDrivenBacktester().run(
        bars,
        signals,
        BacktestConfig(initial_capital=10_000.0, commission_bps=0.0, slippage_bps=0.0, allow_short=True),
    )
    assert len(res_short.trades) == 1
    assert res_short.trades[0].side == "short"
    assert res_short.trades[0].exit_reason == "reversal"
    assert res_short.trades[0].net_pnl == pytest.approx(1000.0)  # (100 - 90) * 100 shares
    assert res_short.open_position is not None
    assert res_short.open_position.side == "long"
    assert res_short.open_position.entry_price == pytest.approx(90.0)


def test_event_driven_and_vectorized_parity_with_warmup() -> None:
    bars = _bars_from_ohlc(
        [
            (90.0, 92.0, 89.0, 91.0),    # warmup 0
            (91.0, 93.0, 90.0, 92.0),    # warmup 1
            (100.0, 102.0, 99.0, 101.0), # eval 0 -> signal 1
            (102.0, 108.0, 101.0, 107.0),
            (107.0, 112.0, 106.0, 110.0),
            (110.0, 111.0, 103.0, 104.0), # signal -1 -> reverse at next open
            (104.0, 105.0, 97.0, 98.0),
            (98.0, 99.0, 92.0, 93.0),     # signal 0 -> exit at next open
            (94.0, 96.0, 93.0, 95.0),
        ]
    )
    # Warmup signals must be ignored; eval starts at index 2.
    signals = [1, 1, 1, None, None, -1, None, 0, None]
    cfg = BacktestConfig(
        initial_capital=10_000.0,
        commission_bps=12.0,
        slippage_bps=8.0,
        fixed_commission=1.5,
        allow_short=True,
        warmup_bars=2,
    )

    evt = EventDrivenBacktester().run(bars, signals, cfg)
    vec = VectorizedBacktester().run(bars, signals, cfg)

    assert evt.evaluation_bars == 7
    assert vec.evaluation_bars == 7
    assert evt.evaluation_start == "2024-01-03"
    assert vec.evaluation_start == "2024-01-03"

    for e_pt, v_pt in zip(evt.equity_curve, vec.equity_curve):
        assert e_pt.equity == pytest.approx(v_pt.equity, rel=1e-9, abs=1e-9)
        assert e_pt.drawdown_pct == pytest.approx(v_pt.drawdown_pct, rel=1e-9, abs=1e-9)

    assert evt.metrics.final_equity == pytest.approx(vec.metrics.final_equity, rel=1e-9)
    assert evt.metrics.total_commissions == pytest.approx(vec.metrics.total_commissions, rel=1e-9)
    assert evt.metrics.total_slippage_cost == pytest.approx(vec.metrics.total_slippage_cost, rel=1e-9)
    assert evt.metrics.sharpe_ratio == pytest.approx(vec.metrics.sharpe_ratio, rel=1e-9)


def test_backtest_validation_rejects_mismatched_lengths() -> None:
    bars = _bars_from_ohlc([(100, 101, 99, 100), (101, 102, 100, 101)])
    with pytest.raises(BacktestValidationError):
        EventDrivenBacktester().run(bars, [1])
    with pytest.raises(BacktestValidationError):
        EventDrivenBacktester().run(bars, [1, 0], BacktestConfig(warmup_bars=2))
    with pytest.raises(BacktestValidationError, match="EventDrivenBacktester"):
        VectorizedBacktester().run(bars, [1, 0], BacktestConfig(stop_loss_pct=0.05))
    with pytest.raises(BacktestValidationError, match="percent_equity"):
        VectorizedBacktester().run(bars, [1, 0], BacktestConfig(position_sizing="fixed_shares", position_size_value=10))


def test_trailing_stop_and_position_sizing_modes() -> None:
    # Bar 0: signal=1 -> enter Bar 1 open (100), Bar 2 rallies to high=125, Bar 3 drops to low=110 (below 10% trailing stop 112.5).
    bars = _bars_from_ohlc(
        [
            (98.0, 100.0, 97.0, 99.0),
            (100.0, 105.0, 99.0, 104.0),
            (104.0, 125.0, 103.0, 120.0),
            (118.0, 119.0, 110.0, 111.0),
            (111.0, 112.0, 109.0, 110.0),
        ]
    )
    signals = [1, None, None, None, None]

    res_tsl = EventDrivenBacktester().run(
        bars,
        signals,
        BacktestConfig(
            initial_capital=10_000.0,
            commission_bps=0.0,
            slippage_bps=0.0,
            trailing_stop_pct=0.10,
            position_sizing="fixed_shares",
            position_size_value=15.0,
            allow_fractional_shares=False,
        ),
    )
    assert len(res_tsl.trades) == 1
    assert res_tsl.trades[0].quantity == 15.0
    assert res_tsl.trades[0].exit_reason == "trailing_stop"
    assert res_tsl.trades[0].exit_price == pytest.approx(125.0 * 0.90)

    # ATR risk sizing with warmup bars so ATR is defined at first eval bar.
    atr_bars = _bars_from_ohlc([(100.0 + i, 103.0 + i, 99.0 + i, 101.0 + i) for i in range(10)])
    atr_signals = [None] * 5 + [1, None, None, 0, None]
    res_atr = EventDrivenBacktester().run(
        atr_bars,
        atr_signals,
        BacktestConfig(
            initial_capital=10_000.0,
            commission_bps=0.0,
            slippage_bps=0.0,
            position_sizing="atr_risk",
            position_size_value=0.02,
            atr_period=3,
            warmup_bars=5,
            allow_fractional_shares=False,
        ),
    )
    assert len(res_atr.trades) == 1
    assert res_atr.trades[0].quantity >= 1.0
    assert res_atr.trades[0].quantity == int(res_atr.trades[0].quantity)

