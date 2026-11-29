"""REST endpoints for discovering trading strategies and parameter schemas."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request

from backend.models.strategy import StrategySpec
from backend.services.strategy_runner import StrategyRegistry
from strategies.base import StrategyNotFoundError

router = APIRouter(prefix="/api/strategies", tags=["strategies"])


def get_strategy_registry(request: Request) -> StrategyRegistry:
    """Resolve the StrategyRegistry from application state."""
    return request.app.state.strategy_registry


@router.get("", response_model=list[StrategySpec])
def list_strategies(
    registry: StrategyRegistry = Depends(get_strategy_registry),
) -> list[StrategySpec]:
    """List all built-in presets, discovered plugins, and custom_rules schema."""
    return registry.list_specs()


@router.get("/{strategy_id}", response_model=StrategySpec)
def get_strategy(
    strategy_id: str,
    registry: StrategyRegistry = Depends(get_strategy_registry),
) -> StrategySpec:
    """Get metadata and parameter definitions for a single strategy."""
    try:
        return registry.get_spec(strategy_id)
    except StrategyNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
