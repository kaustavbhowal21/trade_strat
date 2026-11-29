"""Market data service powered by yfinance with validation and SQLite caching."""

from __future__ import annotations

import math
import re
from datetime import date, datetime, timedelta, timezone
from typing import Any, Callable

import pandas as pd
import yfinance as yf

from backend.config import Settings
from backend.models.market_data import (
    DatasetDownloadRequest,
    DatasetDownloadResponse,
    DatasetStatusResponse,
    IntervalSpec,
    OHLCVBar,
    OHLCVResponse,
    TickerMetadata,
    TickerSearchItem,
    TickerSearchResponse,
)
from backend.services.cache import MarketDataCache

SYMBOL_PATTERN = re.compile(r"^[A-Z0-9.\-^=]{1,20}$")

INTERVAL_SPECS: dict[str, IntervalSpec] = {
    "1m": IntervalSpec(
        interval="1m",
        label="1 Minute",
        is_intraday=True,
        seconds_per_bar=60,
        max_age_days=30,
        max_range_days=7,
        default_lookback_days=5,
    ),
    "2m": IntervalSpec(
        interval="2m",
        label="2 Minutes",
        is_intraday=True,
        seconds_per_bar=120,
        max_age_days=60,
        max_range_days=60,
        default_lookback_days=14,
    ),
    "5m": IntervalSpec(
        interval="5m",
        label="5 Minutes",
        is_intraday=True,
        seconds_per_bar=300,
        max_age_days=60,
        max_range_days=60,
        default_lookback_days=30,
    ),
    "15m": IntervalSpec(
        interval="15m",
        label="15 Minutes",
        is_intraday=True,
        seconds_per_bar=900,
        max_age_days=60,
        max_range_days=60,
        default_lookback_days=30,
    ),
    "30m": IntervalSpec(
        interval="30m",
        label="30 Minutes",
        is_intraday=True,
        seconds_per_bar=1800,
        max_age_days=60,
        max_range_days=60,
        default_lookback_days=45,
    ),
    "1h": IntervalSpec(
        interval="1h",
        label="1 Hour",
        is_intraday=True,
        seconds_per_bar=3600,
        max_age_days=730,
        max_range_days=730,
        default_lookback_days=180,
    ),
    "90m": IntervalSpec(
        interval="90m",
        label="90 Minutes",
        is_intraday=True,
        seconds_per_bar=5400,
        max_age_days=60,
        max_range_days=60,
        default_lookback_days=45,
    ),
    "1d": IntervalSpec(
        interval="1d",
        label="1 Day",
        is_intraday=False,
        seconds_per_bar=86400,
        max_age_days=None,
        max_range_days=None,
        default_lookback_days=365,
    ),
    "5d": IntervalSpec(
        interval="5d",
        label="5 Days",
        is_intraday=False,
        seconds_per_bar=432000,
        max_age_days=None,
        max_range_days=None,
        default_lookback_days=730,
    ),
    "1wk": IntervalSpec(
        interval="1wk",
        label="1 Week",
        is_intraday=False,
        seconds_per_bar=604800,
        max_age_days=None,
        max_range_days=None,
        default_lookback_days=1825,
    ),
    "1mo": IntervalSpec(
        interval="1mo",
        label="1 Month",
        is_intraday=False,
        seconds_per_bar=2592000,
        max_age_days=None,
        max_range_days=None,
        default_lookback_days=3650,
    ),
    "3mo": IntervalSpec(
        interval="3mo",
        label="3 Months",
        is_intraday=False,
        seconds_per_bar=7776000,
        max_age_days=None,
        max_range_days=None,
        default_lookback_days=3650,
    ),
}


class MarketDataValidationError(ValueError):
    """Raised when symbol, interval, or date range inputs are invalid."""


class MarketDataUpstreamError(RuntimeError):
    """Raised when Yahoo Finance fails unexpectedly."""


class TickerNotFoundError(LookupError):
    """Raised when a ticker symbol cannot be resolved."""


def normalize_symbol(symbol: str) -> str:
    """Validate and canonicalize a market ticker symbol."""
    cleaned = symbol.strip().upper()
    if not cleaned or not SYMBOL_PATTERN.match(cleaned):
        raise MarketDataValidationError(
            f"Invalid ticker symbol '{symbol}'. Use letters, digits, or . - ^ =."
        )
    return cleaned


def validate_interval(interval: str) -> IntervalSpec:
    """Return the IntervalSpec for a supported interval or raise validation error."""
    spec = INTERVAL_SPECS.get(interval.strip())
    if spec is None:
        supported = ", ".join(INTERVAL_SPECS.keys())
        raise MarketDataValidationError(
            f"Unsupported interval '{interval}'. Supported: {supported}."
        )
    return spec


def parse_datetime_bound(value: str, *, is_end: bool) -> tuple[datetime, bool]:
    """Parse YYYY-MM-DD or ISO-8601 datetime into UTC datetime and date-only flag."""
    text = value.strip()
    is_date_only = len(text) == 10 and text[4] == "-" and text[7] == "-"
    try:
        if is_date_only:
            parsed_date = date.fromisoformat(text)
            if is_end:
                dt = datetime(
                    parsed_date.year,
                    parsed_date.month,
                    parsed_date.day,
                    23,
                    59,
                    59,
                    tzinfo=timezone.utc,
                )
            else:
                dt = datetime(
                    parsed_date.year,
                    parsed_date.month,
                    parsed_date.day,
                    0,
                    0,
                    0,
                    tzinfo=timezone.utc,
                )
            return dt, True

        normalized = text.replace("Z", "+00:00")
        dt = datetime.fromisoformat(normalized)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        else:
            dt = dt.astimezone(timezone.utc)
        return dt, False
    except ValueError as exc:
        raise MarketDataValidationError(
            f"Invalid date/time '{value}'. Use YYYY-MM-DD or ISO-8601 format."
        ) from exc


def normalize_ohlcv_dataframe(df: pd.DataFrame, interval: str) -> list[OHLCVBar]:
    """Convert a yfinance OHLCV DataFrame into sorted, deduplicated OHLCVBar items."""
    if df is None or df.empty:
        return []

    spec = validate_interval(interval)
    work = df.copy()

    if isinstance(work.columns, pd.MultiIndex):
        work.columns = [str(col[0]).strip().lower() for col in work.columns]
    else:
        work.columns = [str(col).strip().lower() for col in work.columns]

    # Deduplicate any repeated column names after flattening.
    work = work.loc[:, ~work.columns.duplicated()]

    required_cols = {"open", "high", "low", "close"}
    missing = required_cols - set(work.columns)
    if missing:
        raise MarketDataUpstreamError(
            f"Missing OHLC columns from market data provider: {sorted(missing)}"
        )

    if "volume" not in work.columns:
        work["volume"] = 0

    for col in ("open", "high", "low", "close", "volume"):
        work[col] = pd.to_numeric(work[col], errors="coerce")

    work = work.dropna(subset=["open", "high", "low", "close"])
    if work.empty:
        return []

    work["volume"] = work["volume"].fillna(0).clip(lower=0).astype("int64")

    idx = pd.to_datetime(work.index)
    bars_by_ts: dict[int, OHLCVBar] = {}

    for raw_ts, row in zip(idx, work.itertuples(index=False)):
        if pd.isna(raw_ts):
            continue

        if not spec.is_intraday:
            # Preserve the exchange calendar date so non-UTC markets don't shift a day back.
            bar_date = raw_ts.date()
            utc_midnight = datetime(
                bar_date.year, bar_date.month, bar_date.day, tzinfo=timezone.utc
            )
            epoch_ts = int(utc_midnight.timestamp())
            time_str = bar_date.isoformat()
        else:
            ts_utc = (
                raw_ts.tz_localize("UTC")
                if raw_ts.tzinfo is None
                else raw_ts.tz_convert("UTC")
            )
            epoch_ts = int(ts_utc.timestamp())
            time_str = ts_utc.strftime("%Y-%m-%dT%H:%M:%SZ")

        bars_by_ts[epoch_ts] = OHLCVBar(
            timestamp=epoch_ts,
            time=time_str,
            open=float(getattr(row, "open")),
            high=float(getattr(row, "high")),
            low=float(getattr(row, "low")),
            close=float(getattr(row, "close")),
            volume=int(getattr(row, "volume")),
        )

    return [bars_by_ts[ts] for ts in sorted(bars_by_ts.keys())]


class MarketDataService:
    """Service layer managing validation, caching, and yfinance requests."""

    def __init__(
        self,
        settings: Settings,
        cache: MarketDataCache,
        ticker_factory: Callable[[str], Any] = yf.Ticker,
        now_fn: Callable[[], datetime] | None = None,
        search_factory: Callable[..., Any] = yf.Search,
    ) -> None:
        self.settings = settings
        self.cache = cache
        self._ticker_factory = ticker_factory
        self._now_fn = now_fn or (lambda: datetime.now(timezone.utc))
        self._search_factory = search_factory

    def list_intervals(self) -> list[IntervalSpec]:
        """Return all supported intervals and Yahoo Finance lookback constraints."""
        return list(INTERVAL_SPECS.values())

    def _resolve_window(
        self,
        symbol: str,
        interval: str,
        start: str | None,
        end: str | None,
        warmup_bars: int,
    ) -> tuple[str, IntervalSpec, datetime, datetime, datetime, datetime, bool]:
        if warmup_bars < 0 or warmup_bars > 1000:
            raise MarketDataValidationError("warmup_bars must be between 0 and 1000.")

        clean_symbol = normalize_symbol(symbol)
        spec = validate_interval(interval)
        now_dt = self._now_fn()

        end_dt, end_is_date = (
            parse_datetime_bound(end, is_end=True)
            if end
            else self._default_end_dt(spec, now_dt)
        )
        if start:
            start_dt, _ = parse_datetime_bound(start, is_end=False)
        else:
            default_start = end_dt - timedelta(days=spec.default_lookback_days)
            start_dt = datetime(
                default_start.year,
                default_start.month,
                default_start.day,
                0,
                0,
                0,
                tzinfo=timezone.utc,
            )

        if start_dt > end_dt:
            raise MarketDataValidationError(
                "start date/time must be earlier than or equal to end date/time."
            )

        self._validate_yahoo_window(spec, start_dt, end_dt, now_dt)
        fetch_start_dt = self._compute_warmup_start(
            spec, start_dt, end_dt, now_dt, warmup_bars
        )
        return clean_symbol, spec, now_dt, start_dt, end_dt, fetch_start_dt, end_is_date

    @staticmethod
    def _format_bound(spec: IntervalSpec, dt: datetime) -> str:
        if not spec.is_intraday:
            return dt.strftime("%Y-%m-%d")
        return dt.strftime("%Y-%m-%dT%H:%M:%SZ")

    def fetch_ohlcv(
        self,
        symbol: str,
        interval: str = "1d",
        start: str | None = None,
        end: str | None = None,
        adjusted: bool = True,
        warmup_bars: int = 0,
        refresh: bool = False,
    ) -> OHLCVResponse:
        """Fetch OHLCV bars over [start, end], optionally prepending warmup_bars."""
        (
            clean_symbol,
            spec,
            now_dt,
            start_dt,
            end_dt,
            fetch_start_dt,
            end_is_date,
        ) = self._resolve_window(
            symbol=symbol,
            interval=interval,
            start=start,
            end=end,
            warmup_bars=warmup_bars,
        )

        eval_start_ts = int(start_dt.timestamp())
        eval_end_ts = int(end_dt.timestamp())
        fetch_start_ts = int(fetch_start_dt.timestamp())
        now_ts = int(now_dt.timestamp())

        cache_hit = False
        bars: list[OHLCVBar] | None = None
        if not refresh:
            bars = self.cache.get_bars(
                symbol=clean_symbol,
                interval=spec.interval,
                adjusted=adjusted,
                start_ts=fetch_start_ts,
                end_ts=eval_end_ts,
                live_ttl_seconds=self.settings.live_cache_ttl_seconds,
                historical_ttl_seconds=self.settings.historical_cache_ttl_seconds,
                now_ts=now_ts,
            )
            if bars is not None:
                cache_hit = True

        if bars is None:
            yf_end_dt = (
                (end_dt + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
                if end_is_date
                else end_dt + timedelta(seconds=spec.seconds_per_bar)
            )
            raw_df = self._download_history(
                symbol=clean_symbol,
                interval=spec.interval,
                start_dt=fetch_start_dt,
                end_dt=yf_end_dt,
                adjusted=adjusted,
            )
            normalized = normalize_ohlcv_dataframe(raw_df, spec.interval)
            bars = [
                bar
                for bar in normalized
                if fetch_start_ts <= bar.timestamp <= eval_end_ts
            ]
            if bars:
                self.cache.save_bars(
                    symbol=clean_symbol,
                    interval=spec.interval,
                    adjusted=adjusted,
                    start_ts=fetch_start_ts,
                    end_ts=eval_end_ts,
                    bars=bars,
                    now_ts=now_ts,
                )

        if warmup_bars > 0:
            pre_bars = [b for b in bars if b.timestamp < eval_start_ts][-warmup_bars:]
            eval_bars = [b for b in bars if eval_start_ts <= b.timestamp <= eval_end_ts]
            selected_bars = pre_bars + eval_bars
            actual_warmup = len(pre_bars)
        else:
            selected_bars = [
                b for b in bars if eval_start_ts <= b.timestamp <= eval_end_ts
            ]
            actual_warmup = 0

        warning: str | None = None
        if not selected_bars:
            warning = (
                f"No bars returned for {clean_symbol} ({spec.interval}) in the "
                "selected window. Verify the ticker symbol and market trading hours."
            )

        return OHLCVResponse(
            symbol=clean_symbol,
            interval=spec.interval,
            start=self._format_bound(spec, start_dt),
            end=self._format_bound(spec, end_dt),
            adjusted=adjusted,
            cache_hit=cache_hit,
            bar_count=len(selected_bars),
            warmup_bars=actual_warmup,
            warning=warning,
            bars=selected_bars,
        )

    def get_dataset_status(
        self,
        symbol: str,
        interval: str = "1d",
        start: str | None = None,
        end: str | None = None,
        adjusted: bool = True,
        warmup_bars: int = 0,
    ) -> DatasetStatusResponse:
        """Inspect local SQLite cache state for a ticker/window without hitting network."""
        clean_symbol, spec, now_dt, start_dt, end_dt, fetch_start_dt, _ = (
            self._resolve_window(
                symbol=symbol,
                interval=interval,
                start=start,
                end=end,
                warmup_bars=warmup_bars,
            )
        )
        now_ts = int(now_dt.timestamp())
        fetch_start_ts = int(fetch_start_dt.timestamp())
        eval_end_ts = int(end_dt.timestamp())

        fresh_bars = self.cache.get_bars(
            symbol=clean_symbol,
            interval=spec.interval,
            adjusted=adjusted,
            start_ts=fetch_start_ts,
            end_ts=eval_end_ts,
            live_ttl_seconds=self.settings.live_cache_ttl_seconds,
            historical_ttl_seconds=self.settings.historical_cache_ttl_seconds,
            now_ts=now_ts,
        )
        symbol_stats = self.cache.stats(clean_symbol)
        matching_series = next(
            (
                s
                for s in symbol_stats.series
                if s.interval == spec.interval and s.adjusted == adjusted
            ),
            None,
        )
        cached_intervals = sorted({s.interval for s in symbol_stats.series})
        cached_meta = self.cache.get_ticker_metadata(
            clean_symbol,
            ttl_seconds=self.settings.metadata_cache_ttl_seconds,
            now_ts=now_ts,
        )

        return DatasetStatusResponse(
            symbol=clean_symbol,
            interval=spec.interval,
            start=self._format_bound(spec, start_dt),
            end=self._format_bound(spec, end_dt),
            adjusted=adjusted,
            warmup_bars=warmup_bars,
            window_cached=fresh_bars is not None and len(fresh_bars) > 0,
            has_local_bars=matching_series is not None and matching_series.bar_count > 0,
            local_bar_count=matching_series.bar_count if matching_series else 0,
            local_earliest_time=matching_series.earliest_time if matching_series else None,
            local_latest_time=matching_series.latest_time if matching_series else None,
            cached_intervals=cached_intervals,
            metadata_cached=cached_meta is not None,
            ticker=cached_meta,
        )

    def search_tickers(
        self,
        query: str,
        limit: int = 15,
    ) -> TickerSearchResponse:
        """Search global Yahoo Finance tickers and annotate locally cached status."""
        clean_query = query.strip()
        if not clean_query or len(clean_query) > 64:
            raise MarketDataValidationError(
                "Search query must be between 1 and 64 characters."
            )
        bounded_limit = max(1, min(int(limit), 25))

        all_stats = self.cache.stats()
        local_by_symbol: dict[str, tuple[list[str], int]] = {}
        for item in all_stats.series:
            intervals, count = local_by_symbol.get(item.symbol, ([], 0))
            if item.interval not in intervals:
                intervals.append(item.interval)
            local_by_symbol[item.symbol] = (intervals, count + item.bar_count)

        try:
            try:
                search_res = self._search_factory(
                    clean_query,
                    max_results=bounded_limit,
                    news_count=0,
                    lists_count=0,
                    include_cb=False,
                    enable_fuzzy_query=True,
                    recommended=0,
                )
            except TypeError:
                search_res = self._search_factory(clean_query, max_results=bounded_limit)
        except Exception as exc:
            raise MarketDataUpstreamError(
                f"Failed to search Yahoo Finance for '{clean_query}': {exc}"
            ) from exc

        quotes = getattr(search_res, "quotes", None) or []
        results: list[TickerSearchItem] = []
        seen_symbols: set[str] = set()

        for quote in quotes:
            if not isinstance(quote, dict):
                continue
            raw_sym = quote.get("symbol")
            if not isinstance(raw_sym, str) or not raw_sym.strip():
                continue
            sym = raw_sym.strip().upper()
            if sym in seen_symbols or not SYMBOL_PATTERN.match(sym):
                continue
            seen_symbols.add(sym)

            local_intervals, local_bars = local_by_symbol.get(sym, ([], 0))
            results.append(
                TickerSearchItem(
                    symbol=sym,
                    name=_first_str(
                        quote.get("shortname"),
                        quote.get("longname"),
                        quote.get("displayName"),
                    ),
                    exchange=_first_str(quote.get("exchDisp"), quote.get("exchange")),
                    quote_type=_first_str(
                        quote.get("quoteType"), quote.get("typeDisp")
                    ),
                    sector=_first_str(quote.get("sectorDisp"), quote.get("sector")),
                    industry=_first_str(
                        quote.get("industryDisp"), quote.get("industry")
                    ),
                    cached_locally=local_bars > 0,
                    cached_intervals=sorted(local_intervals),
                    cached_bars=local_bars,
                )
            )
            if len(results) >= bounded_limit:
                break

        # Surface matching locally cached tickers even if omitted from upstream top results.
        q_upper = clean_query.upper()
        for sym, (local_intervals, local_bars) in local_by_symbol.items():
            if len(results) >= bounded_limit:
                break
            if sym in seen_symbols or q_upper not in sym:
                continue
            seen_symbols.add(sym)
            results.append(
                TickerSearchItem(
                    symbol=sym,
                    name="Locally Cached Dataset",
                    cached_locally=True,
                    cached_intervals=sorted(local_intervals),
                    cached_bars=local_bars,
                )
            )

        return TickerSearchResponse(query=clean_query, results=results)

    def download_dataset(
        self,
        req: DatasetDownloadRequest,
    ) -> DatasetDownloadResponse:
        """Download OHLCV bars (and optional metadata) from yfinance into local cache."""
        ohlcv = self.fetch_ohlcv(
            symbol=req.symbol,
            interval=req.interval,
            start=req.start,
            end=req.end,
            adjusted=req.adjusted,
            warmup_bars=req.warmup_bars,
            refresh=req.refresh,
        )

        ticker_meta: TickerMetadata | None = None
        if req.include_metadata:
            try:
                ticker_meta = self.fetch_ticker_metadata(
                    ohlcv.symbol, refresh=req.refresh
                )
            except (TickerNotFoundError, MarketDataUpstreamError):
                ticker_meta = None

        status = self.get_dataset_status(
            symbol=ohlcv.symbol,
            interval=ohlcv.interval,
            start=ohlcv.start,
            end=ohlcv.end,
            adjusted=req.adjusted,
            warmup_bars=req.warmup_bars,
        )
        return DatasetDownloadResponse(
            ohlcv=ohlcv,
            ticker=ticker_meta or status.ticker,
            status=status,
        )

    def fetch_ticker_metadata(
        self,
        symbol: str,
        refresh: bool = False,
    ) -> TickerMetadata:
        """Fetch and cache basic ticker metadata for validation and UI display."""
        clean_symbol = normalize_symbol(symbol)
        now_ts = int(self._now_fn().timestamp())

        if not refresh:
            cached = self.cache.get_ticker_metadata(
                clean_symbol,
                ttl_seconds=self.settings.metadata_cache_ttl_seconds,
                now_ts=now_ts,
            )
            if cached is not None:
                return cached

        try:
            ticker = self._ticker_factory(clean_symbol)
            fast_info = self._safe_mapping(getattr(ticker, "fast_info", None))
            info = self._safe_mapping(getattr(ticker, "info", None))
        except Exception as exc:
            raise MarketDataUpstreamError(
                f"Failed to query Yahoo Finance for '{clean_symbol}': {exc}"
            ) from exc

        price = _first_float(
            fast_info.get("lastPrice"),
            fast_info.get("regularMarketPrice"),
            info.get("regularMarketPrice"),
            info.get("currentPrice"),
        )
        prev_close = _first_float(
            fast_info.get("previousClose"),
            fast_info.get("regularMarketPreviousClose"),
            info.get("previousClose"),
            info.get("regularMarketPreviousClose"),
        )
        name = _first_str(info.get("shortName"), info.get("longName"))
        exchange = _first_str(fast_info.get("exchange"), info.get("exchange"))
        currency = _first_str(fast_info.get("currency"), info.get("currency"))
        quote_type = _first_str(fast_info.get("quoteType"), info.get("quoteType"))
        tz_name = _first_str(fast_info.get("timezone"), info.get("timeZoneFullName"))

        if price is None and prev_close is None and name is None:
            raise TickerNotFoundError(
                f"Ticker '{clean_symbol}' was not found or returned no market metadata."
            )

        metadata = TickerMetadata(
            symbol=clean_symbol,
            valid=True,
            name=name,
            exchange=exchange,
            currency=currency,
            quote_type=quote_type,
            timezone=tz_name,
            regular_market_price=price,
            previous_close=prev_close,
        )
        self.cache.save_ticker_metadata(metadata, now_ts=now_ts)
        return metadata

    def _validate_yahoo_window(
        self,
        spec: IntervalSpec,
        start_dt: datetime,
        end_dt: datetime,
        now_dt: datetime,
    ) -> None:
        if spec.max_age_days is not None:
            oldest_allowed = now_dt - timedelta(days=spec.max_age_days)
            if start_dt < oldest_allowed - timedelta(hours=1):
                raise MarketDataValidationError(
                    f"Interval '{spec.interval}' only supports the last "
                    f"{spec.max_age_days} days on Yahoo Finance."
                )

        if spec.max_range_days is not None:
            span_days = (end_dt - start_dt).total_seconds() / 86400.0
            if span_days > spec.max_range_days + 0.05:
                raise MarketDataValidationError(
                    f"Interval '{spec.interval}' allows at most {spec.max_range_days} "
                    "days per request on Yahoo Finance."
                )

    def _default_end_dt(self, spec: IntervalSpec, now_dt: datetime) -> tuple[datetime, bool]:
        if not spec.is_intraday:
            end_of_today = datetime(
                now_dt.year,
                now_dt.month,
                now_dt.day,
                23,
                59,
                59,
                tzinfo=timezone.utc,
            )
            return end_of_today, True

        floored_ts = (int(now_dt.timestamp()) // spec.seconds_per_bar) * spec.seconds_per_bar
        return datetime.fromtimestamp(floored_ts, tz=timezone.utc), False

    def _compute_warmup_start(
        self,
        spec: IntervalSpec,
        start_dt: datetime,
        end_dt: datetime,
        now_dt: datetime,
        warmup_bars: int,
    ) -> datetime:
        if warmup_bars <= 0:
            return start_dt

        if not spec.is_intraday:
            calendar_days = math.ceil(warmup_bars * (spec.seconds_per_bar / 86400) * 1.65) + 10
        else:
            calendar_days = math.ceil(warmup_bars * (spec.seconds_per_bar / 86400) * 4.5) + 3

        candidate = start_dt - timedelta(days=calendar_days)
        if spec.max_age_days is not None:
            oldest_allowed = now_dt - timedelta(days=spec.max_age_days)
            if candidate < oldest_allowed:
                candidate = oldest_allowed

        if spec.max_range_days is not None:
            min_allowed_for_span = end_dt - timedelta(days=spec.max_range_days)
            if candidate < min_allowed_for_span:
                candidate = min_allowed_for_span

        return min(candidate, start_dt)

    def _download_history(
        self,
        symbol: str,
        interval: str,
        start_dt: datetime,
        end_dt: datetime,
        adjusted: bool,
    ) -> pd.DataFrame:
        try:
            ticker = self._ticker_factory(symbol)
            spec = validate_interval(interval)
            start_arg: str | datetime = (
                start_dt.strftime("%Y-%m-%d") if not spec.is_intraday else start_dt
            )
            end_arg: str | datetime = (
                end_dt.strftime("%Y-%m-%d") if not spec.is_intraday else end_dt
            )
            return ticker.history(
                start=start_arg,
                end=end_arg,
                interval=interval,
                auto_adjust=adjusted,
                actions=False,
            )
        except Exception as exc:
            raise MarketDataUpstreamError(
                f"Failed to fetch {symbol} ({interval}) from Yahoo Finance: {exc}"
            ) from exc

    @staticmethod
    def _safe_mapping(obj: Any) -> dict[str, Any]:
        if obj is None:
            return {}
        if isinstance(obj, dict):
            return obj
        try:
            return dict(obj)
        except Exception:
            result: dict[str, Any] = {}
            for key in (
                "lastPrice",
                "regularMarketPrice",
                "previousClose",
                "regularMarketPreviousClose",
                "exchange",
                "currency",
                "quoteType",
                "timezone",
            ):
                try:
                    val = obj[key] if hasattr(obj, "__getitem__") else getattr(obj, key, None)
                    if val is not None:
                        result[key] = val
                except Exception:
                    continue
            return result


def _first_float(*values: Any) -> float | None:
    for val in values:
        if val is None:
            continue
        try:
            num = float(val)
            if not math.isnan(num):
                return num
        except (TypeError, ValueError):
            continue
    return None


def _first_str(*values: Any) -> str | None:
    for val in values:
        if isinstance(val, str) and val.strip():
            return val.strip()
    return None
