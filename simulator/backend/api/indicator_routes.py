"""REST endpoints for listing and computing technical indicators."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request

from backend.models.backtest import IndicatorSpec
from backend.models.strategy import IndicatorComputeRequest, IndicatorComputeResponse
from backend.services.indicators import IndicatorValidationError, list_indicator_specs
from backend.services.market_data import (
    MarketDataUpstreamError,
    MarketDataValidationError,
)
from backend.services.strategy_runner import StrategyRunnerService

router = APIRouter(prefix="/api/indicators", tags=["indicators"])


def get_strategy_runner(request: Request) -> StrategyRunnerService:
    """Resolve the StrategyRunnerService from application state."""
    return request.app.state.strategy_runner


@router.get("", response_model=list[IndicatorSpec])
def get_indicator_catalog() -> list[IndicatorSpec]:
    """List all available technical indicators and their parameter schemas."""
    return list_indicator_specs()


@router.post("/compute", response_model=IndicatorComputeResponse)
def compute_indicators_endpoint(
    payload: IndicatorComputeRequest,
    runner: StrategyRunnerService = Depends(get_strategy_runner),
) -> IndicatorComputeResponse:
    """Fetch OHLCV data for a symbol/range and compute requested indicators."""
    try:
        return runner.compute_indicators_for_symbol(payload)
    except (MarketDataValidationError, IndicatorValidationError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except MarketDataUpstreamError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
