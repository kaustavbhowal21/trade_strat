import type {
  ManualPortfolioState,
  OpenPositionSummary,
  PerformanceMetrics,
} from '../types';

export interface ManualLiveSidebarPanelProps {
  symbol: string;
  portfolio: ManualPortfolioState | null;
  metrics: PerformanceMetrics | null;
  openPosition: OpenPositionSummary | null;
  initialCapital: number;
}

function fmtMoney(val: number): string {
  return `$${val.toLocaleString(undefined, {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })}`;
}

function fmtSignedMoney(val: number): string {
  const sign = val > 0 ? '+' : val < 0 ? '-' : '';
  return `${sign}$${Math.abs(val).toLocaleString(undefined, {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })}`;
}

function fmtSignedPct(val: number): string {
  const sign = val > 0 ? '+' : val < 0 ? '-' : '';
  return `${sign}${Math.abs(val).toFixed(2)}%`;
}

export function ManualLiveSidebarPanel({
  symbol,
  portfolio,
  metrics,
  openPosition,
  initialCapital,
}: ManualLiveSidebarPanelProps) {
  const equity = portfolio?.equity ?? initialCapital;
  const netProfit = equity - (portfolio?.initial_capital ?? initialCapital);
  const netReturnPct = portfolio?.total_return_pct ?? 0;

  return (
    <section className="studio-card" aria-label="Live Portfolio and Performance Metrics">
      <div className="studio-card-head">
        <h2>Live Portfolio &amp; Metrics</h2>
        <span className={`mono-stat ${netProfit >= 0 ? 'val-positive' : 'val-negative'}`}>
          {fmtSignedPct(netReturnPct)}
        </span>
      </div>

      <div className="sidebar-kpi-grid">
        <div className="sidebar-kpi">
          <span className="kpi-label">Portfolio Value</span>
          <strong className="mono-stat">{fmtMoney(equity)}</strong>
          <span className={`kpi-sub ${netProfit >= 0 ? 'val-positive' : 'val-negative'}`}>
            {fmtSignedMoney(netProfit)}
          </span>
        </div>

        <div className="sidebar-kpi">
          <span className="kpi-label">Cash Balance</span>
          <strong className="mono-stat">
            {fmtMoney(portfolio?.cash ?? initialCapital)}
          </strong>
          <span className="kpi-sub">
            Init: {fmtMoney(portfolio?.initial_capital ?? initialCapital)}
          </span>
        </div>

        <div className="sidebar-kpi">
          <span className="kpi-label">{symbol || 'Stock'} Value</span>
          <strong className="mono-stat">
            {fmtMoney(portfolio?.stock_value ?? 0)}
          </strong>
          <span className="kpi-sub">
            Qty: {(portfolio?.position_qty ?? 0).toFixed(4)}
            {portfolio?.avg_entry_price ? ` @ $${portfolio.avg_entry_price.toFixed(2)}` : ''}
          </span>
        </div>

        <div className="sidebar-kpi">
          <span className="kpi-label">Unrealized / Realized</span>
          <strong
            className={`mono-stat ${
              (portfolio?.unrealized_pnl ?? 0) >= 0 ? 'val-positive' : 'val-negative'
            }`}
          >
            {fmtSignedMoney(portfolio?.unrealized_pnl ?? 0)}
          </strong>
          <span
            className={`kpi-sub ${
              (portfolio?.realized_pnl ?? 0) >= 0 ? 'val-positive' : 'val-negative'
            }`}
          >
            Realized: {fmtSignedMoney(portfolio?.realized_pnl ?? 0)}
          </span>
        </div>
      </div>

      {openPosition && (
        <div className="muted-caption mono-stat">
          Open {openPosition.side.toUpperCase()}: {openPosition.quantity.toFixed(4)} @ $
          {openPosition.entry_price.toFixed(2)} → ${openPosition.mark_price.toFixed(2)} (
          {fmtSignedPct(openPosition.unrealized_return_pct)})
        </div>
      )}

      {metrics ? (
        <div className="sidebar-metrics-list" aria-label="Live Performance Metrics">
          <div className="sidebar-metric-row">
            <span>Buy &amp; Hold Benchmark</span>
            <strong className="mono-stat">{fmtSignedPct(metrics.benchmark_return_pct)}</strong>
          </div>
          <div className="sidebar-metric-row">
            <span>Excess Return (vs B&amp;H)</span>
            <strong
              className={`mono-stat ${
                metrics.excess_return_pct >= 0 ? 'val-positive' : 'val-negative'
              }`}
            >
              {fmtSignedPct(metrics.excess_return_pct)}
            </strong>
          </div>
          <div className="sidebar-metric-row">
            <span>CAGR / Ann. Vol</span>
            <strong className="mono-stat">
              {fmtSignedPct(metrics.cagr_pct)} / {metrics.annualized_volatility_pct.toFixed(1)}%
            </strong>
          </div>
          <div className="sidebar-metric-row">
            <span>Sharpe / Sortino</span>
            <strong className="mono-stat">
              {metrics.sharpe_ratio.toFixed(2)} / {metrics.sortino_ratio.toFixed(2)}
            </strong>
          </div>
          <div className="sidebar-metric-row">
            <span>Calmar / Omega</span>
            <strong className="mono-stat">
              {metrics.calmar_ratio !== null ? metrics.calmar_ratio.toFixed(2) : 'N/A'} /{' '}
              {metrics.omega_ratio !== null ? metrics.omega_ratio.toFixed(2) : '∞'}
            </strong>
          </div>
          <div className="sidebar-metric-row">
            <span>Alpha / Beta</span>
            <strong className="mono-stat">
              {fmtSignedPct(metrics.alpha_pct)} / {metrics.beta.toFixed(2)}
            </strong>
          </div>
          <div className="sidebar-metric-row">
            <span>Max Drawdown (Avg)</span>
            <strong className="mono-stat val-negative">
              -{metrics.max_drawdown_pct.toFixed(2)}% (-{metrics.avg_drawdown_pct.toFixed(2)}%)
            </strong>
          </div>
          <div className="sidebar-metric-row">
            <span>Max DD Duration</span>
            <strong className="mono-stat">{metrics.max_drawdown_duration_bars} bars</strong>
          </div>
          <div className="sidebar-metric-row">
            <span>Trades (W / L)</span>
            <strong className="mono-stat">
              {metrics.total_trades} ({metrics.winning_trades}W / {metrics.losing_trades}L)
            </strong>
          </div>
          <div className="sidebar-metric-row">
            <span>Win Rate / Profit Factor</span>
            <strong className="mono-stat">
              {metrics.win_rate_pct.toFixed(1)}% /{' '}
              {metrics.profit_factor !== null ? metrics.profit_factor.toFixed(2) : '∞'}
            </strong>
          </div>
          <div className="sidebar-metric-row">
            <span>Expectancy</span>
            <strong className="mono-stat">
              {fmtSignedMoney(metrics.expectancy)} ({fmtSignedPct(metrics.expectancy_pct)})
            </strong>
          </div>
          <div className="sidebar-metric-row">
            <span>Best / Worst Trade</span>
            <strong className="mono-stat">
              {fmtSignedMoney(metrics.largest_win)} / {fmtSignedMoney(metrics.largest_loss)}
            </strong>
          </div>
          <div className="sidebar-metric-row">
            <span>95% VaR / CVaR</span>
            <strong className="mono-stat val-negative">
              {metrics.var_95_pct.toFixed(2)}% / {metrics.cvar_95_pct.toFixed(2)}%
            </strong>
          </div>
          <div className="sidebar-metric-row">
            <span>Exposure / Streaks</span>
            <strong className="mono-stat">
              {metrics.exposure_pct.toFixed(1)}% ({metrics.max_consecutive_wins}W/
              {metrics.max_consecutive_losses}L)
            </strong>
          </div>
          <div className="sidebar-metric-row">
            <span>Fees / Slippage</span>
            <strong className="mono-stat">
              ${metrics.total_commissions.toFixed(2)} / ${metrics.total_slippage_cost.toFixed(2)}
            </strong>
          </div>
        </div>
      ) : (
        <div className="muted-caption">
          Start a session to track live risk, return, drawdown, and trade statistics here.
        </div>
      )}
    </section>
  );
}
