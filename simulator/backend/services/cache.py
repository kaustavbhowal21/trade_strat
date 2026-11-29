"""SQLite-backed local cache for OHLCV market data and ticker metadata."""

from __future__ import annotations

import json
import sqlite3
import time
from pathlib import Path

from backend.models.market_data import (
    CacheClearResponse,
    CacheStatsResponse,
    CachedSeriesSummary,
    OHLCVBar,
    TickerMetadata,
)


class MarketDataCache:
    """Persistent SQLite cache for normalized OHLCV bars and ticker metadata."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=30.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA synchronous=NORMAL;")
        return conn

    def init_schema(self) -> None:
        """Create required SQLite tables and indexes if absent."""
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS ohlcv_bars (
                    symbol TEXT NOT NULL,
                    interval TEXT NOT NULL,
                    adjusted INTEGER NOT NULL,
                    ts INTEGER NOT NULL,
                    time_str TEXT NOT NULL,
                    open REAL NOT NULL,
                    high REAL NOT NULL,
                    low REAL NOT NULL,
                    close REAL NOT NULL,
                    volume INTEGER NOT NULL,
                    PRIMARY KEY (symbol, interval, adjusted, ts)
                );

                CREATE TABLE IF NOT EXISTS cache_windows (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    symbol TEXT NOT NULL,
                    interval TEXT NOT NULL,
                    adjusted INTEGER NOT NULL,
                    start_ts INTEGER NOT NULL,
                    end_ts INTEGER NOT NULL,
                    fetched_at INTEGER NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_cache_windows_lookup
                    ON cache_windows (symbol, interval, adjusted, start_ts, end_ts);

                CREATE TABLE IF NOT EXISTS ticker_metadata (
                    symbol TEXT PRIMARY KEY,
                    payload_json TEXT NOT NULL,
                    fetched_at INTEGER NOT NULL
                );
                """
            )

    def get_bars(
        self,
        symbol: str,
        interval: str,
        adjusted: bool,
        start_ts: int,
        end_ts: int,
        live_ttl_seconds: int,
        historical_ttl_seconds: int,
        now_ts: int | None = None,
    ) -> list[OHLCVBar] | None:
        """Return cached bars if a fresh window covers [start_ts, end_ts], else None."""
        now = int(time.time()) if now_ts is None else now_ts
        adj_flag = 1 if adjusted else 0

        # Ranges touching the last 24h may receive new bars intraday/at close.
        ttl = (
            live_ttl_seconds
            if end_ts >= (now - 86400)
            else historical_ttl_seconds
        )
        min_fetched_at = now - ttl

        with self._connect() as conn:
            window = conn.execute(
                """
                SELECT MAX(fetched_at) AS newest_fetch
                FROM cache_windows
                WHERE symbol = ?
                  AND interval = ?
                  AND adjusted = ?
                  AND start_ts <= ?
                  AND end_ts >= ?
                  AND fetched_at >= ?
                """,
                (symbol, interval, adj_flag, start_ts, end_ts, min_fetched_at),
            ).fetchone()

            if window is None or window["newest_fetch"] is None:
                return None

            rows = conn.execute(
                """
                SELECT ts, time_str, open, high, low, close, volume
                FROM ohlcv_bars
                WHERE symbol = ?
                  AND interval = ?
                  AND adjusted = ?
                  AND ts >= ?
                  AND ts <= ?
                ORDER BY ts ASC
                """,
                (symbol, interval, adj_flag, start_ts, end_ts),
            ).fetchall()

        return [
            OHLCVBar(
                timestamp=int(row["ts"]),
                time=str(row["time_str"]),
                open=float(row["open"]),
                high=float(row["high"]),
                low=float(row["low"]),
                close=float(row["close"]),
                volume=int(row["volume"]),
            )
            for row in rows
        ]

    def save_bars(
        self,
        symbol: str,
        interval: str,
        adjusted: bool,
        start_ts: int,
        end_ts: int,
        bars: list[OHLCVBar],
        now_ts: int | None = None,
    ) -> None:
        """Upsert OHLCV bars and record the covered request window."""
        if not bars:
            return

        now = int(time.time()) if now_ts is None else now_ts
        adj_flag = 1 if adjusted else 0

        bar_rows = [
            (
                symbol,
                interval,
                adj_flag,
                bar.timestamp,
                bar.time,
                bar.open,
                bar.high,
                bar.low,
                bar.close,
                bar.volume,
            )
            for bar in bars
        ]

        with self._connect() as conn:
            conn.executemany(
                """
                INSERT INTO ohlcv_bars (
                    symbol, interval, adjusted, ts, time_str,
                    open, high, low, close, volume
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(symbol, interval, adjusted, ts) DO UPDATE SET
                    time_str = excluded.time_str,
                    open = excluded.open,
                    high = excluded.high,
                    low = excluded.low,
                    close = excluded.close,
                    volume = excluded.volume
                """,
                bar_rows,
            )

            # Remove windows strictly inside the newly refreshed span.
            conn.execute(
                """
                DELETE FROM cache_windows
                WHERE symbol = ?
                  AND interval = ?
                  AND adjusted = ?
                  AND start_ts >= ?
                  AND end_ts <= ?
                """,
                (symbol, interval, adj_flag, start_ts, end_ts),
            )

            # Record exact freshly fetched span.
            conn.execute(
                """
                INSERT INTO cache_windows (
                    symbol, interval, adjusted, start_ts, end_ts, fetched_at
                )
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (symbol, interval, adj_flag, start_ts, end_ts, now),
            )

            # Coalesce overlapping/adjacent spans conservatively using min(fetched_at).
            overlapping = conn.execute(
                """
                SELECT start_ts, end_ts, fetched_at
                FROM cache_windows
                WHERE symbol = ?
                  AND interval = ?
                  AND adjusted = ?
                  AND end_ts >= ?
                  AND start_ts <= ?
                """,
                (symbol, interval, adj_flag, start_ts - 1, end_ts + 1),
            ).fetchall()

            if len(overlapping) > 1:
                merged_start = min(int(r["start_ts"]) for r in overlapping)
                merged_end = max(int(r["end_ts"]) for r in overlapping)
                merged_fetch = min(int(r["fetched_at"]) for r in overlapping)
                if merged_start < start_ts or merged_end > end_ts:
                    conn.execute(
                        """
                        INSERT INTO cache_windows (
                            symbol, interval, adjusted, start_ts, end_ts, fetched_at
                        )
                        VALUES (?, ?, ?, ?, ?, ?)
                        """,
                        (
                            symbol,
                            interval,
                            adj_flag,
                            merged_start,
                            merged_end,
                            merged_fetch,
                        ),
                    )

    def get_ticker_metadata(
        self,
        symbol: str,
        ttl_seconds: int,
        now_ts: int | None = None,
    ) -> TickerMetadata | None:
        """Return cached ticker metadata if within TTL, else None."""
        now = int(time.time()) if now_ts is None else now_ts
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT payload_json, fetched_at
                FROM ticker_metadata
                WHERE symbol = ?
                """,
                (symbol,),
            ).fetchone()

        if row is None or (now - int(row["fetched_at"])) > ttl_seconds:
            return None

        return TickerMetadata.model_validate(json.loads(str(row["payload_json"])))

    def save_ticker_metadata(
        self,
        metadata: TickerMetadata,
        now_ts: int | None = None,
    ) -> None:
        """Persist ticker metadata JSON in cache."""
        now = int(time.time()) if now_ts is None else now_ts
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO ticker_metadata (symbol, payload_json, fetched_at)
                VALUES (?, ?, ?)
                ON CONFLICT(symbol) DO UPDATE SET
                    payload_json = excluded.payload_json,
                    fetched_at = excluded.fetched_at
                """,
                (metadata.symbol, metadata.model_dump_json(), now),
            )

    def stats(self, symbol: str | None = None) -> CacheStatsResponse:
        """Return summary statistics for all cached series or one ticker symbol."""
        clean_symbol = symbol.strip().upper() if symbol else None
        where_clause = "WHERE symbol = ?" if clean_symbol else ""
        params: tuple[str, ...] = (clean_symbol,) if clean_symbol else ()
        with self._connect() as conn:
            rows = conn.execute(
                f"""
                SELECT
                    symbol,
                    interval,
                    adjusted,
                    COUNT(*) AS bar_count,
                    MIN(time_str) AS earliest_time,
                    MAX(time_str) AS latest_time
                FROM ohlcv_bars
                {where_clause}
                GROUP BY symbol, interval, adjusted
                ORDER BY symbol ASC, interval ASC, adjusted DESC
                """,
                params,
            ).fetchall()

        series = [
            CachedSeriesSummary(
                symbol=str(row["symbol"]),
                interval=str(row["interval"]),
                adjusted=bool(row["adjusted"]),
                bar_count=int(row["bar_count"]),
                earliest_time=row["earliest_time"],
                latest_time=row["latest_time"],
            )
            for row in rows
        ]
        total_bars = sum(item.bar_count for item in series)

        return CacheStatsResponse(
            db_path=str(self.db_path),
            cached_series_count=len(series),
            total_bars=total_bars,
            series=series,
        )

    def clear(self, symbol: str | None = None) -> CacheClearResponse:
        """Delete cached OHLCV bars/windows and ticker metadata (all or by symbol)."""
        clean_symbol = symbol.strip().upper() if symbol else None
        with self._connect() as conn:
            if clean_symbol:
                bars_cur = conn.execute(
                    "DELETE FROM ohlcv_bars WHERE symbol = ?",
                    (clean_symbol,),
                )
                windows_cur = conn.execute(
                    "DELETE FROM cache_windows WHERE symbol = ?",
                    (clean_symbol,),
                )
                conn.execute(
                    "DELETE FROM ticker_metadata WHERE symbol = ?",
                    (clean_symbol,),
                )
            else:
                bars_cur = conn.execute("DELETE FROM ohlcv_bars")
                windows_cur = conn.execute("DELETE FROM cache_windows")
                conn.execute("DELETE FROM ticker_metadata")

        return CacheClearResponse(
            deleted_bars=bars_cur.rowcount if bars_cur.rowcount >= 0 else 0,
            deleted_windows=windows_cur.rowcount if windows_cur.rowcount >= 0 else 0,
            symbol=clean_symbol,
        )
