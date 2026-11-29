"""Integration tests for Phase 4 WebSocket live replay and built SPA serving."""

import math
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from backend.config import Settings
from backend.main import create_app
from backend.services.cache import MarketDataCache
from backend.services.market_data import MarketDataService
from backend.services.strategy_runner import StrategyRegistry, StrategyRunnerService


class _FakeTicker:
    def history(self, **kwargs) -> pd.DataFrame:
        dates = pd.date_range("2024-01-01", periods=60, freq="D", tz="UTC")
        closes = [100.0 + math.sin(i * 0.35) * 10.0 + i * 0.35 for i in range(60)]
        return pd.DataFrame(
            {
                "Open": [c - 0.3 for c in closes],
                "High": [c + 1.0 for c in closes],
                "Low": [c - 1.0 for c in closes],
                "Close": closes,
                "Volume": [50_000 + i * 100 for i in range(60)],
            },
            index=dates,
        )


def test_spa_root_and_built_assets_served(tmp_path: Path) -> None:
    settings = Settings(
        data_dir=tmp_path,
        cache_db_path=tmp_path / "spa_test.sqlite3",
    )
    app = create_app(settings)
    with TestClient(app) as client:
        resp = client.get("/")
        assert resp.status_code == 200
        assert "text/html" in resp.headers.get("content-type", "")
        assert "Quant Trading Simulator" in resp.text


def test_websocket_replay_matches_batch_backtest(tmp_path: Path) -> None:
    settings = Settings(
        data_dir=tmp_path,
        cache_db_path=tmp_path / "ws_parity.sqlite3",
    )
    app = create_app(settings)

    with TestClient(app) as client:
        # Inject mocked runner after lifespan sets up app.state.
        cache = MarketDataCache(settings.cache_db_path)
        market_data = MarketDataService(
            settings=settings,
            cache=cache,
            ticker_factory=lambda _: _FakeTicker(),
            now_fn=lambda: datetime(2024, 4, 1, tzinfo=timezone.utc),
        )
        runner = StrategyRunnerService(
            market_data_service=market_data,
            registry=StrategyRegistry(),
        )
        app.state.strategy_runner = runner

        payload = {
            "symbol": "AAPL",
            "interval": "1d",
            "start": "2024-02-01",
            "end": "2024-02-28",
            "strategy_id": "ma_crossover",
            "params": {"ma_type": "ema", "fast_period": 5, "slow_period": 12},
            "extra_indicators": [{"id": "rsi", "params": {"period": 14}}],
            "config": {"initial_capital": 10000, "commission_bps": 10, "slippage_bps": 5},
        }

        batch_resp = client.post("/api/backtest/run", json=payload)
        assert batch_resp.status_code == 200
        batch_final_equity = batch_resp.json()["result"]["metrics"]["final_equity"]
        eval_bars_count = batch_resp.json()["result"]["evaluation_bars"]

        with client.websocket_connect("/ws/simulate") as ws:
            # Play before start triggers error cleanly.
            ws.send_json({"action": "play"})
            err = ws.receive_json()
            assert err["type"] == "error"

            ws.send_json(
                {
                    "action": "start",
                    "payload": {**payload, "speed_ms": 10, "auto_play": False},
                }
            )
            init_msg = ws.receive_json()
            assert init_msg["type"] == "init"
            assert init_msg["total_eval_bars"] == eval_bars_count
            assert len(init_msg["warmup"]) >= 12

            # Step 3 bars manually.
            ws.send_json({"action": "step", "count": 3})
            ticks = [ws.receive_json() for _ in range(3)]
            assert [t["eval_index"] for t in ticks] == [0, 1, 2]
            assert "rsi_14" in ticks[0]["indicators"]

            # Seek to bar 10.
            ws.send_json({"action": "seek", "bar_index": 10})
            snap = ws.receive_json()
            assert snap["type"] == "snapshot"
            assert snap["eval_index"] == 10
            assert len(snap["bars"]) == 10

            # Play remaining bars until complete.
            ws.send_json({"action": "play"})
            complete_msg = None
            while True:
                msg = ws.receive_json()
                if msg["type"] == "complete":
                    complete_msg = msg
                    break

            assert complete_msg is not None
            assert complete_msg["metrics"]["final_equity"] == pytest.approx(
                batch_final_equity, rel=1e-9
            )
