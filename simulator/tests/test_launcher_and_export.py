"""Tests for Phase 6 export endpoints, CSV formatting, and single-command launcher."""

import csv
import io
import json
import math
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
from fastapi.testclient import TestClient

import run as launcher
from backend.api.backtest_routes import get_strategy_runner
from backend.config import Settings
from backend.main import create_app
from backend.services.cache import MarketDataCache
from backend.services.exporter import sanitize_filename_token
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


def _make_client(tmp_path: Path) -> TestClient:
    settings = Settings(
        data_dir=tmp_path,
        cache_db_path=tmp_path / "export_test.sqlite3",
    )
    app = create_app(settings)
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
    app.dependency_overrides[get_strategy_runner] = lambda: runner
    return TestClient(app)


def test_sanitize_filename_token() -> None:
    assert sanitize_filename_token("BTC-USD") == "BTC-USD"
    assert sanitize_filename_token("../bad/sym?x") == "bad_sym_x"
    assert sanitize_filename_token("...") == "export"


def test_export_backtest_csv_and_json_endpoints(tmp_path: Path) -> None:
    with _make_client(tmp_path) as client:
        base_payload = {
            "symbol": "AAPL",
            "interval": "1d",
            "start": "2024-02-01",
            "end": "2024-02-28",
            "strategy_id": "ma_crossover",
            "params": {"ma_type": "ema", "fast_period": 5, "slow_period": 12},
            "config": {"initial_capital": 10000},
        }

        csv_resp = client.post(
            "/api/backtest/export",
            json={**base_payload, "export_format": "csv"},
        )
        assert csv_resp.status_code == 200
        assert "text/csv" in csv_resp.headers["content-type"]
        assert "AAPL_ma_crossover_trades.csv" in csv_resp.headers["content-disposition"]

        rows = list(csv.reader(io.StringIO(csv_resp.text)))
        assert rows[0][:4] == ["trade_id", "side", "entry_time", "entry_price"]
        assert len(rows) >= 2

        json_resp = client.post(
            "/api/backtest/export",
            json={**base_payload, "export_format": "json"},
        )
        assert json_resp.status_code == 200
        assert "application/json" in json_resp.headers["content-type"]
        assert "AAPL_ma_crossover_report.json" in json_resp.headers["content-disposition"]
        parsed = json.loads(json_resp.text)
        assert parsed["symbol"] == "AAPL"
        assert "metrics" in parsed["result"]


def test_launcher_cli_parser_and_help() -> None:
    args = launcher.build_arg_parser().parse_args(
        ["--host", "0.0.0.0", "--port", "9001", "--no-browser", "--reload"]
    )
    assert args.host == "0.0.0.0"
    assert args.port == 9001
    assert args.no_browser is True
    assert args.reload is True

    sim_dir = Path(__file__).resolve().parents[1]
    proc = subprocess.run(
        [sys.executable, str(sim_dir / "run.py"), "--help"],
        capture_output=True,
        text=True,
        check=True,
    )
    assert "Quant Trading Simulator" in proc.stdout
