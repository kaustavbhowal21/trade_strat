"""Dual backtesting engines: stateful Event-Driven simulator and fast Vectorized engine."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Literal, Sequence

import numpy as np
import pandas as pd

from backend.models.backtest import (
    BacktestConfig,
    BacktestResult,
    EquityPoint,
    OpenPositionSummary,
    TradeRecord,
)
from backend.models.market_data import OHLCVBar
from backend.services.indicators import bars_to_dataframe, compute_atr
from backend.services.metrics import compute_performance_metrics


class BacktestValidationError(ValueError):
    """Raised when backtest inputs or signals are invalid."""


@dataclass
class _PositionState:
    side: Literal["long", "short"]
    quantity: float
    entry_timestamp: int
    entry_time: str
    entry_price: float
    entry_bar_index: int
    entry_commission: float
    entry_slippage: float
    peak_price: float
    trough_price: float


@dataclass
class _PendingOrder:
    target_side: Literal["long", "short", "flat"]


@dataclass
class StepEvent:
    """Result of advancing the event-driven simulation by one bar."""

    equity_point: EquityPoint
    closed_trades: list[TradeRecord]
    open_position: OpenPositionSummary | None


class EventDrivenSimulationSession:
    """Chronological bar-by-bar simulation state shared by backtesting and live replay."""

    def __init__(
        self,
        config: BacktestConfig,
        benchmark_anchor_price: float,
    ) -> None:
        self.config = config
        self.benchmark_anchor_price = benchmark_anchor_price
        self.cash: float = config.initial_capital
        self.position: _PositionState | None = None
        self.pending_order: _PendingOrder | None = None
        self.peak_equity: float = config.initial_capital
        self.trades: list[TradeRecord] = []
        self.equity_curve: list[EquityPoint] = []
        self._next_trade_id: int = 1
        self._blocked_side: Literal["long", "short"] | None = None
        self._bar_idx: int = 0

    def step(
        self,
        bar: OHLCVBar,
        signal: int | float | None,
        *,
        is_warmup: bool = False,
        atr_value: float | None = None,
    ) -> StepEvent:
        """Advance simulation by one bar with strict causal order of operations."""
        closed_here: list[TradeRecord] = []
        idx = self._bar_idx
        self._bar_idx += 1

        if is_warmup:
            return StepEvent(
                equity_point=EquityPoint(
                    timestamp=bar.timestamp,
                    time=bar.time,
                    equity=self.config.initial_capital,
                    cash=self.config.initial_capital,
                    position_qty=0.0,
                    close=bar.close,
                    benchmark_equity=self.config.initial_capital,
                    drawdown_pct=0.0,
                ),
                closed_trades=[],
                open_position=None,
            )

        # 1. Execute any order queued at the close of bar t-1 using bar t's open.
        if self.pending_order is not None:
            order = self.pending_order
            self.pending_order = None
            trade = self._execute_target_at_price(
                target=order.target_side,
                raw_price=bar.open,
                bar=bar,
                bar_index=idx,
                atr_value=atr_value,
            )
            if trade is not None:
                closed_here.append(trade)

        # 2. Check intra-bar Stop-Loss / Trailing-Stop / Take-Profit.
        if self.position is not None:
            stop_trade = self._check_intraday_risk_exits(bar=bar, bar_index=idx)
            if stop_trade is not None:
                closed_here.append(stop_trade)

        # 3. Same-close execution mode (optional explicit setting).
        desired_side = self._normalize_signal(signal)
        if desired_side is not None and desired_side != self._blocked_side:
            self._blocked_side = None

        if self.config.execution_timing == "same_close" and desired_side is not None:
            if not (desired_side == self._blocked_side):
                trade = self._execute_target_at_price(
                    target=desired_side,
                    raw_price=bar.close,
                    bar=bar,
                    bar_index=idx,
                    atr_value=atr_value,
                )
                if trade is not None:
                    closed_here.append(trade)
        elif self.config.execution_timing == "next_open" and desired_side is not None:
            current_side: Literal["long", "short", "flat"] = (
                self.position.side if self.position is not None else "flat"
            )
            if desired_side != current_side and desired_side != self._blocked_side:
                self.pending_order = _PendingOrder(target_side=desired_side)

        # 4. Update trailing high/low watermarks causally at bar close for bar t+1.
        if self.position is not None:
            self.position.peak_price = max(self.position.peak_price, bar.high)
            self.position.trough_price = min(self.position.trough_price, bar.low)

        # 5. Mark-to-market at bar close.
        signed_qty = self._signed_quantity()
        equity = self.cash + signed_qty * bar.close
        self.peak_equity = max(self.peak_equity, equity)
        dd_pct = (
            ((equity / self.peak_equity) - 1.0) * 100.0
            if self.peak_equity > 0
            else 0.0
        )

        bench_equity = (
            self.config.initial_capital * (bar.close / self.benchmark_anchor_price)
            if self.benchmark_anchor_price > 0
            else self.config.initial_capital
        )

        eq_point = EquityPoint(
            timestamp=bar.timestamp,
            time=bar.time,
            equity=float(equity),
            cash=float(self.cash),
            position_qty=float(signed_qty),
            close=float(bar.close),
            benchmark_equity=float(bench_equity),
            drawdown_pct=float(min(0.0, dd_pct)),
        )
        self.equity_curve.append(eq_point)

        return StepEvent(
            equity_point=eq_point,
            closed_trades=closed_here,
            open_position=self.get_open_position_summary(bar.close),
        )

    def get_open_position_summary(self, mark_price: float) -> OpenPositionSummary | None:
        if self.position is None:
            return None
        pos = self.position
        if pos.side == "long":
            unrealized = (mark_price - pos.entry_price) * pos.quantity - pos.entry_commission
            ret_pct = ((mark_price / pos.entry_price) - 1.0) * 100.0
        else:
            unrealized = (pos.entry_price - mark_price) * pos.quantity - pos.entry_commission
            ret_pct = ((pos.entry_price / mark_price) - 1.0) * 100.0

        return OpenPositionSummary(
            side=pos.side,
            entry_timestamp=pos.entry_timestamp,
            entry_time=pos.entry_time,
            entry_price=float(pos.entry_price),
            mark_price=float(mark_price),
            quantity=float(pos.quantity),
            unrealized_pnl=float(unrealized),
            unrealized_return_pct=float(ret_pct),
        )

    def open_position_costs(self) -> tuple[float, float]:
        if self.position is None:
            return 0.0, 0.0
        return self.position.entry_commission, self.position.entry_slippage

    def _signed_quantity(self) -> float:
        if self.position is None:
            return 0.0
        return (
            self.position.quantity
            if self.position.side == "long"
            else -self.position.quantity
        )

    def _normalize_signal(
        self, signal: int | float | None
    ) -> Literal["long", "short", "flat"] | None:
        if signal is None:
            return None
        try:
            if isinstance(signal, float) and math.isnan(signal):
                return None
            val = int(round(float(signal)))
        except (TypeError, ValueError):
            return None

        if val > 0:
            return "long"
        if val < 0:
            return "short" if self.config.allow_short else "flat"
        return "flat"

    def _execute_target_at_price(
        self,
        *,
        target: Literal["long", "short", "flat"],
        raw_price: float,
        bar: OHLCVBar,
        bar_index: int,
        atr_value: float | None,
    ) -> TradeRecord | None:
        current_side: Literal["long", "short", "flat"] = (
            self.position.side if self.position is not None else "flat"
        )
        if target == current_side:
            return None

        closed_trade: TradeRecord | None = None
        if self.position is not None:
            exit_reason: Literal["signal", "reversal"] = (
                "signal" if target == "flat" else "reversal"
            )
            closed_trade = self._close_position(
                raw_price=raw_price,
                bar=bar,
                bar_index=bar_index,
                exit_reason=exit_reason,
            )

        if target in ("long", "short"):
            self._open_position(
                side=target,
                raw_price=raw_price,
                bar=bar,
                bar_index=bar_index,
                atr_value=atr_value,
            )

        return closed_trade

    def _check_intraday_risk_exits(
        self, *, bar: OHLCVBar, bar_index: int
    ) -> TradeRecord | None:
        pos = self.position
        if pos is None:
            return None

        sl_pct = self.config.stop_loss_pct
        tsl_pct = self.config.trailing_stop_pct
        tp_pct = self.config.take_profit_pct

        if pos.side == "long":
            fixed_stop = pos.entry_price * (1.0 - sl_pct) if sl_pct is not None else None
            trail_stop = pos.peak_price * (1.0 - tsl_pct) if tsl_pct is not None else None

            stop_candidates = [v for v in (fixed_stop, trail_stop) if v is not None]
            eff_stop = max(stop_candidates) if stop_candidates else None

            if eff_stop is not None and bar.low <= eff_stop:
                raw_exit = min(eff_stop, bar.open)
                reason: Literal["stop_loss", "trailing_stop"] = (
                    "trailing_stop"
                    if trail_stop is not None
                    and (fixed_stop is None or trail_stop >= fixed_stop)
                    else "stop_loss"
                )
                self._blocked_side = "long"
                self.pending_order = None
                return self._close_position(
                    raw_price=raw_exit,
                    bar=bar,
                    bar_index=bar_index,
                    exit_reason=reason,
                )

            if tp_pct is not None:
                tp_level = pos.entry_price * (1.0 + tp_pct)
                if bar.high >= tp_level:
                    raw_exit = max(tp_level, bar.open)
                    self._blocked_side = "long"
                    self.pending_order = None
                    return self._close_position(
                        raw_price=raw_exit,
                        bar=bar,
                        bar_index=bar_index,
                        exit_reason="take_profit",
                    )

        else:  # short position
            fixed_stop = pos.entry_price * (1.0 + sl_pct) if sl_pct is not None else None
            trail_stop = pos.trough_price * (1.0 + tsl_pct) if tsl_pct is not None else None

            stop_candidates = [v for v in (fixed_stop, trail_stop) if v is not None]
            eff_stop = min(stop_candidates) if stop_candidates else None

            if eff_stop is not None and bar.high >= eff_stop:
                raw_exit = max(eff_stop, bar.open)
                reason = (
                    "trailing_stop"
                    if trail_stop is not None
                    and (fixed_stop is None or trail_stop <= fixed_stop)
                    else "stop_loss"
                )
                self._blocked_side = "short"
                self.pending_order = None
                return self._close_position(
                    raw_price=raw_exit,
                    bar=bar,
                    bar_index=bar_index,
                    exit_reason=reason,
                )

            if tp_pct is not None:
                tp_level = pos.entry_price * (1.0 - tp_pct)
                if bar.low <= tp_level:
                    raw_exit = min(tp_level, bar.open)
                    self._blocked_side = "short"
                    self.pending_order = None
                    return self._close_position(
                        raw_price=raw_exit,
                        bar=bar,
                        bar_index=bar_index,
                        exit_reason="take_profit",
                    )

        return None

    def _open_position(
        self,
        *,
        side: Literal["long", "short"],
        raw_price: float,
        bar: OHLCVBar,
        bar_index: int,
        atr_value: float | None,
    ) -> None:
        if raw_price <= 0 or self.cash <= 0:
            return

        slip_frac = self.config.slippage_bps / 10_000.0
        comm_rate = self.config.commission_bps / 10_000.0
        fixed_comm = self.config.fixed_commission

        fill_price = (
            raw_price * (1.0 + slip_frac)
            if side == "long"
            else raw_price * (1.0 - slip_frac)
        )
        if fill_price <= 0:
            return

        qty = self._compute_order_quantity(
            available_cash=self.cash,
            fill_price=fill_price,
            comm_rate=comm_rate,
            fixed_comm=fixed_comm,
            atr_value=atr_value,
        )
        if qty <= 0:
            return

        notional = qty * fill_price
        commission = notional * comm_rate + fixed_comm
        slippage_cost = qty * abs(fill_price - raw_price)

        if side == "long":
            self.cash -= notional + commission
        else:
            self.cash += notional - commission

        self.position = _PositionState(
            side=side,
            quantity=float(qty),
            entry_timestamp=bar.timestamp,
            entry_time=bar.time,
            entry_price=float(fill_price),
            entry_bar_index=bar_index,
            entry_commission=float(commission),
            entry_slippage=float(slippage_cost),
            peak_price=float(bar.high),
            trough_price=float(bar.low),
        )

    def _close_position(
        self,
        *,
        raw_price: float,
        bar: OHLCVBar,
        bar_index: int,
        exit_reason: Literal[
            "signal", "stop_loss", "take_profit", "trailing_stop", "reversal"
        ],
    ) -> TradeRecord:
        pos = self.position
        assert pos is not None

        slip_frac = self.config.slippage_bps / 10_000.0
        comm_rate = self.config.commission_bps / 10_000.0
        fixed_comm = self.config.fixed_commission

        # Closing a long sells; closing a short buys back (covers).
        fill_price = (
            raw_price * (1.0 - slip_frac)
            if pos.side == "long"
            else raw_price * (1.0 + slip_frac)
        )
        fill_price = max(0.0, fill_price)

        notional = pos.quantity * fill_price
        exit_commission = notional * comm_rate + fixed_comm
        exit_slippage = pos.quantity * abs(fill_price - raw_price)

        if pos.side == "long":
            self.cash += notional - exit_commission
            gross_pnl = (fill_price - pos.entry_price) * pos.quantity
        else:
            self.cash -= notional + exit_commission
            gross_pnl = (pos.entry_price - fill_price) * pos.quantity

        total_comm = pos.entry_commission + exit_commission
        total_slip = pos.entry_slippage + exit_slippage
        net_pnl = gross_pnl - total_comm
        entry_notional = pos.entry_price * pos.quantity
        return_pct = (net_pnl / entry_notional * 100.0) if entry_notional > 0 else 0.0

        trade = TradeRecord(
            trade_id=self._next_trade_id,
            side=pos.side,
            entry_timestamp=pos.entry_timestamp,
            entry_time=pos.entry_time,
            entry_price=float(pos.entry_price),
            exit_timestamp=bar.timestamp,
            exit_time=bar.time,
            exit_price=float(fill_price),
            quantity=float(pos.quantity),
            gross_pnl=float(gross_pnl),
            commission_paid=float(total_comm),
            slippage_cost=float(total_slip),
            net_pnl=float(net_pnl),
            return_pct=float(return_pct),
            holding_bars=max(0, bar_index - pos.entry_bar_index),
            exit_reason=exit_reason,
        )
        self._next_trade_id += 1
        self.trades.append(trade)
        self.position = None
        return trade

    def _compute_order_quantity(
        self,
        *,
        available_cash: float,
        fill_price: float,
        comm_rate: float,
        fixed_comm: float,
        atr_value: float | None,
    ) -> float:
        max_notional = max(0.0, (available_cash - fixed_comm) / (1.0 + comm_rate))
        max_qty = max_notional / fill_price if fill_price > 0 else 0.0

        mode = self.config.position_sizing
        size_val = self.config.position_size_value

        if mode == "percent_equity":
            target_budget = available_cash * min(size_val, 1.0)
            budget_notional = max(0.0, (target_budget - fixed_comm) / (1.0 + comm_rate))
            qty = min(max_qty, budget_notional / fill_price)
        elif mode == "fixed_cash":
            target_budget = min(size_val, available_cash)
            budget_notional = max(0.0, (target_budget - fixed_comm) / (1.0 + comm_rate))
            qty = min(max_qty, budget_notional / fill_price)
        elif mode == "fixed_shares":
            qty = min(max_qty, size_val)
        elif mode == "atr_risk":
            if atr_value is None or not math.isfinite(atr_value) or atr_value <= 0:
                return 0.0
            risk_dollars = available_cash * size_val
            qty = min(max_qty, risk_dollars / atr_value)
        else:
            raise BacktestValidationError(f"Unsupported position_sizing mode: {mode}")

        if not self.config.allow_fractional_shares:
            qty = float(math.floor(qty))

        return max(0.0, float(qty))


class EventDrivenBacktester:
    """Chronological bar-by-bar backtesting engine with zero look-ahead bias."""

    def run(
        self,
        bars: Sequence[OHLCVBar],
        signals: Sequence[int | float | None],
        config: BacktestConfig | None = None,
    ) -> BacktestResult:
        resolved_cfg = config or BacktestConfig()
        _validate_inputs(bars, signals, resolved_cfg)

        w = resolved_cfg.warmup_bars
        eval_bars = bars[w:]
        anchor_price = (
            eval_bars[0].open
            if resolved_cfg.execution_timing == "next_open" and eval_bars[0].open > 0
            else eval_bars[0].close
        )

        atr_values: np.ndarray | None = None
        if resolved_cfg.position_sizing == "atr_risk":
            df = bars_to_dataframe(bars)
            atr_values = compute_atr(df, resolved_cfg.atr_period).to_numpy(dtype=float)

        session = EventDrivenSimulationSession(
            config=resolved_cfg,
            benchmark_anchor_price=anchor_price,
        )

        for idx, (bar, sig) in enumerate(zip(bars, signals)):
            atr_val: float | None = None
            if atr_values is not None:
                # Causal ATR: use prior bar's ATR for next_open fills, current bar's for same_close.
                atr_idx = (
                    idx - 1
                    if resolved_cfg.execution_timing == "next_open" and idx > 0
                    else idx
                )
                candidate = float(atr_values[atr_idx])
                if math.isfinite(candidate):
                    atr_val = candidate

            session.step(
                bar=bar,
                signal=sig,
                is_warmup=(idx < w),
                atr_value=atr_val,
            )

        extra_comm, extra_slip = session.open_position_costs()
        metrics = compute_performance_metrics(
            initial_capital=resolved_cfg.initial_capital,
            equity_curve=session.equity_curve,
            trades=session.trades,
            interval=resolved_cfg.interval,
            annual_periods=resolved_cfg.annual_periods,
            risk_free_rate=resolved_cfg.risk_free_rate,
            extra_commissions=extra_comm,
            extra_slippage_cost=extra_slip,
        )

        return BacktestResult(
            engine="event_driven",
            config=resolved_cfg,
            evaluation_start=eval_bars[0].time,
            evaluation_end=eval_bars[-1].time,
            evaluation_bars=len(eval_bars),
            warmup_bars=w,
            metrics=metrics,
            equity_curve=session.equity_curve,
            trades=session.trades,
            open_position=session.get_open_position_summary(eval_bars[-1].close),
        )


class VectorizedBacktester:
    """Fast NumPy vectorized backtesting engine for parameter sweeps and screening."""

    def run(
        self,
        bars: Sequence[OHLCVBar],
        signals: Sequence[int | float | None],
        config: BacktestConfig | None = None,
    ) -> BacktestResult:
        resolved_cfg = config or BacktestConfig()
        _validate_inputs(bars, signals, resolved_cfg)
        if any(
            v is not None
            for v in (
                resolved_cfg.stop_loss_pct,
                resolved_cfg.take_profit_pct,
                resolved_cfg.trailing_stop_pct,
            )
        ):
            raise BacktestValidationError(
                "VectorizedBacktester does not support intra-bar stop_loss, take_profit, or trailing_stop; use EventDrivenBacktester."
            )
        if resolved_cfg.position_sizing != "percent_equity":
            raise BacktestValidationError(
                "VectorizedBacktester only supports 'percent_equity' position sizing; use EventDrivenBacktester for other sizing modes."
            )

        w = resolved_cfg.warmup_bars
        eval_bars = bars[w:]
        eval_signals = signals[w:]
        n = len(eval_bars)

        opens = np.array([b.open for b in eval_bars], dtype=float)
        closes = np.array([b.close for b in eval_bars], dtype=float)
        timestamps = [b.timestamp for b in eval_bars]
        times = [b.time for b in eval_bars]

        targets = _forward_fill_targets(eval_signals, allow_short=resolved_cfg.allow_short)
        if resolved_cfg.execution_timing == "next_open":
            positions = np.empty(n, dtype=float)
            positions[0] = 0.0
            if n > 1:
                positions[1:] = targets[:-1]
        else:
            positions = targets.copy()

        comm_rate = resolved_cfg.commission_bps / 10_000.0
        slip_frac = resolved_cfg.slippage_bps / 10_000.0
        fixed_comm = resolved_cfg.fixed_commission

        equities = np.empty(n, dtype=float)
        cashes = np.empty(n, dtype=float)
        qtys = np.empty(n, dtype=float)
        cash = resolved_cfg.initial_capital
        shares = 0.0
        prev_pos = 0.0
        total_commissions = 0.0
        total_slippage = 0.0

        for t in range(n):
            pos = positions[t]
            raw_exec_price = (
                opens[t]
                if resolved_cfg.execution_timing == "next_open"
                else closes[t]
            )

            if pos != prev_pos:
                if prev_pos != 0.0 and raw_exec_price > 0:
                    exit_fill = (
                        raw_exec_price * (1.0 - slip_frac)
                        if prev_pos > 0
                        else raw_exec_price * (1.0 + slip_frac)
                    )
                    notional_exit = shares * exit_fill
                    exit_comm = notional_exit * comm_rate + fixed_comm
                    total_commissions += exit_comm
                    total_slippage += shares * abs(exit_fill - raw_exec_price)
                    if prev_pos > 0:
                        cash += notional_exit - exit_comm
                    else:
                        cash -= notional_exit + exit_comm
                    shares = 0.0

                if pos != 0.0 and raw_exec_price > 0 and cash > 0:
                    entry_fill = (
                        raw_exec_price * (1.0 + slip_frac)
                        if pos > 0
                        else raw_exec_price * (1.0 - slip_frac)
                    )
                    target_budget = cash * min(resolved_cfg.position_size_value, 1.0)
                    max_notional = max(0.0, (target_budget - fixed_comm) / (1.0 + comm_rate))
                    shares = max_notional / entry_fill if entry_fill > 0 else 0.0
                    if not resolved_cfg.allow_fractional_shares:
                        shares = float(math.floor(shares))
                    if shares > 0:
                        notional_entry = shares * entry_fill
                        entry_comm = notional_entry * comm_rate + fixed_comm
                        total_commissions += entry_comm
                        total_slippage += shares * abs(entry_fill - raw_exec_price)
                        if pos > 0:
                            cash -= notional_entry + entry_comm
                        else:
                            cash += notional_entry - entry_comm
                    else:
                        pos = 0.0

            signed_qty = pos * shares if pos != 0.0 else 0.0
            equity = cash + signed_qty * closes[t]
            equities[t] = equity
            cashes[t] = cash
            qtys[t] = signed_qty
            prev_pos = pos if shares > 0 else 0.0

        anchor = (
            opens[0]
            if resolved_cfg.execution_timing == "next_open" and opens[0] > 0
            else closes[0]
        )
        bench_equities = (
            resolved_cfg.initial_capital * (closes / anchor)
            if anchor > 0
            else np.full(n, resolved_cfg.initial_capital)
        )

        peaks = np.maximum.accumulate(np.maximum(equities, resolved_cfg.initial_capital))
        drawdowns = np.where(peaks > 0, ((equities / peaks) - 1.0) * 100.0, 0.0)
        drawdowns = np.minimum(0.0, drawdowns)

        equity_curve = [
            EquityPoint(
                timestamp=timestamps[t],
                time=times[t],
                equity=float(equities[t]),
                cash=float(cashes[t]),
                position_qty=float(qtys[t]),
                close=float(closes[t]),
                benchmark_equity=float(bench_equities[t]),
                drawdown_pct=float(drawdowns[t]),
            )
            for t in range(n)
        ]

        metrics = compute_performance_metrics(
            initial_capital=resolved_cfg.initial_capital,
            equity_curve=equity_curve,
            trades=[],
            interval=resolved_cfg.interval,
            annual_periods=resolved_cfg.annual_periods,
            risk_free_rate=resolved_cfg.risk_free_rate,
            extra_commissions=total_commissions,
            extra_slippage_cost=total_slippage,
        )

        return BacktestResult(
            engine="vectorized",
            config=resolved_cfg,
            evaluation_start=eval_bars[0].time,
            evaluation_end=eval_bars[-1].time,
            evaluation_bars=n,
            warmup_bars=w,
            metrics=metrics,
            equity_curve=equity_curve,
            trades=[],
            open_position=None,
        )


def _validate_inputs(
    bars: Sequence[OHLCVBar],
    signals: Sequence[int | float | None],
    config: BacktestConfig,
) -> None:
    if not bars:
        raise BacktestValidationError("Cannot run backtest on an empty bar list.")
    if len(bars) != len(signals):
        raise BacktestValidationError(
            f"Signal length ({len(signals)}) must match bars length ({len(bars)})."
        )
    if config.warmup_bars >= len(bars):
        raise BacktestValidationError(
            f"warmup_bars ({config.warmup_bars}) must be less than total bars ({len(bars)})."
        )


def _forward_fill_targets(
    signals: Sequence[int | float | None], allow_short: bool
) -> np.ndarray:
    targets = np.empty(len(signals), dtype=float)
    last = 0.0
    for i, sig in enumerate(signals):
        if sig is None or (isinstance(sig, float) and math.isnan(sig)):
            targets[i] = last
        else:
            val = int(round(float(sig)))
            if val > 0:
                last = 1.0
            elif val < 0:
                last = -1.0 if allow_short else 0.0
            else:
                last = 0.0
            targets[i] = last
    return targets
