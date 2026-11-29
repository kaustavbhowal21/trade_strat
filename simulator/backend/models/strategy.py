"""Pydantic schemas for strategies, custom rule DSL, backtest runs, comparisons, and sweeps."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

from backend.models.backtest import (
    BacktestConfig,
    BacktestResult,
    IndicatorConfig,
    IndicatorSeriesOutput,
    PerformanceMetrics,
)
from backend.models.market_data import OHLCVBar


class StrategyParamSpec(BaseModel):
    """Metadata describing a configurable strategy parameter for UI rendering."""

    name: str
    label: str
    param_type: Literal["int", "float", "string", "bool"]
    default: int | float | str | bool
    min_value: float | None = None
    max_value: float | None = None
    step: float | None = None
    options: list[str] | None = None
    description: str = ""


class StrategySpec(BaseModel):
    """Catalog metadata describing an available trading strategy."""

    id: str
    name: str
    category: Literal["trend", "mean_reversion", "momentum", "volatility", "custom"]
    description: str
    supports_short: bool = True
    params: list[StrategyParamSpec] = Field(default_factory=list)
    default_indicators: list[IndicatorConfig] = Field(default_factory=list)


class RuleOperand(BaseModel):
    """Operand in a custom strategy condition (price field, indicator output, or constant)."""

    kind: Literal["price", "indicator", "constant"]
    field: Literal["open", "high", "low", "close", "volume"] | None = None
    indicator_key: str | None = None
    output: str = "value"
    value: float | None = None


class RuleCondition(BaseModel):
    """Single comparison or crossover rule between two operands."""

    left: RuleOperand
    operator: Literal["gt", "gte", "lt", "lte", "cross_above", "cross_below"]
    right: RuleOperand


class RuleGroup(BaseModel):
    """Boolean group of conditions combined with ALL (AND) or ANY (OR)."""

    logic: Literal["all", "any"] = "all"
    conditions: list[RuleCondition] = Field(default_factory=list)


class CustomRuleDefinition(BaseModel):
    """Declarative custom strategy defined by indicators and entry/exit rule groups."""

    indicators: list[IndicatorConfig] = Field(default_factory=list)
    entry_long: RuleGroup
    exit_long: RuleGroup | None = None
    entry_short: RuleGroup | None = None
    exit_short: RuleGroup | None = None


class IndicatorComputeRequest(BaseModel):
    """Request payload for fetching OHLCV bars and computing indicators."""

    symbol: str
    interval: str = "1d"
    start: str | None = None
    end: str | None = None
    adjusted: bool = True
    warmup_bars: int = Field(default=0, ge=0, le=1000)
    refresh: bool = False
    indicators: list[IndicatorConfig] = Field(default_factory=list)


class IndicatorComputeResponse(BaseModel):
    """OHLCV bars paired with computed JSON-safe technical indicators."""

    symbol: str
    interval: str
    start: str
    end: str
    warmup_bars: int
    bars: list[OHLCVBar]
    indicators: list[IndicatorSeriesOutput]


class BacktestRunRequest(BaseModel):
    """Request payload for executing a strategy backtest over a target period."""

    symbol: str
    interval: str = "1d"
    start: str | None = None
    end: str | None = None
    adjusted: bool = True
    refresh: bool = False
    strategy_id: str
    params: dict[str, Any] = Field(default_factory=dict)
    custom_rules: CustomRuleDefinition | None = None
    extra_indicators: list[IndicatorConfig] = Field(default_factory=list)
    engine: Literal["event_driven", "vectorized"] = "event_driven"
    auto_warmup: bool = True
    config: BacktestConfig = Field(default_factory=BacktestConfig)


class BacktestRunResponse(BaseModel):
    """Complete backtest response including market bars, indicators, signals, and metrics."""

    symbol: str
    interval: str
    start: str
    end: str
    strategy_id: str
    strategy_name: str
    params: dict[str, Any]
    bars: list[OHLCVBar]
    indicators: list[IndicatorSeriesOutput]
    signals: list[int | None]
    result: BacktestResult


class StrategyRunSpec(BaseModel):
    """Single strategy specification inside a multi-strategy comparison request."""

    label: str | None = None
    strategy_id: str
    params: dict[str, Any] = Field(default_factory=dict)
    custom_rules: CustomRuleDefinition | None = None
    engine: Literal["event_driven", "vectorized"] = "event_driven"


class BacktestCompareRequest(BaseModel):
    """Request to compare multiple strategies on the exact same market window."""

    symbol: str
    interval: str = "1d"
    start: str | None = None
    end: str | None = None
    adjusted: bool = True
    refresh: bool = False
    auto_warmup: bool = True
    config: BacktestConfig = Field(default_factory=BacktestConfig)
    runs: list[StrategyRunSpec] = Field(min_length=1, max_length=6)


class ComparedRunResult(BaseModel):
    """Result for one entry in a side-by-side comparison."""

    label: str
    strategy_id: str
    strategy_name: str
    params: dict[str, Any]
    result: BacktestResult


class BacktestCompareResponse(BaseModel):
    """Side-by-side comparison output across strategies over a shared dataset."""

    symbol: str
    interval: str
    start: str
    end: str
    warmup_bars: int
    runs: list[ComparedRunResult]


class ParameterSweepRequest(BaseModel):
    """Grid-search request varying selected strategy parameters."""

    symbol: str
    interval: str = "1d"
    start: str | None = None
    end: str | None = None
    adjusted: bool = True
    refresh: bool = False
    strategy_id: str
    base_params: dict[str, Any] = Field(default_factory=dict)
    param_grid: dict[str, list[Any]] = Field(min_length=1)
    engine: Literal["vectorized", "event_driven"] = "vectorized"
    sort_by: Literal[
        "sharpe_ratio",
        "total_return_pct",
        "sortino_ratio",
        "calmar_ratio",
        "net_profit",
        "win_rate_pct",
    ] = "sharpe_ratio"
    max_combinations: int = Field(default=100, ge=1, le=250)
    auto_warmup: bool = True
    config: BacktestConfig = Field(default_factory=BacktestConfig)


class SweepResultEntry(BaseModel):
    """Evaluated metrics for one parameter combination in a sweep."""

    rank: int
    params: dict[str, Any]
    metrics: PerformanceMetrics


class ParameterSweepResponse(BaseModel):
    """Ranked parameter sweep summary over a shared market window."""

    symbol: str
    interval: str
    start: str
    end: str
    strategy_id: str
    engine: Literal["vectorized", "event_driven"]
    sort_by: str
    total_combinations: int
    results: list[SweepResultEntry]


class BacktestExportRequest(BacktestRunRequest):
    """Request payload for exporting a backtest trade log (CSV) or full report (JSON)."""

    export_format: Literal["csv", "json"] = "csv"
