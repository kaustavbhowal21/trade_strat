import type { OpenPositionSummary, PerformanceMetrics } from '../types';
import { MonthlyHeatmap } from './MonthlyHeatmap';

interface MetricsPanelProps {
  metrics: PerformanceMetrics | null;
  openPosition: OpenPositionSummary | null;
}

function fmtSignedPct(val: number): string {
  const sign = val > 0 ? '+' : val < 0 ? '-' : '';
  return `${sign}${Math.abs(val).toFixed(2)}%`;
}

function fmtSignedMoney(val: number): string {
  const sign = val > 0 ? '+' : val < 0 ? '-' : '';
  return `${sign}$${Math.abs(val).toLocaleString(undefined, {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })}`;
}

export function MetricsPanel({ metrics, openPosition }: MetricsPanelProps) {
  if (!metrics) {
    return (
      <p style={{ margin: 0, color: 'var(--text-muted)' }}>
        Run an Instant Backtest or start Live Replay to inspect return, risk, and trade metrics.
      </p>
    );
  }

  const returnClass = metrics.total_return_pct >= 0 ? 'val-positive' : 'val-negative';
  const excessClass = metrics.excess_return_pct >= 0 ? 'val-positive' : 'val-negative';

  return (
    <div className="panel-stack">
      {openPosition && (
        <div className="status-banner">
          <strong>Open {openPosition.side.toUpperCase()} Position:</strong>
          <span className="mono-stat">
            {openPosition.quantity.toFixed(4)} @ ${openPosition.entry_price.toFixed(2)} → Mark $
            {openPosition.mark_price.toFixed(2)} ({fmtSignedMoney(openPosition.unrealized_pnl)} /{' '}
            {fmtSignedPct(openPosition.unrealized_return_pct)})
          </span>
        </div>
      )}

      <div className="kpi-grid">
        <div className="kpi-card">
          <span className="kpi-label">Final Equity</span>
          <span className="kpi-value">
            ${metrics.final_equity.toLocaleString(undefined, { maximumFractionDigits: 2 })}
          </span>
          <span className={`kpi-sub ${returnClass}`}>
            {fmtSignedPct(metrics.total_return_pct)} ({fmtSignedMoney(metrics.net_profit)})
          </span>
        </div>

        <div className="kpi-card">
          <span className="kpi-label">Buy &amp; Hold Benchmark</span>
          <span className="kpi-value">{fmtSignedPct(metrics.benchmark_return_pct)}</span>
          <span className={`kpi-sub ${excessClass}`}>
            Excess: {fmtSignedPct(metrics.excess_return_pct)}
          </span>
        </div>

        <div className="kpi-card">
          <span className="kpi-label">CAGR / Volatility</span>
          <span className="kpi-value">{fmtSignedPct(metrics.cagr_pct)}</span>
          <span className="kpi-sub">
            Ann. Vol: {metrics.annualized_volatility_pct.toFixed(2)}%
          </span>
        </div>

        <div className="kpi-card">
          <span className="kpi-label">Sharpe / Sortino</span>
          <span className="kpi-value">{metrics.sharpe_ratio.toFixed(2)}</span>
          <span className="kpi-sub">
            Sortino: {metrics.sortino_ratio.toFixed(2)} | Calmar:{' '}
            {metrics.calmar_ratio !== null ? metrics.calmar_ratio.toFixed(2) : 'N/A'}
          </span>
        </div>

        <div className="kpi-card">
          <span className="kpi-label">Max Drawdown</span>
          <span className="kpi-value val-negative">-{metrics.max_drawdown_pct.toFixed(2)}%</span>
          <span className="kpi-sub">
            Duration: {metrics.max_drawdown_duration_bars} bars | Avg: -
            {metrics.avg_drawdown_pct.toFixed(2)}%
          </span>
        </div>

        <div className="kpi-card">
          <span className="kpi-label">Win Rate / Profit Factor</span>
          <span className="kpi-value">{metrics.win_rate_pct.toFixed(1)}%</span>
          <span className="kpi-sub">
            {metrics.winning_trades}W / {metrics.losing_trades}L | PF:{' '}
            {metrics.profit_factor !== null ? metrics.profit_factor.toFixed(2) : '∞'}
          </span>
        </div>

        <div className="kpi-card">
          <span className="kpi-label">Trade Expectancy</span>
          <span className="kpi-value">{fmtSignedMoney(metrics.expectancy)}</span>
          <span className={`kpi-sub ${metrics.expectancy >= 0 ? 'val-positive' : 'val-negative'}`}>
            {fmtSignedPct(metrics.expectancy_pct)} per trade | Avg Hold:{' '}
            {metrics.avg_trade_duration_bars.toFixed(1)} bars
          </span>
        </div>

        <div className="kpi-card">
          <span className="kpi-label">Exposure &amp; Friction</span>
          <span className="kpi-value">{metrics.exposure_pct.toFixed(1)}%</span>
          <span className="kpi-sub">
            Fees: ${metrics.total_commissions.toFixed(2)} | Slip: $
            {metrics.total_slippage_cost.toFixed(2)}
          </span>
        </div>

        <div className="kpi-card">
          <span className="kpi-label">Alpha / Beta vs. Benchmark</span>
          <span className="kpi-value">{fmtSignedPct(metrics.alpha_pct)}</span>
          <span className="kpi-sub">
            Beta: {metrics.beta.toFixed(2)} | Omega:{' '}
            {metrics.omega_ratio !== null ? metrics.omega_ratio.toFixed(2) : '∞'}
          </span>
        </div>

        <div className="kpi-card">
          <span className="kpi-label">95% VaR / CVaR (Bar)</span>
          <span className="kpi-value val-negative">{metrics.var_95_pct.toFixed(2)}%</span>
          <span className="kpi-sub">CVaR (ES): {metrics.cvar_95_pct.toFixed(2)}%</span>
        </div>

        <div className="kpi-card">
          <span className="kpi-label">Best / Worst Trade</span>
          <span className="kpi-value val-positive">{fmtSignedMoney(metrics.largest_win)}</span>
          <span className="kpi-sub val-negative">
            Worst: {fmtSignedMoney(metrics.largest_loss)}
          </span>
        </div>

        <div className="kpi-card">
          <span className="kpi-label">Win / Loss Streaks</span>
          <span className="kpi-value">
            {metrics.max_consecutive_wins}W / {metrics.max_consecutive_losses}L
          </span>
          <span className="kpi-sub">
            Avg Win: {fmtSignedMoney(metrics.avg_win)} | Avg Loss:{' '}
            {fmtSignedMoney(metrics.avg_loss)}
          </span>
        </div>
      </div>

      <MonthlyHeatmap entries={metrics.monthly_returns} />
    </div>
  );
}
