"""Integration tests for /ws/manual-trade WebSocket simulation endpoint."""

from __future__ import annotations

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


class _FakeIntradayTicker:
    def history(self, **kwargs) -> pd.DataFrame:
        dates = pd.date_range("2024-02-01T00:00:00Z", periods=100, freq="h", tz="UTC")
        closes = [100.0 + math.sin(i * 0.25) * 4.0 + i * 0.2 for i in range(100)]
        return pd.DataFrame(
            {
                "Open": [c - 0.2 for c in closes],
                "High": [c + 0.6 for c in closes],
                "Low": [c - 0.6 for c in closes],
                "Close": closes,
                "Volume": [12_000 + i * 50 for i in range(100)],
            },
            index=dates,
        )


def test_websocket_manual_trading_lifecycle_and_stop(tmp_path: Path) -> None:
    settings = Settings(
        data_dir=tmp_path,
        cache_db_path=tmp_path / "manual_ws.sqlite3",
    )
    app = create_app(settings)

    with TestClient(app) as client:
        cache = MarketDataCache(settings.cache_db_path)
        market_data = MarketDataService(
            settings=settings,
            cache=cache,
            ticker_factory=lambda _: _FakeIntradayTicker(),
            now_fn=lambda: datetime(2024, 2, 10, tzinfo=timezone.utc),
        )
        app.state.strategy_runner = StrategyRunnerService(
            market_data_service=market_data,
            registry=StrategyRegistry(),
        )

        with client.websocket_connect("/ws/manual-trade") as ws:
            ws.send_json(
                {
                    "action": "start",
                    "close_on_stop": True,
                    "payload": {
                        "symbol": "AAPL",
                        "interval": "1h",
                        "start": "2024-02-03T12:00:00Z",
                        "end": "2024-02-05T03:00:00Z",
                        "extra_indicators": [{"id": "rsi", "params": {"period": 14}}],
                        "config": {
                            "initial_capital": 10_000.0,
                            "commission_bps": 10.0,
                            "slippage_bps": 5.0,
                            "allow_short": False,
                            "allow_fractional_shares": True,
                        },
                        "market_speed_sec": 3600,
                        "skip_market_gaps": True,
                        "auto_play": False,
                    },
                }
            )

            init_msg = ws.receive_json()
            assert init_msg["type"] == "init"
            assert init_msg["symbol"] == "AAPL"
            assert init_msg["seconds_per_bar"] == 3600
            assert init_msg["total_eval_bars"] > 10

            # Bar 0 revealed immediately
            bar0_tick = ws.receive_json()
            assert bar0_tick["type"] == "tick"
            assert bar0_tick["eval_index"] == 1
            assert len(bar0_tick["bars"]) == 1

            # Illegal sell when holding 0 shares -> order_rejected
            ws.send_json({"action": "sell", "quantity": 5})
            rej = ws.receive_json()
            assert rej["type"] == "order_rejected"
            assert rej["code"] == "SHORT_DISABLED"

            # Illegal oversized buy -> order_rejected
            ws.send_json({"action": "buy", "quantity": 5000})
            rej2 = ws.receive_json()
            assert rej2["type"] == "order_rejected"
            assert rej2["code"] == "INSUFFICIENT_FUNDS"

            # Valid buy of 15 shares
            ws.send_json({"action": "buy", "quantity": 15})
            ack = ws.receive_json()
            assert ack["type"] == "order_filled"
            assert ack["execution"]["side"] == "BUY"
            assert ack["portfolio"]["position_qty"] == pytest.approx(15.0)
            assert ack["portfolio"]["cash"] < 10_000.0

            # Change speed to 12h/s and step 4 candles
            ws.send_json({"action": "set_speed", "market_speed_sec": 43200})
            ws.send_json({"action": "step", "count": 4})
            step_tick = ws.receive_json()
            assert step_tick["type"] == "tick"
            assert step_tick["eval_index"] == 5
            assert len(step_tick["bars"]) == 4

            # Add an indicator mid-session
            ws.send_json(
                {
                    "action": "update_indicators",
                    "extra_indicators": [
                        {"id": "rsi", "params": {"period": 14}},
                        {"id": "sma", "params": {"period": 10}},
                    ],
                }
            )
            ind_upd = ws.receive_json()
            assert ind_upd["type"] == "indicators_updated"
            assert len(ind_upd["indicator_meta"]) == 2

            # Stop early with close_on_stop=True
            ws.send_json({"action": "stop", "close_on_stop": True})
            ended = ws.receive_json()
            assert ended["type"] == "ended"
            assert ended["reason"] == "stopped"
            assert ended["closed_on_stop"] is True
            assert ended["portfolio"]["position_qty"] == pytest.approx(0.0)
            assert len(ended["trades"]) == 1
            assert len(ended["executions"]) == 2
            assert ended["metrics"]["total_trades"] == 1
