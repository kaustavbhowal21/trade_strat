import type { MonthlyReturnEntry } from '../types';

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

interface MonthlyHeatmapProps {
  entries: MonthlyReturnEntry[];
}

function cellBackground(retPct: number | undefined): string {
  if (retPct === undefined) return 'var(--bg-canvas)';
  const intensity = Math.min(48, Math.max(8, Math.round(Math.abs(retPct) * 3.2)));
  if (retPct > 0) {
    return `color-mix(in oklab, var(--positive) ${intensity}%, var(--bg-surface))`;
  }
  if (retPct < 0) {
    return `color-mix(in oklab, var(--negative) ${intensity}%, var(--bg-surface))`;
  }
  return 'var(--bg-elevated)';
}

export function MonthlyHeatmap({ entries }: MonthlyHeatmapProps) {
  if (entries.length === 0) {
    return (
      <p style={{ margin: 0, color: 'var(--text-muted)' }}>
        Monthly breakdown will appear once at least one calendar month has evaluation bars.
      </p>
    );
  }

  const byYear = new Map<number, Map<number, number>>();
  for (const item of entries) {
    if (!byYear.has(item.year)) byYear.set(item.year, new Map());
    byYear.get(item.year)!.set(item.month, item.return_pct);
  }
  const years = Array.from(byYear.keys()).sort((a, b) => a - b);

  return (
    <div
      tabIndex={0}
      role="region"
      aria-labelledby="monthly-heatmap-caption"
      className="table-wrapper"
    >
      <table className="heatmap-table">
        <caption id="monthly-heatmap-caption">
          Monthly Compounded Returns (%) &amp; Annual Compounded Total
        </caption>
        <thead>
          <tr>
            <th scope="col">Year</th>
            {MONTHS.map((m) => (
              <th key={m} scope="col">
                {m}
              </th>
            ))}
            <th scope="col">YTD / Year</th>
          </tr>
        </thead>
        <tbody>
          {years.map((yr) => {
            const monthMap = byYear.get(yr)!;
            let compounded = 1.0;
            for (const val of monthMap.values()) {
              compounded *= 1.0 + val / 100.0;
            }
            const yearTotal = (compounded - 1.0) * 100.0;
            const yearSign = yearTotal > 0 ? '+' : yearTotal < 0 ? '-' : '';

            return (
              <tr key={yr}>
                <th scope="row">{yr}</th>
                {MONTHS.map((_, idx) => {
                  const mNum = idx + 1;
                  const val = monthMap.get(mNum);
                  const sign = val !== undefined ? (val > 0 ? '+' : val < 0 ? '-' : '') : '';
                  const cls =
                    val === undefined
                      ? ''
                      : val > 0
                        ? 'val-positive'
                        : val < 0
                          ? 'val-negative'
                          : '';
                  return (
                    <td
                      key={mNum}
                      className={`heatmap-cell ${cls}`}
                      style={{ backgroundColor: cellBackground(val) }}
                    >
                      {val !== undefined ? `${sign}${Math.abs(val).toFixed(1)}%` : '—'}
                    </td>
                  );
                })}
                <td
                  className={`heatmap-cell ${yearTotal >= 0 ? 'val-positive' : 'val-negative'}`}
                  style={{ backgroundColor: cellBackground(yearTotal) }}
                >
                  {yearSign}
                  {Math.abs(yearTotal).toFixed(1)}%
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
