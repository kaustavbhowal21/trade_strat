"""Pydantic schemas for WebSocket live bar-by-bar simulation replay."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

from backend.models.backtest import (
    BacktestConfig,
    EquityPoint,
    IndicatorConfig,
    OpenPositionSummary,
    PerformanceMetrics,
    TradeRecord,
)
from backend.models.market_data import OHLCVBar
from backend.models.strategy import CustomRuleDefinition


class ReplayStartPayload(BaseModel):
    """Configuration payload sent by the client to initialize a live replay session."""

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
    auto_warmup: bool = True
    config: BacktestConfig = Field(default_factory=BacktestConfig)
    speed_ms: int = Field(default=120, ge=10, le=5000)
    auto_play: bool = False


class ReplayIndicatorMeta(BaseModel):
    """Metadata describing an indicator series streamed during replay."""

    key: str
    id: str
    pane: Literal["overlay", "subpane"]
    outputs: list[str]


class ReplayWarmupSnapshot(BaseModel):
    """Initial warmup bars and pre-evaluation indicator history."""

    bar: OHLCVBar
    indicators: dict[str, dict[str, float | None]]


class ReplayInitMessage(BaseModel):
    """Server message emitted immediately after replay session initialization."""

    type: Literal["init"] = "init"
    symbol: str
    interval: str
    start: str
    end: str
    strategy_id: str
    strategy_name: str
    params: dict[str, Any]
    total_eval_bars: int
    indicator_meta: list[ReplayIndicatorMeta]
    warmup: list[ReplayWarmupSnapshot]


class ReplayTickMessage(BaseModel):
    """Real-time single-bar simulation frame pushed over WebSocket."""

    type: Literal["tick"] = "tick"
    eval_index: int
    total_eval_bars: int
    bar: OHLCVBar
    indicators: dict[str, dict[str, float | None]]
    signal: int | None = None
    equity_point: EquityPoint
    new_trades: list[TradeRecord] = Field(default_factory=list)
    open_position: OpenPositionSummary | None = None
    metrics: PerformanceMetrics
