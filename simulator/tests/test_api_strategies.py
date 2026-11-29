"""FastAPI integration tests for Phase 3 indicator, strategy, backtest, compare, and sweep routes."""

import math
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
from fastapi.testclient import TestClient

from backend.api.backtest_routes import get_strategy_runner
from backend.api.indicator_routes import get_strategy_runner as get_ind_runner
from backend.api.strategy_routes import get_strategy_registry
from backend.config import Settings
from backend.main import create_app
from backend.services.cache import MarketDataCache
from backend.services.market_data import MarketDataService
from backend.services.strategy_runner import StrategyRegistry, StrategyRunnerService


class _FakeTicker:
    def history(self, **kwargs) -> pd.DataFrame:
        dates = pd.date_range("2024-01-01", periods=120, freq="D", tz="UTC")
        closes = [100.0 + math.sin(i * 0.25) * 10.0 + i * 0.3 for i in range(120)]
        return pd.DataFrame(
            {
                "Open": [c - 0.4 for c in closes],
                "High": [c + 1.0 for c in closes],
                "Low": [c - 1.0 for c in closes],
                "Close": closes,
                "Volume": [100_000 + i * 100 for i in range(120)],
            },
            index=dates,
        )


def _make_client(tmp_path: Path) -> TestClient:
    settings = Settings(
        data_dir=tmp_path,
        cache_db_path=tmp_path / "phase3_test.sqlite3",
    )
    app = create_app(settings)
    cache = MarketDataCache(settings.cache_db_path)
    market_data = MarketDataService(
        settings=settings,
        cache=cache,
        ticker_factory=lambda _: _FakeTicker(),
        now_fn=lambda: datetime(2024, 6, 1, tzinfo=timezone.utc),
    )
    registry = StrategyRegistry()
    runner = StrategyRunnerService(market_data_service=market_data, registry=registry)

    app.dependency_overrides[get_strategy_registry] = lambda: registry
    app.dependency_overrides[get_strategy_runner] = lambda: runner
    app.dependency_overrides[get_ind_runner] = lambda: runner
    return TestClient(app)


def test_indicator_and_strategy_catalog_endpoints(tmp_path: Path) -> None:
    with _make_client(tmp_path) as client:
        ind_list = client.get("/api/indicators")
        assert ind_list.status_code == 200
        assert any(i["id"] == "rsi" for i in ind_list.json())

        computed = client.post(
            "/api/indicators/compute",
            json={
                "symbol": "AAPL",
                "interval": "1d",
                "start": "2024-03-01",
                "end": "2024-04-20",
                "warmup_bars": 20,
                "indicators": [{"id": "ema", "params": {"period": 10}, "alias": "ema10"}],
            },
        )
        assert computed.status_code == 200
        body = computed.json()
        assert body["warmup_bars"] == 20
        assert body["indicators"][0]["key"] == "ema10"
        assert len(body["indicators"][0]["series"]["value"]) == len(body["bars"])

        strategies = client.get("/api/strategies")
        assert strategies.status_code == 200
        strat_ids = {s["id"] for s in strategies.json()}
        assert {
            "ma_crossover",
            "rsi_mean_reversion",
            "bollinger_bands",
            "macd_momentum",
            "supertrend_trend",
            "custom_rules",
        }.issubset(strat_ids)

        one = client.get("/api/strategies/ma_crossover")
        assert one.status_code == 200
        assert client.get("/api/strategies/nonexistent").status_code == 404


def test_backtest_run_preset_and_custom_rules(tmp_path: Path) -> None:
    with _make_client(tmp_path) as client:
        preset_resp = client.post(
            "/api/backtest/run",
            json={
                "symbol": "AAPL",
                "interval": "1d",
                "start": "2024-02-15",
                "end": "2024-04-25",
                "strategy_id": "ma_crossover",
                "params": {"ma_type": "ema", "fast_period": 5, "slow_period": 15},
                "extra_indicators": [{"id": "rsi", "params": {"period": 14}}],
                "engine": "event_driven",
                "config": {"initial_capital": 10000, "allow_short": True},
            },
        )
        assert preset_resp.status_code == 200
        data = preset_resp.json()
        assert data["result"]["engine"] == "event_driven"
        assert data["result"]["warmup_bars"] >= 15
        assert len(data["indicators"]) == 3  # fast_ma, slow_ma, rsi_14
        assert len(data["signals"]) == len(data["bars"])
        assert data["result"]["metrics"]["total_trades"] >= 1

        # Custom rule DSL run.
        custom_resp = client.post(
            "/api/backtest/run",
            json={
                "symbol": "AAPL",
                "interval": "1d",
                "start": "2024-02-15",
                "end": "2024-04-25",
                "strategy_id": "custom_rules",
                "custom_rules": {
                    "indicators": [
                        {"id": "rsi", "params": {"period": 10}, "alias": "rsi10"}
                    ],
                    "entry_long": {
                        "logic": "all",
                        "conditions": [
                            {
                                "left": {"kind": "indicator", "indicator_key": "rsi10", "output": "value"},
                                "operator": "lt",
                                "right": {"kind": "constant", "value": 45.0},
                            }
                        ],
                    },
                    "exit_long": {
                        "logic": "all",
                        "conditions": [
                            {
                                "left": {"kind": "indicator", "indicator_key": "rsi10", "output": "value"},
                                "operator": "gt",
                                "right": {"kind": "constant", "value": 60.0},
                            }
                        ],
                    },
                },
            },
        )
        assert custom_resp.status_code == 200
        assert custom_resp.json()["strategy_id"] == "custom_rules"


def test_compare_and_parameter_sweep_endpoints(tmp_path: Path) -> None:
    with _make_client(tmp_path) as client:
        cmp_resp = client.post(
            "/api/backtest/compare",
            json={
                "symbol": "AAPL",
                "interval": "1d",
                "start": "2024-02-20",
                "end": "2024-04-25",
                "runs": [
                    {"label": "EMA 5/15", "strategy_id": "ma_crossover", "params": {"fast_period": 5, "slow_period": 15}},
                    {"label": "RSI 14", "strategy_id": "rsi_mean_reversion", "params": {"period": 14}},
                    {"label": "Supertrend", "strategy_id": "supertrend_trend", "params": {"period": 10, "multiplier": 2.5}},
                ],
            },
        )
        assert cmp_resp.status_code == 200
        cmp_data = cmp_resp.json()
        assert len(cmp_data["runs"]) == 3
        assert [r["label"] for r in cmp_data["runs"]] == ["EMA 5/15", "RSI 14", "Supertrend"]

        # Sweep includes fast=15, slow=15 (invalid pair) which should be skipped cleanly.
        sweep_resp = client.post(
            "/api/backtest/sweep",
            json={
                "symbol": "AAPL",
                "interval": "1d",
                "start": "2024-02-20",
                "end": "2024-04-25",
                "strategy_id": "ma_crossover",
                "base_params": {"ma_type": "sma"},
                "param_grid": {
                    "fast_period": [5, 10, 15],
                    "slow_period": [15, 25],
                },
                "engine": "vectorized",
                "sort_by": "total_return_pct",
            },
        )
        assert sweep_resp.status_code == 200
        sweep = sweep_resp.json()
        # Valid combinations: (5,15), (5,25), (10,15), (10,25), (15,25) => 5 combinations.
        assert sweep["total_combinations"] == 5
        returns = [r["metrics"]["total_return_pct"] for r in sweep["results"]]
        assert returns == sorted(returns, reverse=True)

        # Vectorized sweep with stop_loss_pct returns 400 validation error.
        bad_sweep = client.post(
            "/api/backtest/sweep",
            json={
                "symbol": "AAPL",
                "interval": "1d",
                "start": "2024-02-20",
                "end": "2024-04-25",
                "strategy_id": "ma_crossover",
                "param_grid": {"fast_period": [5], "slow_period": [15]},
                "engine": "vectorized",
                "config": {"stop_loss_pct": 0.05},
            },
        )
        assert bad_sweep.status_code == 400
