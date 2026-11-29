"""FastAPI integration tests for Phase 1 market data routes."""

from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
from fastapi.testclient import TestClient

from backend.api.data_routes import get_market_data_service
from backend.config import Settings
from backend.main import create_app
from backend.services.cache import MarketDataCache
from backend.services.market_data import MarketDataService


class _FakeTicker:
    def __init__(self, symbol: str) -> None:
        self.symbol = symbol
        if symbol == "UNKNOWN":
            self.fast_info = {}
            self.info = {}
        else:
            self.fast_info = {
                "lastPrice": 225.5,
                "previousClose": 223.0,
                "exchange": "NMS",
                "currency": "USD",
                "quoteType": "EQUITY",
                "timezone": "America/New_York",
            }
            self.info = {"shortName": f"{symbol} Corp."}

    def history(self, **kwargs) -> pd.DataFrame:
        if self.symbol == "UNKNOWN":
            return pd.DataFrame()
        dates = pd.date_range("2025-01-02", "2025-01-06", freq="D", tz="UTC")
        return pd.DataFrame(
            {
                "Open": [200.0 + i for i in range(len(dates))],
                "High": [202.0 + i for i in range(len(dates))],
                "Low": [199.0 + i for i in range(len(dates))],
                "Close": [201.0 + i for i in range(len(dates))],
                "Volume": [100_000 + i for i in range(len(dates))],
            },
            index=dates,
        )


class _FakeSearch:
    def __init__(self, query: str) -> None:
        self.quotes = [
            {
                "symbol": "TSLA",
                "shortname": "Tesla, Inc.",
                "exchDisp": "NASDAQ",
                "quoteType": "EQUITY",
            },
            {
                "symbol": "RELIANCE.NS",
                "shortname": "Reliance Industries",
                "exchDisp": "NSE",
                "quoteType": "EQUITY",
            },
        ]


def _make_client(tmp_path: Path) -> TestClient:
    settings = Settings(data_dir=tmp_path, cache_db_path=tmp_path / "api_test.sqlite3")
    app = create_app(settings)
    cache = MarketDataCache(settings.cache_db_path)
    service = MarketDataService(
        settings=settings,
        cache=cache,
        ticker_factory=lambda sym: _FakeTicker(sym),
        now_fn=lambda: datetime(2025, 1, 10, 12, 0, 0, tzinfo=timezone.utc),
        search_factory=lambda q, **kw: _FakeSearch(q),
    )
    app.dependency_overrides[get_market_data_service] = lambda: service
    return TestClient(app)


def test_health_and_intervals_endpoints(tmp_path: Path) -> None:
    with _make_client(tmp_path) as client:
        health = client.get("/api/health")
        assert health.status_code == 200
        assert health.json()["status"] == "ok"
        assert health.json()["phase"] >= 1

        intervals = client.get("/api/data/intervals")
        assert intervals.status_code == 200
        names = [item["interval"] for item in intervals.json()]
        assert {"1m", "5m", "1h", "1d", "1wk"}.issubset(set(names))


def test_ohlcv_and_cache_endpoints(tmp_path: Path) -> None:
    with _make_client(tmp_path) as client:
        first = client.get(
            "/api/data/ohlcv",
            params={"symbol": "aapl", "interval": "1d", "start": "2025-01-02", "end": "2025-01-06"},
        )
        assert first.status_code == 200
        payload = first.json()
        assert payload["symbol"] == "AAPL"
        assert payload["cache_hit"] is False
        assert payload["bar_count"] == 5

        second = client.get(
            "/api/data/ohlcv",
            params={"symbol": "AAPL", "interval": "1d", "start": "2025-01-02", "end": "2025-01-06"},
        )
        assert second.status_code == 200
        assert second.json()["cache_hit"] is True

        stats = client.get("/api/data/cache")
        assert stats.status_code == 200
        assert stats.json()["total_bars"] == 5

        cleared = client.delete("/api/data/cache", params={"symbol": "AAPL"})
        assert cleared.status_code == 200
        assert cleared.json()["deleted_bars"] == 5


def test_ticker_metadata_and_validation_errors(tmp_path: Path) -> None:
    with _make_client(tmp_path) as client:
        ok = client.get("/api/data/ticker/AAPL")
        assert ok.status_code == 200
        assert ok.json()["name"] == "AAPL Corp."

        not_found = client.get("/api/data/ticker/UNKNOWN")
        assert not_found.status_code == 404

        bad_interval = client.get("/api/data/ohlcv", params={"symbol": "AAPL", "interval": "99m"})
        assert bad_interval.status_code == 400

        bad_symbol = client.get("/api/data/ohlcv", params={"symbol": "BAD$SYM"})
        assert bad_symbol.status_code == 400


def test_search_dataset_status_and_download_endpoints(tmp_path: Path) -> None:
    with _make_client(tmp_path) as client:
        # Initially not downloaded locally.
        status_before = client.get(
            "/api/data/dataset-status",
            params={"symbol": "TSLA", "interval": "1d", "start": "2025-01-02", "end": "2025-01-06"},
        )
        assert status_before.status_code == 200
        assert status_before.json()["window_cached"] is False
        assert status_before.json()["has_local_bars"] is False

        # Global search returns tickers annotated with local status.
        search = client.get("/api/data/search", params={"q": "tesla", "limit": 10})
        assert search.status_code == 200
        results = search.json()["results"]
        assert results[0]["symbol"] == "TSLA"
        assert results[0]["cached_locally"] is False

        # Explicit download populates local cache and returns updated status.
        dl = client.post(
            "/api/data/download",
            json={
                "symbol": "TSLA",
                "interval": "1d",
                "start": "2025-01-02",
                "end": "2025-01-06",
                "warmup_bars": 0,
            },
        )
        assert dl.status_code == 200
        dl_json = dl.json()
        assert dl_json["ohlcv"]["symbol"] == "TSLA"
        assert dl_json["ohlcv"]["bar_count"] == 5
        assert dl_json["status"]["window_cached"] is True
        assert dl_json["status"]["local_bar_count"] == 5

        # Status and search reflect downloaded state; subsequent fetch is cache hit.
        search_after = client.get("/api/data/search", params={"q": "tesla"})
        assert search_after.status_code == 200
        assert search_after.json()["results"][0]["cached_locally"] is True

        ohlcv = client.get(
            "/api/data/ohlcv",
            params={"symbol": "TSLA", "interval": "1d", "start": "2025-01-02", "end": "2025-01-06"},
        )
        assert ohlcv.status_code == 200
        assert ohlcv.json()["cache_hit"] is True
