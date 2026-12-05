"""Pydantic schemas for interactive manual paper trading simulation."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from backend.models.backtest import (
    EquityPoint,
    IndicatorConfig,
    OpenPositionSummary,
    PerformanceMetrics,
    TradeRecord,
)
from backend.models.market_data import OHLCVBar
from backend.models.replay import ReplayIndicatorMeta, ReplayWarmupSnapshot


class ManualSessionConfig(BaseModel):
    """Fixed portfolio capital and execution friction settings for manual trading."""

    initial_capital: float = Field(default=10_000.0, gt=0)
    commission_bps: float = Field(default=10.0, ge=0, le=5000)
    fixed_commission: float = Field(default=0.0, ge=0)
    slippage_bps: float = Field(default=5.0, ge=0, le=5000)
    allow_short: bool = False
    allow_fractional_shares: bool = True
    interval: str = "1d"
    annual_periods: float | None = Field(default=None, gt=0)
    risk_free_rate: float = Field(default=0.0, ge=0, le=0.5)


class ManualStartPayload(BaseModel):
    """Client payload to initialize a manual trading session from a historical timestamp."""

    symbol: str
    interval: str = "1d"
    start: str
    end: str | None = None
    adjusted: bool = True
    refresh: bool = False
    extra_indicators: list[IndicatorConfig] = Field(default_factory=list)
    auto_warmup: bool = True
    config: ManualSessionConfig = Field(default_factory=ManualSessionConfig)
    market_speed_sec: int = Field(default=3600, ge=60, le=604800)
    skip_market_gaps: bool = True
    auto_play: bool = True


class ManualExecutionRecord(BaseModel):
    """Individual manual buy or sell order fill for blotter and chart markers."""

    exec_id: int
    bar_index: int
    timestamp: int
    time: str
    side: Literal["BUY", "SELL"]
    quantity: float
    raw_price: float
    fill_price: float
    notional: float
    commission: float
    slippage_cost: float
    realized_pnl: float
    cash_after: float
    position_qty_after: float


class ManualPortfolioState(BaseModel):
    """Live portfolio, cash, stock holding valuation, and order capacity snapshot."""

    initial_capital: float
    cash: float
    equity: float
    stock_value: float
    position_side: Literal["long", "short", "flat"]
    position_qty: float
    avg_entry_price: float | None = None
    mark_price: float
    unrealized_pnl: float
    unrealized_return_pct: float
    realized_pnl: float
    total_return_pct: float
    total_volume_traded: float
    buy_count: int
    sell_count: int
    max_buy_qty: float
    max_sell_qty: float


class ManualInitMessage(BaseModel):
    """Server message emitted when manual session data & warmup bars are ready."""

    type: Literal["init"] = "init"
    symbol: str
    interval: str
    start: str
    end: str
    total_eval_bars: int
    seconds_per_bar: int
    indicator_meta: list[ReplayIndicatorMeta]
    warmup: list[ReplayWarmupSnapshot]
    portfolio: ManualPortfolioState
    metrics: PerformanceMetrics


class ManualTickMessage(BaseModel):
    """Server frame streaming one or more newly revealed candles and live metrics."""

    type: Literal["tick"] = "tick"
    eval_index: int
    total_eval_bars: int
    bars: list[OHLCVBar]
    indicators: dict[str, dict[str, list[float | None]]]
    equity_points: list[EquityPoint]
    portfolio: ManualPortfolioState
    open_position: OpenPositionSummary | None = None
    metrics: PerformanceMetrics


class ManualOrderAckMessage(BaseModel):
    """Server confirmation after executing a manual buy or sell order."""

    type: Literal["order_filled"] = "order_filled"
    execution: ManualExecutionRecord
    new_trades: list[TradeRecord] = Field(default_factory=list)
    equity_point: EquityPoint
    portfolio: ManualPortfolioState
    open_position: OpenPositionSummary | None = None
    metrics: PerformanceMetrics


class ManualOrderRejectedMessage(BaseModel):
    """Structured rejection sent when a user attempts an invalid/illegal transaction."""

    type: Literal["order_rejected"] = "order_rejected"
    code: str
    detail: str
    side: Literal["buy", "sell"]
    requested_qty: float | None = None


class ManualIndicatorsUpdatedMessage(BaseModel):
    """Server message syncing chart indicator series mid-session."""

    type: Literal["indicators_updated"] = "indicators_updated"
    indicator_meta: list[ReplayIndicatorMeta]
    indicators: dict[str, dict[str, list[float | None]]]


class ManualEndedMessage(BaseModel):
    """Final session evaluation payload sent on manual stop or reaching end date."""

    type: Literal["ended"] = "ended"
    reason: Literal["stopped", "completed"]
    eval_index: int
    total_eval_bars: int
    evaluation_start: str
    evaluation_end: str
    closed_on_stop: bool = False
    forced_closing_execution: ManualExecutionRecord | None = None
    portfolio: ManualPortfolioState
    metrics: PerformanceMetrics
    equity_curve: list[EquityPoint]
    trades: list[TradeRecord]
    executions: list[ManualExecutionRecord]
    open_position: OpenPositionSummary | None = None
