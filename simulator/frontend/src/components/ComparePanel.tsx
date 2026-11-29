import { useEffect, useRef, useState } from 'react';
import {
  ColorType,
  LineSeries,
  LineStyle,
  createChart,
  type IChartApi,
  type LineData,
  type Time,
  type UTCTimestamp,
} from 'lightweight-charts';
import { compareStrategies } from '../api';
import type {
  BacktestCompareResponse,
  BacktestConfig,
  CustomRuleDefinition,
  EquityPoint,
  StrategyRunSpec,
} from '../types';

const COMPARE_COLORS = [
  '#2962FF',
  '#FF6D00',
  '#10B981',
  '#AB47BC',
  '#EC407A',
  '#00ACC1',
];

function toPointTime(pt: EquityPoint): Time {
  return pt.time.includes('T') ? (pt.timestamp as UTCTimestamp) : pt.time;
}

interface ComparePanelProps {
  symbol: string;
  interval: string;
  startDate: string;
  endDate: string;
  config: BacktestConfig;
  currentStrategyId: string;
  currentStrategyName: string;
  currentParams: Record<string, unknown>;
  currentCustomRules: CustomRuleDefinition;
  currentEngine: 'event_driven' | 'vectorized';
  isDark: boolean;
}

export function ComparePanel({
  symbol,
  interval,
  startDate,
  endDate,
  config,
  currentStrategyId,
  currentStrategyName,
  currentParams,
  currentCustomRules,
  currentEngine,
  isDark,
}: ComparePanelProps) {
  const [queue, setQueue] = useState<StrategyRunSpec[]>([
    {
      label: 'EMA 12/26',
      strategy_id: 'ma_crossover',
      params: { ma_type: 'ema', fast_period: 12, slow_period: 26 },
      engine: 'event_driven',
    },
    {
      label: 'RSI 14 (30/70)',
      strategy_id: 'rsi_mean_reversion',
      params: { period: 14, oversold: 30, overbought: 70 },
      engine: 'event_driven',
    },
    {
      label: 'MACD Momentum',
      strategy_id: 'macd_momentum',
      params: { fast: 12, slow: 26, signal: 9 },
      engine: 'event_driven',
    },
  ]);

  const [loading, setLoading] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [comparison, setComparison] = useState<BacktestCompareResponse | null>(null);

  const chartHostRef = useRef<HTMLDivElement | null>(null);
  const chartRef = useRef<IChartApi | null>(null);

  const handleAddCurrent = () => {
    if (queue.length >= 6) return;
    const summary =
      currentStrategyId === 'custom_rules'
        ? 'Custom Rules'
        : Object.entries(currentParams)
            .slice(0, 2)
            .map(([, v]) => String(v))
            .join('/');
    const label = summary
      ? `${currentStrategyName} (${summary})`
      : currentStrategyName;

    setQueue((prev) => [
      ...prev,
      {
        label: `${label} #${prev.length + 1}`,
        strategy_id: currentStrategyId,
        params: currentStrategyId === 'custom_rules' ? {} : { ...currentParams },
        custom_rules:
          currentStrategyId === 'custom_rules' ? currentCustomRules : undefined,
        engine: currentEngine,
      },
    ]);
  };

  const handleRunCompare = async () => {
    if (queue.length === 0) return;
    setLoading(true);
    setErrorMsg(null);
    try {
      const res = await compareStrategies({
        symbol: symbol.trim().toUpperCase(),
        interval,
        start: startDate || null,
        end: endDate || null,
        adjusted: true,
        refresh: false,
        auto_warmup: true,
        config: { ...config, interval },
        runs: queue,
      });
      setComparison(res);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Comparison failed.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    const host = chartHostRef.current;
    if (!host || !comparison || comparison.runs.length === 0) return;

    const firstCurve = comparison.runs[0].result.equity_curve;
    const isIntraday = firstCurve.length > 0 && firstCurve[0].time.includes('T');

    const bgColor = isDark ? '#161b22' : '#ffffff';
    const textColor = isDark ? '#cbd5e1' : '#1f2937';
    const gridColor = isDark ? '#232b36' : '#e5e7eb';
    const borderColor = isDark ? '#303a48' : '#cbd5e1';

    const chart = createChart(host, {
      layout: {
        background: { type: ColorType.Solid, color: bgColor },
        textColor,
      },
      grid: {
        vertLines: { color: gridColor },
        horzLines: { color: gridColor },
      },
      rightPriceScale: { borderColor },
      timeScale: {
        borderColor,
        timeVisible: isIntraday,
        secondsVisible: false,
      },
      width: host.clientWidth || 600,
      height: 300,
    });

    comparison.runs.forEach((run, idx) => {
      const line = chart.addSeries(LineSeries, {
        color: COMPARE_COLORS[idx % COMPARE_COLORS.length],
        lineWidth: 2,
        title: run.label,
      });
      const data: LineData<Time>[] = run.result.equity_curve.map((pt) => ({
        time: toPointTime(pt),
        value: pt.equity,
      }));
      line.setData(data);
    });

    const benchLine = chart.addSeries(LineSeries, {
      color: isDark ? '#9ba6b5' : '#64748b',
      lineWidth: 2,
      lineStyle: LineStyle.Dashed,
      title: 'Buy & Hold',
    });
    benchLine.setData(
      firstCurve.map((pt) => ({
        time: toPointTime(pt),
        value: pt.benchmark_equity,
      })),
    );
    chart.timeScale().fitContent();
    chartRef.current = chart;

    const ro = new ResizeObserver((entries) => {
      for (const entry of entries) {
        if (entry.contentRect.width > 0) {
          chart.applyOptions({ width: Math.floor(entry.contentRect.width) });
          chart.timeScale().fitContent();
        }
      }
    });
    ro.observe(host);

    return () => {
      ro.disconnect();
      chart.remove();
      chartRef.current = null;
    };
  }, [comparison, isDark]);

  return (
    <div className="panel-stack">
      <div className="panel-toolbar">
        <div style={{ display: 'flex', flexDirection: 'column', gap: '0.45rem', flex: '1 1 320px' }}>
          <h3 className="section-heading">Comparison Queue ({queue.length}/6)</h3>
          <div className="compare-queue">
            {queue.map((item, idx) => (
              <span
                key={`${item.label}-${idx}`}
                className="compare-pill"
                style={{
                  borderInlineStart: `4px solid ${COMPARE_COLORS[idx % COMPARE_COLORS.length]}`,
                }}
              >
                <span>{item.label}</span>
                {queue.length > 1 && (
                  <button
                    type="button"
                    aria-label={`Remove ${item.label}`}
                    onClick={() =>
                      setQueue((prev) => prev.filter((_, i) => i !== idx))
                    }
                  >
                    ×
                  </button>
                )}
              </span>
            ))}
          </div>
        </div>

        <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.5rem' }}>
          <button
            type="button"
            className="btn"
            disabled={queue.length >= 6}
            onClick={handleAddCurrent}
          >
            + Add Sidebar Strategy
          </button>
          <button
            type="button"
            className="btn btn-primary"
            disabled={loading || queue.length === 0}
            onClick={handleRunCompare}
          >
            {loading ? 'Comparing…' : 'Run Comparison'}
          </button>
        </div>
      </div>

      {errorMsg && (
        <div className="status-banner error" role="alert">
          <strong>Error:</strong>
          <span>{errorMsg}</span>
        </div>
      )}

      {comparison ? (
        <>
          <div className="chart-card">
            <div className="chart-header">
              <strong>
                Equity Curve Comparison — {comparison.symbol} ({comparison.start} to{' '}
                {comparison.end})
              </strong>
              <div className="chart-legend">
                {comparison.runs.map((r, idx) => (
                  <span
                    key={r.label}
                    style={{ color: COMPARE_COLORS[idx % COMPARE_COLORS.length] }}
                  >
                    ● {r.label}
                  </span>
                ))}
                <span>--- Buy &amp; Hold</span>
              </div>
            </div>
            <div ref={chartHostRef} style={{ inlineSize: '100%', blockSize: '300px' }} />
          </div>

          <div
            tabIndex={0}
            role="region"
            aria-labelledby="compare-table-caption"
            className="table-wrapper"
          >
            <table className="trade-table">
              <caption id="compare-table-caption">
                Side-by-Side Strategy Evaluation Metrics
              </caption>
              <thead>
                <tr>
                  <th scope="col">Strategy</th>
                  <th scope="col">Total Return</th>
                  <th scope="col">vs. Benchmark</th>
                  <th scope="col">CAGR</th>
                  <th scope="col">Sharpe</th>
                  <th scope="col">Sortino</th>
                  <th scope="col">Max DD</th>
                  <th scope="col">Win Rate</th>
                  <th scope="col">Profit Factor</th>
                  <th scope="col">Trades</th>
                </tr>
              </thead>
              <tbody>
                {comparison.runs.map((run) => {
                  const m = run.result.metrics;
                  const retSign = m.total_return_pct > 0 ? '+' : m.total_return_pct < 0 ? '-' : '';
                  const exSign = m.excess_return_pct > 0 ? '+' : m.excess_return_pct < 0 ? '-' : '';
                  return (
                    <tr key={run.label}>
                      <th scope="row">{run.label}</th>
                      <td className={`mono-stat ${m.total_return_pct >= 0 ? 'val-positive' : 'val-negative'}`}>
                        {retSign}
                        {Math.abs(m.total_return_pct).toFixed(2)}%
                      </td>
                      <td className={`mono-stat ${m.excess_return_pct >= 0 ? 'val-positive' : 'val-negative'}`}>
                        {exSign}
                        {Math.abs(m.excess_return_pct).toFixed(2)}%
                      </td>
                      <td className="mono-stat">{m.cagr_pct.toFixed(2)}%</td>
                      <td className="mono-stat">{m.sharpe_ratio.toFixed(2)}</td>
                      <td className="mono-stat">{m.sortino_ratio.toFixed(2)}</td>
                      <td className="mono-stat val-negative">-{m.max_drawdown_pct.toFixed(2)}%</td>
                      <td className="mono-stat">{m.win_rate_pct.toFixed(1)}%</td>
                      <td className="mono-stat">
                        {m.profit_factor !== null ? m.profit_factor.toFixed(2) : '∞'}
                      </td>
                      <td className="mono-stat">{m.total_trades}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </>
      ) : (
        <p style={{ margin: 0, color: 'var(--text-muted)' }}>
          Queue strategies above and click <strong>Run Comparison</strong> to compare equity curves and metrics on identical market bars.
        </p>
      )}
    </div>
  );
}
