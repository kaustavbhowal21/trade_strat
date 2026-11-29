"""Pydantic models for market data, ticker metadata, and caching."""

from pydantic import BaseModel, Field


class IntervalSpec(BaseModel):
    """Metadata describing a supported market data timeframe."""

    interval: str
    label: str
    is_intraday: bool
    seconds_per_bar: int
    max_age_days: int | None = Field(
        default=None,
        description="Maximum days back from today supported by Yahoo Finance.",
    )
    max_range_days: int | None = Field(
        default=None,
        description="Maximum span in days allowed in a single request.",
    )
    default_lookback_days: int


class OHLCVBar(BaseModel):
    """Normalized candlestick bar ready for charting and backtesting."""

    timestamp: int = Field(description="UTC Unix epoch timestamp in seconds.")
    time: str = Field(
        description="YYYY-MM-DD for daily+ bars or UTC ISO-8601 string for intraday bars."
    )
    open: float
    high: float
    low: float
    close: float
    volume: int


class TickerMetadata(BaseModel):
    """Basic instrument metadata and latest reference quote."""

    symbol: str
    valid: bool = True
    name: str | None = None
    exchange: str | None = None
    currency: str | None = None
    quote_type: str | None = None
    timezone: str | None = None
    regular_market_price: float | None = None
    previous_close: float | None = None


class OHLCVResponse(BaseModel):
    """Response payload for historical OHLCV market data requests."""

    symbol: str
    interval: str
    start: str
    end: str
    adjusted: bool
    cache_hit: bool
    bar_count: int
    warmup_bars: int = 0
    warning: str | None = None
    bars: list[OHLCVBar]


class CachedSeriesSummary(BaseModel):
    """Summary of one cached (symbol, interval, adjusted) bar series."""

    symbol: str
    interval: str
    adjusted: bool
    bar_count: int
    earliest_time: str | None = None
    latest_time: str | None = None


class CacheStatsResponse(BaseModel):
    """Overview of locally cached market datasets."""

    db_path: str
    cached_series_count: int
    total_bars: int
    series: list[CachedSeriesSummary]


class CacheClearResponse(BaseModel):
    """Result summary after clearing cached market data."""

    deleted_bars: int
    deleted_windows: int
    symbol: str | None = None
