"""Unit tests for yfinance normalization, interval validation, and MarketDataService."""

from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import pytest

from backend.config import Settings
from backend.models.market_data import DatasetDownloadRequest
from backend.services.cache import MarketDataCache
from backend.services.market_data import (
    MarketDataService,
    MarketDataValidationError,
    TickerNotFoundError,
    normalize_ohlcv_dataframe,
    normalize_symbol,
)


class _FakeTicker:
    def __init__(
        self,
        history_df: pd.DataFrame,
        fast_info: dict | None = None,
        info: dict | None = None,
        call_counter: list[str] | None = None,
        symbol: str = "AAPL",
    ) -> None:
        self._history_df = history_df
        self.fast_info = fast_info if fast_info is not None else {}
        self.info = info if info is not None else {}
        self._call_counter = call_counter
        self._symbol = symbol

    def history(self, **kwargs) -> pd.DataFrame:
        if self._call_counter is not None:
            self._call_counter.append(f"history:{self._symbol}:{kwargs.get('interval')}")
        return self._history_df


def test_normalize_symbol_accepts_valid_and_rejects_bad() -> None:
    assert normalize_symbol("  aapl ") == "AAPL"
    assert normalize_symbol("reliance.ns") == "RELIANCE.NS"
    assert normalize_symbol("btc-usd") == "BTC-USD"
    assert normalize_symbol("^gspc") == "^GSPC"

    with pytest.raises(MarketDataValidationError):
        normalize_symbol("")
    with pytest.raises(MarketDataValidationError):
        normalize_symbol("AAPL; DROP TABLE")


def test_normalize_dataframe_handles_multiindex_and_preserves_exchange_date() -> None:
    # Simulate an NSE daily bar indexed at IST midnight (00:00+05:30).
    idx = pd.DatetimeIndex(
        [
            pd.Timestamp("2024-01-03 00:00:00+05:30"),
            pd.Timestamp("2024-01-02 00:00:00+05:30"),
            pd.Timestamp("2024-01-02 00:00:00+05:30"),  # duplicate
            pd.Timestamp("2024-01-04 00:00:00+05:30"),
        ]
    )
    cols = pd.MultiIndex.from_tuples(
        [
            ("Open", "RELIANCE.NS"),
            ("High", "RELIANCE.NS"),
            ("Low", "RELIANCE.NS"),
            ("Close", "RELIANCE.NS"),
            ("Volume", "RELIANCE.NS"),
        ]
    )
    df = pd.DataFrame(
        [
            [2600.0, 2620.0, 2590.0, 2610.0, 500000],
            [2580.0, 2595.0, 2570.0, 2590.0, 400000],
            [2581.0, 2596.0, 2571.0, 2591.0, 410000],
            [float("nan"), 2630.0, 2600.0, 2625.0, 300000],  # NaN Open -> dropped
        ],
        index=idx,
        columns=cols,
    )

    bars = normalize_ohlcv_dataframe(df, interval="1d")
    assert [b.time for b in bars] == ["2024-01-02", "2024-01-03"]
    assert bars[0].close == 2591.0  # deduplicated keep last
    assert bars[1].open == 2600.0


def test_normalize_dataframe_intraday_converts_to_utc_iso() -> None:
    idx = pd.DatetimeIndex([pd.Timestamp("2026-11-25 09:30:00-05:00")])
    df = pd.DataFrame(
        [[190.0, 191.5, 189.5, 191.0, 12000]],
        index=idx,
        columns=["Open", "High", "Low", "Close", "Volume"],
    )
    bars = normalize_ohlcv_dataframe(df, interval="5m")
    assert len(bars) == 1
    assert bars[0].time == "2026-11-25T14:30:00Z"


def test_fetch_ohlcv_uses_cache_and_warmup_bars(tmp_path: Path) -> None:
    calls: list[str] = []
    dates = pd.date_range("2024-01-01", "2024-01-10", freq="D", tz="UTC")
    df = pd.DataFrame(
        {
            "Open": [100 + i for i in range(len(dates))],
            "High": [102 + i for i in range(len(dates))],
            "Low": [99 + i for i in range(len(dates))],
            "Close": [101 + i for i in range(len(dates))],
            "Volume": [1000 * (i + 1) for i in range(len(dates))],
        },
        index=dates,
    )

    settings = Settings(data_dir=tmp_path, cache_db_path=tmp_path / "test.sqlite3")
    cache = MarketDataCache(settings.cache_db_path)
    fixed_now = datetime(2024, 1, 20, 12, 0, 0, tzinfo=timezone.utc)
    service = MarketDataService(
        settings=settings,
        cache=cache,
        ticker_factory=lambda sym: _FakeTicker(
            df,
            fast_info={"lastPrice": 270.0, "exchange": "NMS", "currency": "USD"},
            info={"shortName": "Tesla, Inc."},
            call_counter=calls,
            symbol=sym,
        ),
        now_fn=lambda: fixed_now,
    )

    resp1 = service.fetch_ohlcv(
        symbol="AAPL",
        interval="1d",
        start="2024-01-05",
        end="2024-01-10",
        warmup_bars=3,
    )
    assert resp1.cache_hit is False
    assert resp1.warmup_bars == 3
    assert resp1.bar_count == 9  # Jan 2, 3, 4 (warmup) + Jan 5..10 (6 eval bars)
    assert resp1.bars[0].time == "2024-01-02"
    assert resp1.bars[-1].time == "2024-01-10"
    assert len(calls) == 1

    # Second identical call hits SQLite cache without hitting yfinance.
    resp2 = service.fetch_ohlcv(
        symbol="AAPL",
        interval="1d",
        start="2024-01-05",
        end="2024-01-10",
        warmup_bars=3,
    )
    assert resp2.cache_hit is True
    assert resp2.bar_count == 9
    assert len(calls) == 1

    # refresh=True bypasses cache.
    resp3 = service.fetch_ohlcv(
        symbol="AAPL",
        interval="1d",
        start="2024-01-05",
        end="2024-01-10",
        warmup_bars=3,
        refresh=True,
    )
    assert resp3.cache_hit is False
    assert len(calls) == 2


def test_interval_lookback_validation_and_ticker_not_found(tmp_path: Path) -> None:
    settings = Settings(data_dir=tmp_path, cache_db_path=tmp_path / "test.sqlite3")
    cache = MarketDataCache(settings.cache_db_path)
    fixed_now = datetime(2026, 11, 29, 12, 0, 0, tzinfo=timezone.utc)
    service = MarketDataService(
        settings=settings,
        cache=cache,
        ticker_factory=lambda sym: _FakeTicker(pd.DataFrame(), fast_info={}, info={}, symbol=sym),
        now_fn=lambda: fixed_now,
    )

    # 1m cannot request > 30 days ago.
    with pytest.raises(MarketDataValidationError, match="last 30 days"):
        service.fetch_ohlcv("AAPL", interval="1m", start="2026-09-01", end="2026-09-05")

    # 1m cannot span > 7 days.
    with pytest.raises(MarketDataValidationError, match="at most 7 days"):
        service.fetch_ohlcv("AAPL", interval="1m", start="2026-11-10", end="2026-11-25")

    # start > end fails.
    with pytest.raises(MarketDataValidationError, match="earlier than"):
        service.fetch_ohlcv("AAPL", interval="1d", start="2026-11-20", end="2026-11-10")

    # Unknown ticker metadata raises TickerNotFoundError.
    with pytest.raises(TickerNotFoundError):
        service.fetch_ticker_metadata("BADTICKER")


class _FakeSearch:
    def __init__(self, quotes: list[dict]) -> None:
        self.quotes = quotes


def test_search_tickers_and_dataset_download_lifecycle(tmp_path: Path) -> None:
    settings = Settings(data_dir=tmp_path, cache_db_path=tmp_path / "search_dl.sqlite3")
    cache = MarketDataCache(settings.cache_db_path)
    dates = pd.date_range("2024-01-01", "2024-01-20", freq="D", tz="UTC")
    df = pd.DataFrame(
        {
            "Open": [250.0 + i for i in range(len(dates))],
            "High": [252.0 + i for i in range(len(dates))],
            "Low": [249.0 + i for i in range(len(dates))],
            "Close": [251.0 + i for i in range(len(dates))],
            "Volume": [500_000 + i for i in range(len(dates))],
        },
        index=dates,
    )
    calls: list[str] = []
    fixed_now = datetime(2024, 2, 1, 12, 0, 0, tzinfo=timezone.utc)

    service = MarketDataService(
        settings=settings,
        cache=cache,
        ticker_factory=lambda sym: _FakeTicker(
            df,
            fast_info={"lastPrice": 270.0, "exchange": "NMS", "currency": "USD"},
            info={"shortName": "Tesla, Inc."},
            call_counter=calls,
            symbol=sym,
        ),
        now_fn=lambda: fixed_now,
        search_factory=lambda q, **kw: _FakeSearch(
            [
                {
                    "symbol": "TSLA",
                    "shortname": "Tesla, Inc.",
                    "exchDisp": "NASDAQ",
                    "quoteType": "EQUITY",
                    "sectorDisp": "Consumer Cyclical",
                },
                {
                    "symbol": "TSLA.NE",
                    "shortname": "Tesla CDR",
                    "exchDisp": "NEO",
                    "quoteType": "EQUITY",
                },
            ]
        ),
    )

    # Local status check before download makes zero yfinance calls.
    before = service.get_dataset_status(
        symbol="TSLA",
        interval="1d",
        start="2024-01-10",
        end="2024-01-20",
        warmup_bars=5,
    )
    assert before.window_cached is False
    assert before.has_local_bars is False
    assert len(calls) == 0

    # Global search annotates local cache state accurately before download.
    search_before = service.search_tickers("tesla")
    assert len(search_before.results) == 2
    assert search_before.results[0].symbol == "TSLA"
    assert search_before.results[0].cached_locally is False

    # Explicit download persists dataset and metadata locally.
    downloaded = service.download_dataset(
        DatasetDownloadRequest(
            symbol="tsla",
            interval="1d",
            start="2024-01-10",
            end="2024-01-20",
            warmup_bars=5,
        )
    )
    assert downloaded.ohlcv.symbol == "TSLA"
    assert downloaded.ohlcv.bar_count == 16
    assert downloaded.status.window_cached is True
    assert downloaded.status.has_local_bars is True
    assert downloaded.status.cached_intervals == ["1d"]
    assert downloaded.status.metadata_cached is True

    # Global search now reflects TSLA as locally downloaded.
    search_after = service.search_tickers("tesla")
    assert search_after.results[0].cached_locally is True
    assert search_after.results[0].cached_bars > 0
