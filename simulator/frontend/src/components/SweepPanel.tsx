import { useEffect, useMemo, useRef, useState } from 'react';
import { runParameterSweep } from '../api';
import type {
  BacktestConfig,
  ParameterSweepResponse,
  StrategyParamSpec,
  StrategySpec,
  SweepMetricKey,
  SweepResultEntry,
} from '../types';

type SortColKey =
  | 'rank'
  | 'total_return_pct'
  | 'sharpe_ratio'
  | 'sortino_ratio'
  | 'max_drawdown_pct'
  | 'win_rate_pct'
  | 'total_trades';

interface SweepPanelProps {
  symbol: string;
  interval: string;
  startDate: string;
  endDate: string;
  config: BacktestConfig;
  strategySpec: StrategySpec | null;
  baseParams: Record<string, unknown>;
  onApplyParams: (params: Record<string, unknown>) => void;
}

function defaultValuesForParam(p: StrategyParamSpec): string {
  if (p.options && p.options.length > 0) {
    return p.options.join(', ');
  }
  if (p.param_type === 'bool') {
    return 'false, true';
  }
  const base = Number(p.default);
  if (p.param_type === 'int') {
    const candidates = [
      Math.max(Number(p.min_value ?? 1), Math.round(base * 0.5)),
      Math.max(Number(p.min_value ?? 1), Math.round(base * 0.75)),
      base,
      Math.min(Number(p.max_value ?? 500), Math.round(base * 1.35)),
      Math.min(Number(p.max_value ?? 500), Math.round(base * 1.75)),
    ];
    return Array.from(new Set(candidates)).join(', ');
  }
  const fCandidates = [
    Number((base * 0.75).toFixed(2)),
    base,
    Number((base * 1.25).toFixed(2)),
    Number((base * 1.5).toFixed(2)),
  ];
  return Array.from(new Set(fCandidates)).join(', ');
}

function parseParamList(raw: string, spec: StrategyParamSpec): unknown[] {
  const parts = raw
    .split(',')
    .map((s) => s.trim())
    .filter(Boolean);
  return parts.map((tok) => {
    if (spec.param_type === 'int') return parseInt(tok, 10);
    if (spec.param_type === 'float') return parseFloat(tok);
    if (spec.param_type === 'bool') return tok.toLowerCase() === 'true';
    return tok;
  });
}

function heatmapCellColor(val: number, minVal: number, maxVal: number): string {
  if (maxVal <= minVal) return 'var(--bg-elevated)';
  const ratio = (val - minVal) / (maxVal - minVal);
  if (val >= 0) {
    const pct = Math.round(10 + ratio * 38);
    return `color-mix(in oklab, var(--positive) ${pct}%, var(--bg-surface))`;
  }
  const negRatio = 1 - ratio;
  const pct = Math.round(10 + negRatio * 34);
  return `color-mix(in oklab, var(--negative) ${pct}%, var(--bg-surface))`;
}

const collator = new Intl.Collator(undefined, { numeric: true, sensitivity: 'base' });

export function SweepPanel({
  symbol,
  interval,
  startDate,
  endDate,
  config,
  strategySpec,
  baseParams,
  onApplyParams,
}: SweepPanelProps) {
  const sweepableParams = useMemo(
    () => (strategySpec?.params ?? []).filter((p) => p.param_type !== 'bool'),
    [strategySpec],
  );

  const [axis1, setAxis1] = useState<string>('');
  const [axis1Values, setAxis1Values] = useState<string>('');
  const [axis2, setAxis2] = useState<string>('');
  const [axis2Values, setAxis2Values] = useState<string>('');
  const [sortBy, setSortBy] = useState<SweepMetricKey>('sharpe_ratio');
  const [engine, setEngine] = useState<'vectorized' | 'event_driven'>('vectorized');

  const [loading, setLoading] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [sweepResult, setSweepResult] = useState<ParameterSweepResponse | null>(null);

  // Sortable table state (compliant with sortable-table guidance).
  const [tableSortKey, setTableSortKey] = useState<SortColKey>('rank');
  const [tableSortDir, setTableSortDir] = useState<'ascending' | 'descending'>('ascending');
  const statusRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (sweepableParams.length === 0) {
      setAxis1('');
      setAxis2('');
      setAxis1Values('');
      setAxis2Values('');
      return;
    }
    const p1 = sweepableParams[0];
    setAxis1(p1.name);
    setAxis1Values(defaultValuesForParam(p1));
    if (sweepableParams.length > 1) {
      const p2 = sweepableParams[1];
      setAxis2(p2.name);
      setAxis2Values(defaultValuesForParam(p2));
    } else {
      setAxis2('');
      setAxis2Values('');
    }
    setSweepResult(null);
  }, [strategySpec?.id, sweepableParams]);

  const sortedRows = useMemo(() => {
    if (!sweepResult) return [];
    const factor = tableSortDir === 'ascending' ? 1 : -1;
    return [...sweepResult.results].sort((a, b) => {
      if (tableSortKey === 'rank') return factor * (a.rank - b.rank);
      const va = a.metrics[tableSortKey];
      const vb = b.metrics[tableSortKey];
      if (typeof va === 'number' && typeof vb === 'number') {
        return factor * (va - vb);
      }
      return factor * collator.compare(String(va ?? ''), String(vb ?? ''));
    });
  }, [sweepResult, tableSortKey, tableSortDir]);

  // Build 2D heatmap grid if two axes are present in sweepResult.
  const heatmapData = useMemo(() => {
    if (!sweepResult || !axis1 || !axis2 || axis1 === axis2) return null;
    const xVals = Array.from(
      new Set(sweepResult.results.map((r) => String(r.params[axis2]))),
    ).sort((a, b) => collator.compare(a, b));
    const yVals = Array.from(
      new Set(sweepResult.results.map((r) => String(r.params[axis1]))),
    ).sort((a, b) => collator.compare(a, b));

    if (xVals.length < 2 || yVals.length < 2) return null;

    const lookup = new Map<string, SweepResultEntry>();
    const metricVals: number[] = [];
    for (const entry of sweepResult.results) {
      const key = `${entry.params[axis1]}::${entry.params[axis2]}`;
      lookup.set(key, entry);
      const mVal = entry.metrics[sweepResult.sort_by];
      if (typeof mVal === 'number' && Number.isFinite(mVal)) {
        metricVals.push(mVal);
      }
    }
    const minVal = metricVals.length > 0 ? Math.min(...metricVals) : 0;
    const maxVal = metricVals.length > 0 ? Math.max(...metricVals) : 0;
    return { xVals, yVals, lookup, minVal, maxVal };
  }, [sweepResult, axis1, axis2]);

  if (!strategySpec || strategySpec.id === 'custom_rules' || sweepableParams.length === 0) {
    return (
      <p style={{ margin: 0, color: 'var(--text-muted)' }}>
        Select a parameterized preset strategy (such as Moving Average Crossover, RSI Mean Reversion, Bollinger Bands, MACD, or Supertrend) in the sidebar to run a parameter grid sweep.
      </p>
    );
  }

  const handleRunSweep = async () => {
    const spec1 = sweepableParams.find((p) => p.name === axis1);
    if (!spec1) return;
    const paramGrid: Record<string, unknown[]> = {
      [spec1.name]: parseParamList(axis1Values, spec1),
    };
    const spec2 = axis2 && axis2 !== axis1 ? sweepableParams.find((p) => p.name === axis2) : null;
    if (spec2) {
      paramGrid[spec2.name] = parseParamList(axis2Values, spec2);
    }

    setLoading(true);
    setErrorMsg(null);
    try {
      const res = await runParameterSweep({
        symbol: symbol.trim().toUpperCase(),
        interval,
        start: startDate || null,
        end: endDate || null,
        adjusted: true,
        refresh: false,
        strategy_id: strategySpec.id,
        base_params: baseParams,
        param_grid: paramGrid,
        engine,
        sort_by: sortBy,
        max_combinations: 100,
        auto_warmup: true,
        config: { ...config, interval },
      });
      setSweepResult(res);
      setTableSortKey('rank');
      setTableSortDir('ascending');
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Parameter sweep failed.');
    } finally {
      setLoading(false);
    }
  };

  const handleColumnSort = (key: SortColKey, label: string) => {
    const nextDir =
      tableSortKey === key
        ? tableSortDir === 'ascending'
          ? 'descending'
          : 'ascending'
        : key === 'rank'
          ? 'ascending'
          : 'descending';
    setTableSortKey(key);
    setTableSortDir(nextDir);
    if (statusRef.current && sweepResult) {
      statusRef.current.textContent = `Sorted by ${label}, ${nextDir}, ${sweepResult.results.length} rows`;
    }
  };

  return (
    <div className="panel-stack">
      <div role="status" ref={statusRef} className="visually-hidden" />

      <div className="panel-toolbar">
        <div className="field">
          <label htmlFor="sweep-axis1">Axis 1 Parameter</label>
          <select
            id="sweep-axis1"
            value={axis1}
            onChange={(e) => {
              const name = e.target.value;
              setAxis1(name);
              const spec = sweepableParams.find((p) => p.name === name);
              if (spec) setAxis1Values(defaultValuesForParam(spec));
            }}
          >
            {sweepableParams.map((p) => (
              <option key={p.name} value={p.name}>
                {p.label} ({p.name})
              </option>
            ))}
          </select>
        </div>

        <div className="field" style={{ flex: '1 1 180px' }}>
          <label htmlFor="sweep-axis1-vals">Axis 1 Values (comma-separated)</label>
          <input
            id="sweep-axis1-vals"
            type="text"
            value={axis1Values}
            onChange={(e) => setAxis1Values(e.target.value)}
          />
        </div>

        <div className="field">
          <label htmlFor="sweep-axis2">Axis 2 Parameter</label>
          <select
            id="sweep-axis2"
            value={axis2}
            onChange={(e) => {
              const name = e.target.value;
              setAxis2(name);
              const spec = sweepableParams.find((p) => p.name === name);
              setAxis2Values(spec ? defaultValuesForParam(spec) : '');
            }}
          >
            <option value="">None (1D Sweep)</option>
            {sweepableParams
              .filter((p) => p.name !== axis1)
              .map((p) => (
                <option key={p.name} value={p.name}>
                  {p.label} ({p.name})
                </option>
              ))}
          </select>
        </div>

        {axis2 && (
          <div className="field" style={{ flex: '1 1 180px' }}>
            <label htmlFor="sweep-axis2-vals">Axis 2 Values (comma-separated)</label>
            <input
              id="sweep-axis2-vals"
              type="text"
              value={axis2Values}
              onChange={(e) => setAxis2Values(e.target.value)}
            />
          </div>
        )}

        <div className="field">
          <label htmlFor="sweep-metric">Rank Metric</label>
          <select
            id="sweep-metric"
            value={sortBy}
            onChange={(e) => setSortBy(e.target.value as SweepMetricKey)}
          >
            <option value="sharpe_ratio">Sharpe Ratio</option>
            <option value="total_return_pct">Total Return %</option>
            <option value="sortino_ratio">Sortino Ratio</option>
            <option value="calmar_ratio">Calmar Ratio</option>
            <option value="net_profit">Net Profit ($)</option>
            <option value="win_rate_pct">Win Rate %</option>
          </select>
        </div>

        <div className="field">
          <label htmlFor="sweep-engine">Engine</label>
          <select
            id="sweep-engine"
            value={engine}
            onChange={(e) => setEngine(e.target.value as 'vectorized' | 'event_driven')}
          >
            <option value="vectorized">Vectorized (Fast)</option>
            <option value="event_driven">Event-Driven</option>
          </select>
        </div>

        <button
          type="button"
          className="btn btn-primary"
          disabled={loading}
          onClick={handleRunSweep}
        >
          {loading ? 'Sweeping…' : 'Run Sweep'}
        </button>
      </div>

      {errorMsg && (
        <div className="status-banner error" role="alert">
          <strong>Error:</strong>
          <span>{errorMsg}</span>
        </div>
      )}

      {sweepResult && (
        <>
          {heatmapData && (
            <div
              tabIndex={0}
              role="region"
              aria-labelledby="sweep-heatmap-caption"
              className="table-wrapper"
            >
              <table className="heatmap-table">
                <caption id="sweep-heatmap-caption">
                  Parameter Stability Heatmap ({axis1} × {axis2}) — {sweepResult.sort_by} (click any cell to apply)
                </caption>
                <thead>
                  <tr>
                    <th scope="col">
                      {axis1} \ {axis2}
                    </th>
                    {heatmapData.xVals.map((x) => (
                      <th key={x} scope="col">
                        {x}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {heatmapData.yVals.map((y) => (
                    <tr key={y}>
                      <th scope="row">{y}</th>
                      {heatmapData.xVals.map((x) => {
                        const entry = heatmapData.lookup.get(`${y}::${x}`);
                        const rawMetric = entry?.metrics[sweepResult.sort_by];
                        if (!entry || typeof rawMetric !== 'number') {
                          return (
                            <td key={x} className="heatmap-cell">
                              —
                            </td>
                          );
                        }
                        const bg = heatmapCellColor(
                          rawMetric,
                          heatmapData.minVal,
                          heatmapData.maxVal,
                        );
                        return (
                          <td
                            key={x}
                            className="heatmap-cell"
                            style={{ backgroundColor: bg, padding: '2px' }}
                          >
                            <button
                              type="button"
                              className="heatmap-cell-btn"
                              title={`Apply ${axis1}=${y}, ${axis2}=${x}`}
                              onClick={() => onApplyParams(entry.params)}
                            >
                              {rawMetric.toFixed(2)}
                            </button>
                          </td>
                        );
                      })}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          <div
            tabIndex={0}
            role="region"
            aria-labelledby="sweep-leaderboard-caption"
            className="table-wrapper"
          >
            <table className="trade-table">
              <caption id="sweep-leaderboard-caption">
                Parameter Sweep Leaderboard ({sweepResult.total_combinations} valid combinations)
              </caption>
              <thead>
                <tr>
                  {(
                    [
                      { key: 'rank', label: 'Rank' },
                      { key: null, label: 'Parameters' },
                      { key: 'total_return_pct', label: 'Return %' },
                      { key: 'sharpe_ratio', label: 'Sharpe' },
                      { key: 'sortino_ratio', label: 'Sortino' },
                      { key: 'max_drawdown_pct', label: 'Max DD %' },
                      { key: 'win_rate_pct', label: 'Win Rate %' },
                      { key: 'total_trades', label: 'Trades' },
                      { key: null, label: 'Action' },
                    ] as Array<{ key: SortColKey | null; label: string }>
                  ).map((col) =>
                    col.key ? (
                      <th
                        key={col.label}
                        scope="col"
                        aria-sort={
                          tableSortKey === col.key ? tableSortDir : undefined
                        }
                      >
                        <button
                          type="button"
                          className="sort-btn"
                          onClick={() => handleColumnSort(col.key!, col.label)}
                        >
                          <span>{col.label}</span>
                          <span className="sort-icon" aria-hidden="true" />
                        </button>
                      </th>
                    ) : (
                      <th key={col.label} scope="col">
                        {col.label}
                      </th>
                    ),
                  )}
                </tr>
              </thead>
              <tbody>
                {sortedRows.map((entry) => {
                  const m = entry.metrics;
                  const paramText = Object.entries(entry.params)
                    .map(([k, v]) => `${k}=${v}`)
                    .join(', ');
                  const sign = m.total_return_pct > 0 ? '+' : m.total_return_pct < 0 ? '-' : '';
                  return (
                    <tr key={entry.rank}>
                      <th scope="row">#{entry.rank}</th>
                      <td className="mono-stat">{paramText}</td>
                      <td className={`mono-stat ${m.total_return_pct >= 0 ? 'val-positive' : 'val-negative'}`}>
                        {sign}
                        {Math.abs(m.total_return_pct).toFixed(2)}%
                      </td>
                      <td className="mono-stat">{m.sharpe_ratio.toFixed(2)}</td>
                      <td className="mono-stat">{m.sortino_ratio.toFixed(2)}</td>
                      <td className="mono-stat val-negative">-{m.max_drawdown_pct.toFixed(2)}%</td>
                      <td className="mono-stat">
                        {sweepResult.engine === 'vectorized' ? '—' : `${m.win_rate_pct.toFixed(1)}%`}
                      </td>
                      <td className="mono-stat">
                        {sweepResult.engine === 'vectorized' ? '—' : m.total_trades}
                      </td>
                      <td>
                        <button
                          type="button"
                          className="btn"
                          onClick={() => onApplyParams(entry.params)}
                        >
                          Apply
                        </button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </>
      )}
    </div>
  );
}
