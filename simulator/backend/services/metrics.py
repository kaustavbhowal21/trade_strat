"""Performance, risk-adjusted ratio, drawdown, and trade statistics calculator."""

from __future__ import annotations

import math
from typing import Sequence

import numpy as np

from backend.models.backtest import (
    EquityPoint,
    MonthlyReturnEntry,
    PerformanceMetrics,
    TradeRecord,
)

DEFAULT_ANNUAL_PERIODS: dict[str, float] = {
    "1m": 252.0 * 390.0,
    "2m": 252.0 * 195.0,
    "5m": 252.0 * 78.0,
    "15m": 252.0 * 26.0,
    "30m": 252.0 * 13.0,
    "90m": 252.0 * (390.0 / 90.0),
    "1h": 252.0 * 6.5,
    "1d": 252.0,
    "5d": 50.4,
    "1wk": 52.0,
    "1mo": 12.0,
    "3mo": 4.0,
}


def resolve_annual_periods(
    interval: str, override: float | None = None
) -> float:
    """Resolve annualization periods per year for Sharpe/Sortino/volatility."""
    if override is not None and override > 0:
        return float(override)
    return DEFAULT_ANNUAL_PERIODS.get(interval, 252.0)


def _safe_float(value: float, default: float = 0.0) -> float:
    return float(value) if math.isfinite(value) else default


def _compute_monthly_returns(
    equity_curve: Sequence[EquityPoint],
    initial_capital: float,
) -> list[MonthlyReturnEntry]:
    if not equity_curve:
        return []

    monthly: list[MonthlyReturnEntry] = []
    prev_month_end_equity = initial_capital
    current_ym: str | None = None
    last_equity_in_month = initial_capital

    for point in equity_curve:
        ym = point.time[:7]
        if current_ym is None:
            current_ym = ym
            last_equity_in_month = point.equity
        elif ym != current_ym:
            ret_pct = (
                ((last_equity_in_month / prev_month_end_equity) - 1.0) * 100.0
                if prev_month_end_equity > 0
                else 0.0
            )
            year_s, month_s = current_ym.split("-")
            monthly.append(
                MonthlyReturnEntry(
                    year=int(year_s),
                    month=int(month_s),
                    return_pct=_safe_float(ret_pct),
                )
            )
            prev_month_end_equity = last_equity_in_month
            current_ym = ym
            last_equity_in_month = point.equity
        else:
            last_equity_in_month = point.equity

    if current_ym is not None:
        ret_pct = (
            ((last_equity_in_month / prev_month_end_equity) - 1.0) * 100.0
            if prev_month_end_equity > 0
            else 0.0
        )
        year_s, month_s = current_ym.split("-")
        monthly.append(
            MonthlyReturnEntry(
                year=int(year_s),
                month=int(month_s),
                return_pct=_safe_float(ret_pct),
            )
        )

    return monthly


def compute_performance_metrics(
    *,
    initial_capital: float,
    equity_curve: Sequence[EquityPoint],
    trades: Sequence[TradeRecord],
    interval: str = "1d",
    annual_periods: float | None = None,
    risk_free_rate: float = 0.0,
    extra_commissions: float = 0.0,
    extra_slippage_cost: float = 0.0,
) -> PerformanceMetrics:
    """Compute portfolio return, risk, drawdown, and trade-level metrics."""
    if not equity_curve:
        return PerformanceMetrics(
            initial_capital=initial_capital,
            final_equity=initial_capital,
            net_profit=0.0,
            total_return_pct=0.0,
            cagr_pct=0.0,
            benchmark_return_pct=0.0,
            excess_return_pct=0.0,
            alpha_pct=0.0,
            beta=0.0,
            annualized_volatility_pct=0.0,
            sharpe_ratio=0.0,
            sortino_ratio=0.0,
            calmar_ratio=None,
            omega_ratio=None,
            var_95_pct=0.0,
            cvar_95_pct=0.0,
            max_drawdown_pct=0.0,
            max_drawdown_duration_bars=0,
            avg_drawdown_pct=0.0,
            total_trades=0,
            winning_trades=0,
            losing_trades=0,
            win_rate_pct=0.0,
            profit_factor=0.0,
            expectancy=0.0,
            expectancy_pct=0.0,
            avg_win=0.0,
            avg_loss=0.0,
            largest_win=0.0,
            largest_loss=0.0,
            avg_trade_duration_bars=0.0,
            max_consecutive_wins=0,
            max_consecutive_losses=0,
            exposure_pct=0.0,
            total_commissions=extra_commissions,
            total_slippage_cost=extra_slippage_cost,
            monthly_returns=[],
        )

    ann_periods = resolve_annual_periods(interval, annual_periods)

    equities = np.array([p.equity for p in equity_curve], dtype=float)
    bench_equities = np.array([p.benchmark_equity for p in equity_curve], dtype=float)
    positions = np.array([p.position_qty for p in equity_curve], dtype=float)

    final_equity = float(equities[-1])
    net_profit = final_equity - initial_capital
    total_return_pct = ((final_equity / initial_capital) - 1.0) * 100.0

    final_bench = float(bench_equities[-1])
    benchmark_return_pct = ((final_bench / initial_capital) - 1.0) * 100.0
    excess_return_pct = total_return_pct - benchmark_return_pct

    # Elapsed calendar years from timestamps (fallback to bar count for very short spans).
    elapsed_seconds = max(0, equity_curve[-1].timestamp - equity_curve[0].timestamp)
    elapsed_years = elapsed_seconds / (365.25 * 86400.0)
    if elapsed_years >= (1.0 / 365.25) and final_equity > 0:
        try:
            cagr_raw = ((final_equity / initial_capital) ** (1.0 / elapsed_years) - 1.0) * 100.0
            cagr_pct = _safe_float(cagr_raw, 0.0)
        except OverflowError:
            cagr_pct = 0.0
    elif final_equity <= 0:
        cagr_pct = -100.0
    else:
        cagr_pct = 0.0

    # Bar-by-bar returns starting from initial_capital so bar 0's fill/move is included.
    prev_equities = np.concatenate(([initial_capital], equities[:-1]))
    strat_returns = np.where(
        prev_equities > 0, (equities - prev_equities) / prev_equities, 0.0
    )

    prev_bench = np.concatenate(([initial_capital], bench_equities[:-1]))
    bench_returns = np.where(
        prev_bench > 0, (bench_equities - prev_bench) / prev_bench, 0.0
    )

    rf_per_bar = ((1.0 + risk_free_rate) ** (1.0 / ann_periods)) - 1.0
    excess_bar_returns = strat_returns - rf_per_bar
    bench_excess_bar = bench_returns - rf_per_bar

    n_bars = len(strat_returns)
    vol_bar = float(np.std(strat_returns, ddof=1)) if n_bars > 1 else 0.0
    ann_vol_pct = vol_bar * math.sqrt(ann_periods) * 100.0
    mean_excess = float(np.mean(excess_bar_returns))

    sharpe = (
        (mean_excess / vol_bar) * math.sqrt(ann_periods)
        if vol_bar > 1e-12
        else 0.0
    )

    downside = np.minimum(excess_bar_returns, 0.0)
    downside_rms = float(math.sqrt(float(np.mean(downside ** 2))))
    sortino = (
        (mean_excess / downside_rms) * math.sqrt(ann_periods)
        if downside_rms > 1e-12
        else 0.0
    )

    pos_excess_sum = float(np.sum(np.maximum(excess_bar_returns, 0.0)))
    neg_excess_sum = float(np.sum(np.maximum(-excess_bar_returns, 0.0)))
    if neg_excess_sum > 1e-12:
        omega: float | None = _safe_float(pos_excess_sum / neg_excess_sum)
    elif pos_excess_sum > 1e-12:
        omega = None
    else:
        omega = 0.0

    # Alpha & Beta against benchmark.
    if n_bars > 1:
        bench_var = float(np.var(bench_excess_bar, ddof=1))
        if bench_var > 1e-12:
            cov = float(np.cov(excess_bar_returns, bench_excess_bar, ddof=1)[0, 1])
            beta = cov / bench_var
        else:
            beta = 0.0
        alpha_per_bar = mean_excess - beta * float(np.mean(bench_excess_bar))
        alpha_pct = alpha_per_bar * ann_periods * 100.0
    else:
        beta = 0.0
        alpha_pct = 0.0

    var_95_pct = float(np.percentile(strat_returns, 5) * 100.0)
    tail_threshold = np.percentile(strat_returns, 5)
    tail = strat_returns[strat_returns <= tail_threshold]
    cvar_95_pct = float(np.mean(tail) * 100.0) if len(tail) > 0 else var_95_pct

    # Drawdown statistics.
    dd_series = np.array([p.drawdown_pct for p in equity_curve], dtype=float)
    max_drawdown_pct = float(abs(np.min(dd_series)))
    avg_drawdown_pct = float(abs(np.mean(dd_series)))

    max_dd_dur = 0
    curr_dd_dur = 0
    for dd in dd_series:
        if dd < -1e-9:
            curr_dd_dur += 1
            if curr_dd_dur > max_dd_dur:
                max_dd_dur = curr_dd_dur
        else:
            curr_dd_dur = 0

    calmar: float | None = (
        _safe_float(cagr_pct / max_drawdown_pct)
        if max_drawdown_pct > 1e-9
        else None
    )

    # Trade statistics.
    total_trades = len(trades)
    wins = [t for t in trades if t.net_pnl > 0]
    losses = [t for t in trades if t.net_pnl < 0]

    winning_trades = len(wins)
    losing_trades = len(losses)
    win_rate_pct = (winning_trades / total_trades * 100.0) if total_trades > 0 else 0.0

    gross_profit = sum(t.net_pnl for t in wins)
    gross_loss = abs(sum(t.net_pnl for t in losses))
    if gross_loss > 1e-12:
        profit_factor: float | None = _safe_float(gross_profit / gross_loss)
    elif gross_profit > 1e-12:
        profit_factor = None
    else:
        profit_factor = 0.0

    expectancy = (
        sum(t.net_pnl for t in trades) / total_trades if total_trades > 0 else 0.0
    )
    expectancy_pct = (
        sum(t.return_pct for t in trades) / total_trades if total_trades > 0 else 0.0
    )
    avg_win = sum(t.net_pnl for t in wins) / len(wins) if wins else 0.0
    avg_loss = sum(t.net_pnl for t in losses) / len(losses) if losses else 0.0
    largest_win = max((t.net_pnl for t in wins), default=0.0)
    largest_loss = min((t.net_pnl for t in losses), default=0.0)
    avg_duration = (
        sum(t.holding_bars for t in trades) / total_trades if total_trades > 0 else 0.0
    )

    max_consec_wins = 0
    max_consec_losses = 0
    cur_wins = 0
    cur_losses = 0
    for t in trades:
        if t.net_pnl > 0:
            cur_wins += 1
            cur_losses = 0
            max_consec_wins = max(max_consec_wins, cur_wins)
        elif t.net_pnl < 0:
            cur_losses += 1
            cur_wins = 0
            max_consec_losses = max(max_consec_losses, cur_losses)
        else:
            cur_wins = 0
            cur_losses = 0

    exposure_pct = float(np.mean(np.abs(positions) > 1e-12) * 100.0)
    total_commissions = sum(t.commission_paid for t in trades) + extra_commissions
    total_slippage = sum(t.slippage_cost for t in trades) + extra_slippage_cost

    monthly_returns = _compute_monthly_returns(equity_curve, initial_capital)

    return PerformanceMetrics(
        initial_capital=_safe_float(initial_capital),
        final_equity=_safe_float(final_equity),
        net_profit=_safe_float(net_profit),
        total_return_pct=_safe_float(total_return_pct),
        cagr_pct=_safe_float(cagr_pct),
        benchmark_return_pct=_safe_float(benchmark_return_pct),
        excess_return_pct=_safe_float(excess_return_pct),
        alpha_pct=_safe_float(alpha_pct),
        beta=_safe_float(beta),
        annualized_volatility_pct=_safe_float(ann_vol_pct),
        sharpe_ratio=_safe_float(sharpe),
        sortino_ratio=_safe_float(sortino),
        calmar_ratio=calmar,
        omega_ratio=omega,
        var_95_pct=_safe_float(var_95_pct),
        cvar_95_pct=_safe_float(cvar_95_pct),
        max_drawdown_pct=_safe_float(max_drawdown_pct),
        max_drawdown_duration_bars=max_dd_dur,
        avg_drawdown_pct=_safe_float(avg_drawdown_pct),
        total_trades=total_trades,
        winning_trades=winning_trades,
        losing_trades=losing_trades,
        win_rate_pct=_safe_float(win_rate_pct),
        profit_factor=profit_factor,
        expectancy=_safe_float(expectancy),
        expectancy_pct=_safe_float(expectancy_pct),
        avg_win=_safe_float(avg_win),
        avg_loss=_safe_float(avg_loss),
        largest_win=_safe_float(largest_win),
        largest_loss=_safe_float(largest_loss),
        avg_trade_duration_bars=_safe_float(avg_duration),
        max_consecutive_wins=max_consec_wins,
        max_consecutive_losses=max_consec_losses,
        exposure_pct=_safe_float(exposure_pct),
        total_commissions=_safe_float(total_commissions),
        total_slippage_cost=_safe_float(total_slippage),
        monthly_returns=monthly_returns,
    )
