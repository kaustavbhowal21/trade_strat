"""Market data and cache management REST endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, Request

from backend.models.market_data import (
    CacheClearResponse,
    CacheStatsResponse,
    DatasetDownloadRequest,
    DatasetDownloadResponse,
    DatasetStatusResponse,
    IntervalSpec,
    OHLCVResponse,
    TickerMetadata,
    TickerSearchResponse,
)
from backend.services.market_data import (
    MarketDataService,
    MarketDataUpstreamError,
    MarketDataValidationError,
    TickerNotFoundError,
    normalize_symbol,
)

router = APIRouter(prefix="/api/data", tags=["market-data"])


def get_market_data_service(request: Request) -> MarketDataService:
    """Resolve the MarketDataService instance from application state."""
    return request.app.state.market_data_service


@router.get("/intervals", response_model=list[IntervalSpec])
def list_supported_intervals(
    service: MarketDataService = Depends(get_market_data_service),
) -> list[IntervalSpec]:
    """List supported OHLCV intervals and their Yahoo Finance lookback constraints."""
    return service.list_intervals()


@router.get("/ohlcv", response_model=OHLCVResponse)
def get_ohlcv(
    symbol: str = Query(..., description="Ticker symbol (e.g. AAPL, SPY, BTC-USD)"),
    interval: str = Query(default="1d", description="Bar timeframe (e.g. 1m, 5m, 1h, 1d, 1wk)"),
    start: str | None = Query(default=None, description="Start date/time (YYYY-MM-DD or ISO-8601)"),
    end: str | None = Query(default=None, description="End date/time (YYYY-MM-DD or ISO-8601)"),
    adjusted: bool = Query(default=True, description="Adjust prices for splits and dividends"),
    warmup_bars: int = Query(default=0, ge=0, le=1000, description="Extra pre-start bars for indicators"),
    refresh: bool = Query(default=False, description="Bypass local cache and re-fetch from yfinance"),
    service: MarketDataService = Depends(get_market_data_service),
) -> OHLCVResponse:
    """Fetch normalized historical OHLCV bars for a symbol and timeframe."""
    try:
        return service.fetch_ohlcv(
            symbol=symbol,
            interval=interval,
            start=start,
            end=end,
            adjusted=adjusted,
            warmup_bars=warmup_bars,
            refresh=refresh,
        )
    except MarketDataValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except MarketDataUpstreamError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.get("/search", response_model=TickerSearchResponse)
def search_tickers(
    q: str = Query(..., min_length=1, max_length=64, description="Ticker or company search query"),
    limit: int = Query(default=15, ge=1, le=25, description="Max number of results"),
    service: MarketDataService = Depends(get_market_data_service),
) -> TickerSearchResponse:
    """Search global Yahoo Finance instruments and annotate locally cached datasets."""
    try:
        return service.search_tickers(query=q, limit=limit)
    except MarketDataValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except MarketDataUpstreamError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.get("/dataset-status", response_model=DatasetStatusResponse)
def get_dataset_status(
    symbol: str = Query(..., description="Ticker symbol"),
    interval: str = Query(default="1d", description="Bar timeframe"),
    start: str | None = Query(default=None, description="Start date/time"),
    end: str | None = Query(default=None, description="End date/time"),
    adjusted: bool = Query(default=True, description="Adjusted closes flag"),
    warmup_bars: int = Query(default=0, ge=0, le=1000, description="Warm-up bars"),
    service: MarketDataService = Depends(get_market_data_service),
) -> DatasetStatusResponse:
    """Inspect whether a ticker's dataset is downloaded locally without calling yfinance."""
    try:
        return service.get_dataset_status(
            symbol=symbol,
            interval=interval,
            start=start,
            end=end,
            adjusted=adjusted,
            warmup_bars=warmup_bars,
        )
    except MarketDataValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/download", response_model=DatasetDownloadResponse)
def download_dataset(
    payload: DatasetDownloadRequest,
    service: MarketDataService = Depends(get_market_data_service),
) -> DatasetDownloadResponse:
    """Download a ticker's historical OHLCV dataset from yfinance and store locally."""
    try:
        return service.download_dataset(payload)
    except MarketDataValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except MarketDataUpstreamError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.get("/ticker/{symbol}", response_model=TickerMetadata)
def get_ticker_metadata(
    symbol: str,
    refresh: bool = Query(default=False, description="Bypass cached ticker metadata"),
    service: MarketDataService = Depends(get_market_data_service),
) -> TickerMetadata:
    """Validate a ticker symbol and fetch instrument metadata."""
    try:
        return service.fetch_ticker_metadata(symbol=symbol, refresh=refresh)
    except MarketDataValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except TickerNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except MarketDataUpstreamError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.get("/cache", response_model=CacheStatsResponse)
def get_cache_stats(
    service: MarketDataService = Depends(get_market_data_service),
) -> CacheStatsResponse:
    """Return summary statistics of locally cached OHLCV series."""
    return service.cache.stats()


@router.delete("/cache", response_model=CacheClearResponse)
def clear_cache(
    symbol: str | None = Query(default=None, description="Optional ticker symbol to clear"),
    service: MarketDataService = Depends(get_market_data_service),
) -> CacheClearResponse:
    """Clear cached OHLCV bars and metadata (for one symbol or all symbols)."""
    try:
        clean_symbol = normalize_symbol(symbol) if symbol else None
    except MarketDataValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return service.cache.clear(symbol=clean_symbol)
