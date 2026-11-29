"""Unit tests for the SQLite MarketDataCache."""

from pathlib import Path

from backend.models.market_data import OHLCVBar, TickerMetadata
from backend.services.cache import MarketDataCache


def _sample_bars(start_ts: int, count: int, step: int = 86400) -> list[OHLCVBar]:
    bars: list[OHLCVBar] = []
    for i in range(count):
        ts = start_ts + i * step
        bars.append(
            OHLCVBar(
                timestamp=ts,
                time=f"2024-01-{i + 1:02d}",
                open=100.0 + i,
                high=102.0 + i,
                low=99.0 + i,
                close=101.0 + i,
                volume=1_000_000 + i * 1000,
            )
        )
    return bars


def test_save_and_retrieve_bars_respects_ttl(tmp_path: Path) -> None:
    cache = MarketDataCache(tmp_path / "cache.sqlite3")
    base_ts = 1_704_067_200  # 2024-01-01T00:00:00Z
    bars = _sample_bars(base_ts, 5)

    # Save a historical window evaluated at now_ts = base_ts + 10 days.
    now_ts = base_ts + 10 * 86400
    cache.save_bars(
        symbol="AAPL",
        interval="1d",
        adjusted=True,
        start_ts=base_ts,
        end_ts=base_ts + 4 * 86400,
        bars=bars,
        now_ts=now_ts,
    )

    hit = cache.get_bars(
        symbol="AAPL",
        interval="1d",
        adjusted=True,
        start_ts=base_ts,
        end_ts=base_ts + 4 * 86400,
        live_ttl_seconds=900,
        historical_ttl_seconds=86400,
        now_ts=now_ts + 3600,
    )
    assert hit is not None
    assert len(hit) == 5
    assert hit[0].close == 101.0

    # Expired after historical TTL elapses.
    miss = cache.get_bars(
        symbol="AAPL",
        interval="1d",
        adjusted=True,
        start_ts=base_ts,
        end_ts=base_ts + 4 * 86400,
        live_ttl_seconds=900,
        historical_ttl_seconds=86400,
        now_ts=now_ts + 86401,
    )
    assert miss is None


def test_live_window_uses_shorter_ttl_and_coalesces_adjacent_windows(tmp_path: Path) -> None:
    cache = MarketDataCache(tmp_path / "cache.sqlite3")
    base_ts = 1_704_067_200
    bars_a = _sample_bars(base_ts, 3)
    bars_b = _sample_bars(base_ts + 3 * 86400, 3)

    now_ts = base_ts + 5 * 86400
    cache.save_bars(
        symbol="SPY",
        interval="1d",
        adjusted=True,
        start_ts=base_ts,
        end_ts=base_ts + 2 * 86400,
        bars=bars_a,
        now_ts=now_ts,
    )
    cache.save_bars(
        symbol="SPY",
        interval="1d",
        adjusted=True,
        start_ts=base_ts + 2 * 86400,
        end_ts=base_ts + 5 * 86400,
        bars=bars_b,
        now_ts=now_ts,
    )

    # Combined span [0, 5] should hit cache within live TTL.
    combined = cache.get_bars(
        symbol="SPY",
        interval="1d",
        adjusted=True,
        start_ts=base_ts,
        end_ts=base_ts + 5 * 86400,
        live_ttl_seconds=900,
        historical_ttl_seconds=86400,
        now_ts=now_ts + 300,
    )
    assert combined is not None
    assert len(combined) == 6

    # After 901s, live window (end_ts within 24h of now_ts) expires.
    expired = cache.get_bars(
        symbol="SPY",
        interval="1d",
        adjusted=True,
        start_ts=base_ts,
        end_ts=base_ts + 5 * 86400,
        live_ttl_seconds=900,
        historical_ttl_seconds=86400,
        now_ts=now_ts + 901,
    )
    assert expired is None


def test_cache_stats_metadata_and_clear(tmp_path: Path) -> None:
    cache = MarketDataCache(tmp_path / "cache.sqlite3")
    base_ts = 1_704_067_200
    cache.save_bars("AAPL", "1d", True, base_ts, base_ts + 86400, _sample_bars(base_ts, 2), now_ts=base_ts)
    cache.save_bars("MSFT", "1d", True, base_ts, base_ts + 86400, _sample_bars(base_ts, 2), now_ts=base_ts)

    meta = TickerMetadata(symbol="AAPL", name="Apple Inc.", currency="USD")
    cache.save_ticker_metadata(meta, now_ts=base_ts)
    assert cache.get_ticker_metadata("AAPL", ttl_seconds=3600, now_ts=base_ts + 10) == meta
    assert cache.get_ticker_metadata("AAPL", ttl_seconds=3600, now_ts=base_ts + 4000) is None

    stats = cache.stats()
    assert stats.cached_series_count == 2
    assert stats.total_bars == 4

    cleared_aapl = cache.clear("aapl")
    assert cleared_aapl.deleted_bars == 2
    assert cache.stats().cached_series_count == 1

    cleared_all = cache.clear()
    assert cleared_all.deleted_bars == 2
    assert cache.stats().total_bars == 0
