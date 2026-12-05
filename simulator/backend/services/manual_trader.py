"""Stateful manual paper-trading simulation engine with strict order validation."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Literal

from backend.models.backtest import (
    EquityPoint,
    OpenPositionSummary,
    PerformanceMetrics,
    TradeRecord,
)
from backend.models.manual_trade import (
    ManualExecutionRecord,
    ManualPortfolioState,
    ManualSessionConfig,
)
from backend.models.market_data import OHLCVBar
from backend.services.metrics import compute_performance_metrics

_EPS = 1e-9


class ManualOrderValidationError(ValueError):
    """Raised when a manual buy/sell request violates portfolio or market rules."""

    def __init__(self, code: str, detail: str) -> None:
        super().__init__(detail)
        self.code = code
        self.detail = detail


@dataclass
class _ManualPosition:
    side: Literal["long", "short"]
    quantity: float
    avg_entry_price: float
    entry_timestamp: int
    entry_time: str
    entry_bar_index: int
    entry_commission: float
    entry_slippage: float


@dataclass
class ManualOrderFillResult:
    """Result returned by ManualTradingSession.place_order."""

    execution: ManualExecutionRecord
    closed_trades: list[TradeRecord]
    equity_point: EquityPoint
    portfolio: ManualPortfolioState
    open_position: OpenPositionSummary | None
    metrics: PerformanceMetrics


class ManualTradingSession:
    """Bar-by-bar interactive manual trading engine under a fixed initial portfolio."""

    def __init__(
        self,
        symbol: str,
        config: ManualSessionConfig,
        benchmark_anchor_price: float,
    ) -> None:
        self.symbol = symbol
        self.config = config
        self.benchmark_anchor_price = benchmark_anchor_price

        self.cash: float = float(config.initial_capital)
        self.position: _ManualPosition | None = None
        self.realized_pnl: float = 0.0
        self.total_volume_traded: float = 0.0
        self.buy_count: int = 0
        self.sell_count: int = 0

        self.trades: list[TradeRecord] = []
        self.executions: list[ManualExecutionRecord] = []
        self.equity_curve: list[EquityPoint] = []
        self._next_trade_id: int = 1
        self._next_exec_id: int = 1

        self.peak_equity: float = float(config.initial_capital)
        self._peak_before_current_bar: float = float(config.initial_capital)
        self.current_bar: OHLCVBar | None = None
        self.current_eval_index: int = -1
        self.ended: bool = False

    def step_bar(
        self,
        bar: OHLCVBar,
        *,
        is_warmup: bool = False,
    ) -> EquityPoint | None:
        """Advance market state by one candle and update mark-to-market equity."""
        if is_warmup:
            self.current_bar = bar
            return None

        self.current_eval_index += 1
        self.current_bar = bar
        self._peak_before_current_bar = self.peak_equity
        point = self._build_equity_point(bar)
        self.peak_equity = max(self._peak_before_current_bar, point.equity)
        self.equity_curve.append(point)
        return point

    def place_order(
        self,
        side: Literal["buy", "sell"],
        quantity: float | int | str,
    ) -> ManualOrderFillResult:
        """Validate and immediately fill a manual market buy/sell order at current bar close."""
        if self.ended:
            raise ManualOrderValidationError(
                "SESSION_ENDED",
                "Cannot place orders after the trading session has ended.",
            )
        if self.current_bar is None or self.current_eval_index < 0:
            raise ManualOrderValidationError(
                "MARKET_NOT_STARTED",
                "Wait for at least one evaluation candle before placing an order.",
            )

        qty = self._parse_and_validate_qty(quantity)
        bar = self.current_bar
        raw_price = float(bar.close)
        if not math.isfinite(raw_price) or raw_price <= 0:
            raise ManualOrderValidationError(
                "INVALID_PRICE",
                f"Invalid market price ({raw_price}) on {bar.time}.",
            )

        slip_frac = self.config.slippage_bps / 10_000.0
        comm_rate = self.config.commission_bps / 10_000.0
        fixed_comm = self.config.fixed_commission

        closed_trades: list[TradeRecord] = []
        realized_delta = 0.0

        if side == "buy":
            fill_price = raw_price * (1.0 + slip_frac)
            realized_delta = self._execute_buy(
                qty=qty,
                raw_price=raw_price,
                fill_price=fill_price,
                comm_rate=comm_rate,
                fixed_comm=fixed_comm,
                bar=bar,
                closed_trades=closed_trades,
            )
            self.buy_count += 1
            exec_side: Literal["BUY", "SELL"] = "BUY"
        elif side == "sell":
            fill_price = max(0.0, raw_price * (1.0 - slip_frac))
            if fill_price <= 0:
                raise ManualOrderValidationError(
                    "INVALID_FILL_PRICE",
                    "Computed sell fill price must be positive.",
                )
            realized_delta = self._execute_sell(
                qty=qty,
                raw_price=raw_price,
                fill_price=fill_price,
                comm_rate=comm_rate,
                fixed_comm=fixed_comm,
                bar=bar,
                closed_trades=closed_trades,
            )
            self.sell_count += 1
            exec_side = "SELL"
        else:
            raise ManualOrderValidationError(
                "INVALID_SIDE",
                f"Unsupported order side '{side}'. Use 'buy' or 'sell'.",
            )

        notional = qty * fill_price
        total_comm = notional * comm_rate + fixed_comm
        total_slip = qty * abs(fill_price - raw_price)
        self.total_volume_traded += qty

        execution = ManualExecutionRecord(
            exec_id=self._next_exec_id,
            bar_index=self.current_eval_index,
            timestamp=bar.timestamp,
            time=bar.time,
            side=exec_side,
            quantity=float(qty),
            raw_price=float(raw_price),
            fill_price=float(fill_price),
            notional=float(notional),
            commission=float(total_comm),
            slippage_cost=float(total_slip),
            realized_pnl=float(realized_delta),
            cash_after=float(self.cash),
            position_qty_after=float(self._signed_qty()),
        )
        self._next_exec_id += 1
        self.executions.append(execution)

        # Refresh current bar's equity point so equity curve and live metrics stay in sync.
        updated_point = self._build_equity_point(bar)
        self.peak_equity = max(self._peak_before_current_bar, updated_point.equity)
        if self.equity_curve:
            self.equity_curve[-1] = updated_point
        else:
            self.equity_curve.append(updated_point)

        return ManualOrderFillResult(
            execution=execution,
            closed_trades=closed_trades,
            equity_point=updated_point,
            portfolio=self.get_portfolio_state(),
            open_position=self.get_open_position_summary(),
            metrics=self.compute_metrics(),
        )

    def finalize(
        self,
        *,
        close_open_position: bool = False,
    ) -> ManualExecutionRecord | None:
        """Finalize session on manual stop or completion, optionally liquidating open holdings."""
        if self.ended:
            return None

        closing_exec: ManualExecutionRecord | None = None
        if close_open_position and self.position is not None and self.current_bar is not None:
            qty = self.position.quantity
            close_side: Literal["buy", "sell"] = (
                "sell" if self.position.side == "long" else "buy"
            )
            fill_res = self.place_order(close_side, qty)
            closing_exec = fill_res.execution

        self.ended = True
        return closing_exec

    def compute_metrics(self) -> PerformanceMetrics:
        """Compute full return, risk, drawdown, and trade metrics for the current session."""
        extra_comm, extra_slip = self.open_position_costs()
        return compute_performance_metrics(
            initial_capital=self.config.initial_capital,
            equity_curve=self.equity_curve,
            trades=self.trades,
            interval=self.config.interval,
            annual_periods=self.config.annual_periods,
            risk_free_rate=self.config.risk_free_rate,
            extra_commissions=extra_comm,
            extra_slippage_cost=extra_slip,
        )

    def open_position_costs(self) -> tuple[float, float]:
        if self.position is None:
            return 0.0, 0.0
        return self.position.entry_commission, self.position.entry_slippage

    def get_open_position_summary(self) -> OpenPositionSummary | None:
        if self.position is None:
            return None
        pos = self.position
        mark_price = float(self.current_bar.close) if self.current_bar is not None else pos.avg_entry_price
        if pos.side == "long":
            unrealized = (mark_price - pos.avg_entry_price) * pos.quantity - pos.entry_commission
            ret_pct = ((mark_price / pos.avg_entry_price) - 1.0) * 100.0 if pos.avg_entry_price > 0 else 0.0
        else:
            unrealized = (pos.avg_entry_price - mark_price) * pos.quantity - pos.entry_commission
            ret_pct = ((pos.avg_entry_price / mark_price) - 1.0) * 100.0 if mark_price > 0 else 0.0

        return OpenPositionSummary(
            side=pos.side,
            entry_timestamp=pos.entry_timestamp,
            entry_time=pos.entry_time,
            entry_price=float(pos.avg_entry_price),
            mark_price=float(mark_price),
            quantity=float(pos.quantity),
            unrealized_pnl=float(unrealized),
            unrealized_return_pct=float(ret_pct),
        )

    def get_portfolio_state(self) -> ManualPortfolioState:
        """Return current portfolio, cash, stock value, and order capacity snapshot."""
        mark_price = float(self.current_bar.close) if self.current_bar is not None else float(self.benchmark_anchor_price)
        signed_qty = self._signed_qty()
        stock_value = signed_qty * mark_price
        equity = self.cash + stock_value
        open_summary = self.get_open_position_summary()
        unrealized = open_summary.unrealized_pnl if open_summary is not None else 0.0
        unrealized_pct = open_summary.unrealized_return_pct if open_summary is not None else 0.0
        total_return_pct = (
            ((equity / self.config.initial_capital) - 1.0) * 100.0
            if self.config.initial_capital > 0
            else 0.0
        )

        return ManualPortfolioState(
            initial_capital=float(self.config.initial_capital),
            cash=float(self.cash),
            equity=float(equity),
            stock_value=float(stock_value),
            position_side=self.position.side if self.position is not None else "flat",
            position_qty=float(signed_qty),
            avg_entry_price=float(self.position.avg_entry_price) if self.position is not None else None,
            mark_price=float(mark_price),
            unrealized_pnl=float(unrealized),
            unrealized_return_pct=float(unrealized_pct),
            realized_pnl=float(self.realized_pnl),
            total_return_pct=float(total_return_pct),
            total_volume_traded=float(self.total_volume_traded),
            buy_count=self.buy_count,
            sell_count=self.sell_count,
            max_buy_qty=float(self._compute_max_buy_qty(mark_price)),
            max_sell_qty=float(self._compute_max_sell_qty(mark_price)),
        )

    def _parse_and_validate_qty(self, raw_qty: float | int | str) -> float:
        try:
            qty = float(raw_qty)
        except (TypeError, ValueError) as exc:
            raise ManualOrderValidationError(
                "INVALID_QUANTITY",
                "Enter a valid numeric trade volume.",
            ) from exc

        if not math.isfinite(qty) or qty <= 0:
            raise ManualOrderValidationError(
                "NON_POSITIVE_QUANTITY",
                "Trade volume must be greater than 0.",
            )

        if not self.config.allow_fractional_shares and abs(qty - round(qty)) > 1e-6:
            raise ManualOrderValidationError(
                "FRACTIONAL_DISABLED",
                f"Fractional shares are disabled. Enter a whole-number volume (received {qty}).",
            )

        return float(round(qty)) if not self.config.allow_fractional_shares else float(qty)

    def _execute_buy(
        self,
        *,
        qty: float,
        raw_price: float,
        fill_price: float,
        comm_rate: float,
        fixed_comm: float,
        bar: OHLCVBar,
        closed_trades: list[TradeRecord],
    ) -> float:
        if self.position is None or self.position.side == "long":
            notional = qty * fill_price
            commission = notional * comm_rate + fixed_comm
            total_cost = notional + commission
            if total_cost > self.cash + _EPS:
                max_qty = self._compute_max_buy_qty(raw_price)
                raise ManualOrderValidationError(
                    "INSUFFICIENT_FUNDS",
                    f"Insufficient funds to buy {qty:g} {self.symbol}: requires "
                    f"${total_cost:,.2f} (incl. ${commission:,.2f} fee), available cash "
                    f"is ${self.cash:,.2f}. Max affordable: {max_qty:.4f}.",
                )

            slip_cost = qty * abs(fill_price - raw_price)
            self.cash -= total_cost
            if abs(self.cash) < 1e-9:
                self.cash = 0.0

            if self.position is None:
                self.position = _ManualPosition(
                    side="long",
                    quantity=qty,
                    avg_entry_price=fill_price,
                    entry_timestamp=bar.timestamp,
                    entry_time=bar.time,
                    entry_bar_index=self.current_eval_index,
                    entry_commission=commission,
                    entry_slippage=slip_cost,
                )
            else:
                new_qty = self.position.quantity + qty
                weighted_entry = (
                    (self.position.avg_entry_price * self.position.quantity)
                    + (fill_price * qty)
                ) / new_qty
                self.position.quantity = new_qty
                self.position.avg_entry_price = weighted_entry
                self.position.entry_commission += commission
                self.position.entry_slippage += slip_cost
            return 0.0

        # Currently short: covering short, and possibly opening a remaining long.
        pos = self.position
        cover_qty = min(qty, pos.quantity)
        open_qty = max(0.0, qty - pos.quantity)

        cover_ratio = cover_qty / pos.quantity if pos.quantity > 0 else 1.0
        entry_comm_share = pos.entry_commission * cover_ratio
        entry_slip_share = pos.entry_slippage * cover_ratio

        if open_qty > _EPS:
            # Split total fixed commission proportionally if flipping sides.
            cover_notional = cover_qty * fill_price
            open_notional = open_qty * fill_price
            cover_comm = cover_notional * comm_rate + fixed_comm * (cover_qty / qty)
            open_comm = open_notional * comm_rate + fixed_comm * (open_qty / qty)
            projected_cash_after_cover = self.cash - (cover_notional + cover_comm)
            if open_notional + open_comm > projected_cash_after_cover + _EPS:
                raise ManualOrderValidationError(
                    "INSUFFICIENT_FUNDS",
                    f"Covering {cover_qty:g} short shares and buying {open_qty:g} long shares "
                    f"exceeds available cash (${self.cash:,.2f}).",
                )
        else:
            cover_notional = cover_qty * fill_price
            cover_comm = cover_notional * comm_rate + fixed_comm
            open_notional = 0.0
            open_comm = 0.0

        cover_slip = cover_qty * abs(fill_price - raw_price)
        self.cash -= cover_notional + cover_comm
        gross_pnl = (pos.avg_entry_price - fill_price) * cover_qty
        total_comm = entry_comm_share + cover_comm
        total_slip = entry_slip_share + cover_slip
        net_pnl = gross_pnl - total_comm
        entry_notional = pos.avg_entry_price * cover_qty
        ret_pct = (net_pnl / entry_notional * 100.0) if entry_notional > 0 else 0.0

        trade = TradeRecord(
            trade_id=self._next_trade_id,
            side="short",
            entry_timestamp=pos.entry_timestamp,
            entry_time=pos.entry_time,
            entry_price=float(pos.avg_entry_price),
            exit_timestamp=bar.timestamp,
            exit_time=bar.time,
            exit_price=float(fill_price),
            quantity=float(cover_qty),
            gross_pnl=float(gross_pnl),
            commission_paid=float(total_comm),
            slippage_cost=float(total_slip),
            net_pnl=float(net_pnl),
            return_pct=float(ret_pct),
            holding_bars=max(0, self.current_eval_index - pos.entry_bar_index),
            exit_reason="manual",
        )
        self._next_trade_id += 1
        self.trades.append(trade)
        closed_trades.append(trade)
        self.realized_pnl += net_pnl

        remaining_short = pos.quantity - cover_qty
        if remaining_short > _EPS:
            pos.quantity = remaining_short
            pos.entry_commission = max(0.0, pos.entry_commission - entry_comm_share)
            pos.entry_slippage = max(0.0, pos.entry_slippage - entry_slip_share)
        else:
            self.position = None

        if open_qty > _EPS:
            open_slip = open_qty * abs(fill_price - raw_price)
            self.cash -= open_notional + open_comm
            if abs(self.cash) < 1e-9:
                self.cash = 0.0
            self.position = _ManualPosition(
                side="long",
                quantity=open_qty,
                avg_entry_price=fill_price,
                entry_timestamp=bar.timestamp,
                entry_time=bar.time,
                entry_bar_index=self.current_eval_index,
                entry_commission=open_comm,
                entry_slippage=open_slip,
            )

        return net_pnl

    def _execute_sell(
        self,
        *,
        qty: float,
        raw_price: float,
        fill_price: float,
        comm_rate: float,
        fixed_comm: float,
        bar: OHLCVBar,
        closed_trades: list[TradeRecord],
    ) -> float:
        # 1. Flat -> opening short (only if allow_short is enabled).
        if self.position is None:
            if not self.config.allow_short:
                raise ManualOrderValidationError(
                    "SHORT_DISABLED",
                    f"Cannot sell {qty:g} {self.symbol}: you hold 0 shares and short selling is disabled.",
                )
            notional = qty * fill_price
            commission = notional * comm_rate + fixed_comm
            equity_now = self.cash
            if notional + commission > equity_now + _EPS:
                max_short = self._compute_max_sell_qty(raw_price)
                raise ManualOrderValidationError(
                    "INSUFFICIENT_MARGIN",
                    f"Shorting {qty:g} {self.symbol} (${notional:,.2f} + ${commission:,.2f} fee) "
                    f"exceeds available equity collateral (${equity_now:,.2f}). Max short: {max_short:.4f}.",
                )
            slip_cost = qty * abs(fill_price - raw_price)
            self.cash += notional - commission
            self.position = _ManualPosition(
                side="short",
                quantity=qty,
                avg_entry_price=fill_price,
                entry_timestamp=bar.timestamp,
                entry_time=bar.time,
                entry_bar_index=self.current_eval_index,
                entry_commission=commission,
                entry_slippage=slip_cost,
            )
            return 0.0

        # 2. Already short -> increasing short position.
        if self.position.side == "short":
            notional = qty * fill_price
            commission = notional * comm_rate + fixed_comm
            equity_now = self.cash - self.position.quantity * raw_price
            existing_short_notional = self.position.quantity * fill_price
            if existing_short_notional + notional + commission > equity_now + _EPS:
                max_short = self._compute_max_sell_qty(raw_price)
                raise ManualOrderValidationError(
                    "INSUFFICIENT_MARGIN",
                    f"Adding {qty:g} short shares exceeds 100% equity collateral. "
                    f"Max additional short: {max_short:.4f}.",
                )
            slip_cost = qty * abs(fill_price - raw_price)
            self.cash += notional - commission
            new_qty = self.position.quantity + qty
            self.position.avg_entry_price = (
                (self.position.avg_entry_price * self.position.quantity)
                + (fill_price * qty)
            ) / new_qty
            self.position.quantity = new_qty
            self.position.entry_commission += commission
            self.position.entry_slippage += slip_cost
            return 0.0

        # 3. Currently long -> closing partial/full long, optionally flipping short.
        pos = self.position
        if qty > pos.quantity + _EPS and not self.config.allow_short:
            raise ManualOrderValidationError(
                "INSUFFICIENT_HOLDINGS",
                f"Cannot sell {qty:g} {self.symbol}: you only hold {pos.quantity:.4f} shares "
                "(short selling is disabled).",
            )

        sell_qty = min(qty, pos.quantity)
        short_qty = max(0.0, qty - pos.quantity)

        sell_ratio = sell_qty / pos.quantity if pos.quantity > 0 else 1.0
        entry_comm_share = pos.entry_commission * sell_ratio
        entry_slip_share = pos.entry_slippage * sell_ratio

        if short_qty > _EPS:
            sell_notional = sell_qty * fill_price
            short_notional = short_qty * fill_price
            sell_comm = sell_notional * comm_rate + fixed_comm * (sell_qty / qty)
            short_comm = short_notional * comm_rate + fixed_comm * (short_qty / qty)
            projected_equity = self.cash + sell_notional - sell_comm
            if short_notional + short_comm > projected_equity + _EPS:
                raise ManualOrderValidationError(
                    "INSUFFICIENT_MARGIN",
                    f"Closing {sell_qty:g} long shares and shorting {short_qty:g} shares "
                    f"exceeds post-close equity collateral (${projected_equity:,.2f}).",
                )
        else:
            sell_notional = sell_qty * fill_price
            sell_comm = sell_notional * comm_rate + fixed_comm
            short_notional = 0.0
            short_comm = 0.0

        sell_slip = sell_qty * abs(fill_price - raw_price)
        self.cash += sell_notional - sell_comm
        gross_pnl = (fill_price - pos.avg_entry_price) * sell_qty
        total_comm = entry_comm_share + sell_comm
        total_slip = entry_slip_share + sell_slip
        net_pnl = gross_pnl - total_comm
        entry_notional = pos.avg_entry_price * sell_qty
        ret_pct = (net_pnl / entry_notional * 100.0) if entry_notional > 0 else 0.0

        trade = TradeRecord(
            trade_id=self._next_trade_id,
            side="long",
            entry_timestamp=pos.entry_timestamp,
            entry_time=pos.entry_time,
            entry_price=float(pos.avg_entry_price),
            exit_timestamp=bar.timestamp,
            exit_time=bar.time,
            exit_price=float(fill_price),
            quantity=float(sell_qty),
            gross_pnl=float(gross_pnl),
            commission_paid=float(total_comm),
            slippage_cost=float(total_slip),
            net_pnl=float(net_pnl),
            return_pct=float(ret_pct),
            holding_bars=max(0, self.current_eval_index - pos.entry_bar_index),
            exit_reason="manual",
        )
        self._next_trade_id += 1
        self.trades.append(trade)
        closed_trades.append(trade)
        self.realized_pnl += net_pnl

        remaining_long = pos.quantity - sell_qty
        if remaining_long > _EPS:
            pos.quantity = remaining_long
            pos.entry_commission = max(0.0, pos.entry_commission - entry_comm_share)
            pos.entry_slippage = max(0.0, pos.entry_slippage - entry_slip_share)
        else:
            self.position = None

        if short_qty > _EPS:
            short_slip = short_qty * abs(fill_price - raw_price)
            self.cash += short_notional - short_comm
            self.position = _ManualPosition(
                side="short",
                quantity=short_qty,
                avg_entry_price=fill_price,
                entry_timestamp=bar.timestamp,
                entry_time=bar.time,
                entry_bar_index=self.current_eval_index,
                entry_commission=short_comm,
                entry_slippage=short_slip,
            )

        return net_pnl

    def _signed_qty(self) -> float:
        if self.position is None:
            return 0.0
        return (
            self.position.quantity
            if self.position.side == "long"
            else -self.position.quantity
        )

    def _compute_max_buy_qty(self, raw_price: float) -> float:
        if raw_price <= 0:
            return 0.0
        slip_frac = self.config.slippage_bps / 10_000.0
        comm_rate = self.config.commission_bps / 10_000.0
        fixed_comm = self.config.fixed_commission
        fill_price = raw_price * (1.0 + slip_frac)
        if fill_price <= 0:
            return 0.0

        if self.position is not None and self.position.side == "short":
            short_qty = self.position.quantity
            cash_after_cover = self.cash - (short_qty * fill_price * (1.0 + comm_rate) + fixed_comm)
            extra_long = 0.0
            if cash_after_cover > fixed_comm:
                max_notional = max(0.0, (cash_after_cover - fixed_comm) / (1.0 + comm_rate))
                extra_long = max_notional / fill_price
            raw_max = short_qty + extra_long
        else:
            max_notional = max(0.0, (self.cash - fixed_comm) / (1.0 + comm_rate))
            raw_max = max_notional / fill_price

        if not self.config.allow_fractional_shares:
            return float(math.floor(raw_max))
        return max(0.0, float(raw_max))

    def _compute_max_sell_qty(self, raw_price: float) -> float:
        if raw_price <= 0:
            return 0.0
        if not self.config.allow_short:
            if self.position is not None and self.position.side == "long":
                qty = self.position.quantity
                return float(math.floor(qty)) if not self.config.allow_fractional_shares else float(qty)
            return 0.0

        slip_frac = self.config.slippage_bps / 10_000.0
        comm_rate = self.config.commission_bps / 10_000.0
        fixed_comm = self.config.fixed_commission
        fill_price = max(0.0, raw_price * (1.0 - slip_frac))
        if fill_price <= 0:
            return 0.0

        equity_now = self.cash + self._signed_qty() * raw_price
        if self.position is not None and self.position.side == "long":
            long_qty = self.position.quantity
            proj_eq = self.cash + long_qty * fill_price * (1.0 - comm_rate) - fixed_comm
            max_short_notional = max(0.0, (proj_eq - fixed_comm) / (1.0 + comm_rate))
            raw_max = long_qty + max_short_notional / fill_price
        elif self.position is not None and self.position.side == "short":
            existing_short_notional = self.position.quantity * fill_price
            rem_collateral = max(0.0, equity_now - existing_short_notional - fixed_comm)
            raw_max = (rem_collateral / (1.0 + comm_rate)) / fill_price
        else:
            max_notional = max(0.0, (equity_now - fixed_comm) / (1.0 + comm_rate))
            raw_max = max_notional / fill_price

        if not self.config.allow_fractional_shares:
            return float(math.floor(raw_max))
        return max(0.0, float(raw_max))

    def _build_equity_point(self, bar: OHLCVBar) -> EquityPoint:
        signed_qty = self._signed_qty()
        equity = self.cash + signed_qty * float(bar.close)
        peak = max(self._peak_before_current_bar, equity)
        dd_pct = ((equity / peak) - 1.0) * 100.0 if peak > 0 else 0.0
        bench_equity = (
            self.config.initial_capital * (float(bar.close) / self.benchmark_anchor_price)
            if self.benchmark_anchor_price > 0
            else self.config.initial_capital
        )
        return EquityPoint(
            timestamp=bar.timestamp,
            time=bar.time,
            equity=float(equity),
            cash=float(self.cash),
            position_qty=float(signed_qty),
            close=float(bar.close),
            benchmark_equity=float(bench_equity),
            drawdown_pct=float(min(0.0, dd_pct)),
        )
