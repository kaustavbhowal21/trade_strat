"""REST endpoints for executing backtests, comparisons, parameter sweeps, and exports."""

from __future__ import annotations

from typing import Callable, TypeVar

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import Response

from backend.models.strategy import (
    BacktestCompareRequest,
    BacktestCompareResponse,
    BacktestExportRequest,
    BacktestRunRequest,
    BacktestRunResponse,
    ParameterSweepRequest,
    ParameterSweepResponse,
)
from backend.services.backtester import BacktestValidationError
from backend.services.exporter import sanitize_filename_token, trades_to_csv
from backend.services.indicators import IndicatorValidationError
from backend.services.market_data import (
    MarketDataUpstreamError,
    MarketDataValidationError,
)
from backend.services.strategy_runner import StrategyRunnerService
from strategies.base import StrategyNotFoundError, StrategyValidationError

router = APIRouter(prefix="/api/backtest", tags=["backtest"])

_T = TypeVar("_T")


def get_strategy_runner(request: Request) -> StrategyRunnerService:
    """Resolve the StrategyRunnerService from application state."""
    return request.app.state.strategy_runner


def _run_or_http_error(fn: Callable[[], _T]) -> _T:
    try:
        return fn()
    except StrategyNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except (
        MarketDataValidationError,
        IndicatorValidationError,
        StrategyValidationError,
        BacktestValidationError,
    ) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except MarketDataUpstreamError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/run", response_model=BacktestRunResponse)
def run_backtest_endpoint(
    payload: BacktestRunRequest,
    runner: StrategyRunnerService = Depends(get_strategy_runner),
) -> BacktestRunResponse:
    """Run a full strategy backtest and return bars, indicators, signals, and metrics."""
    return _run_or_http_error(lambda: runner.run_backtest(payload))


@router.post("/compare", response_model=BacktestCompareResponse)
def compare_strategies_endpoint(
    payload: BacktestCompareRequest,
    runner: StrategyRunnerService = Depends(get_strategy_runner),
) -> BacktestCompareResponse:
    """Compare up to 6 strategies side-by-side on the exact same market window."""
    return _run_or_http_error(lambda: runner.compare_strategies(payload))


@router.post("/sweep", response_model=ParameterSweepResponse)
def sweep_parameters_endpoint(
    payload: ParameterSweepRequest,
    runner: StrategyRunnerService = Depends(get_strategy_runner),
) -> ParameterSweepResponse:
    """Run a parameter grid search and return configurations ranked by target metric."""
    return _run_or_http_error(lambda: runner.run_parameter_sweep(payload))


@router.post("/export")
def export_backtest_endpoint(
    payload: BacktestExportRequest,
    runner: StrategyRunnerService = Depends(get_strategy_runner),
) -> Response:
    """Run a backtest and return a downloadable CSV trade ledger or JSON report."""
    result = _run_or_http_error(lambda: runner.run_backtest(payload))
    sym_tok = sanitize_filename_token(result.symbol)
    strat_tok = sanitize_filename_token(result.strategy_id)

    if payload.export_format == "json":
        filename = f"{sym_tok}_{strat_tok}_report.json"
        return Response(
            content=result.model_dump_json(indent=2),
            media_type="application/json; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )

    filename = f"{sym_tok}_{strat_tok}_trades.csv"
    return Response(
        content=trades_to_csv(result),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
