import type { ManualExecutionRecord } from '../types';

export interface ManualExecutionsTableProps {
  executions: ManualExecutionRecord[];
  onSelectExecution: (exec: ManualExecutionRecord) => void;
}

export function ManualExecutionsTable({
  executions,
  onSelectExecution,
}: ManualExecutionsTableProps) {
  return (
    <div
      tabIndex={0}
      role="region"
      aria-labelledby="manual-exec-caption"
      className="table-wrapper"
    >
      <table className="trade-table">
        <caption id="manual-exec-caption">
          Manual Order Executions ({executions.length}) — click any row to focus candle
        </caption>
        <thead>
          <tr>
            <th>#</th>
            <th>Time</th>
            <th>Side</th>
            <th>Volume</th>
            <th>Market Price</th>
            <th>Fill Price</th>
            <th>Commission</th>
            <th>Realized PnL</th>
            <th>Cash After</th>
            <th>Position After</th>
          </tr>
        </thead>
        <tbody>
          {executions.length === 0 ? (
            <tr>
              <td colSpan={10}>No manual buy or sell orders executed yet.</td>
            </tr>
          ) : (
            executions.map((ex) => {
              const pnlClass =
                ex.realized_pnl > 0
                  ? 'val-positive'
                  : ex.realized_pnl < 0
                    ? 'val-negative'
                    : '';
              const sign = ex.realized_pnl > 0 ? '+' : ex.realized_pnl < 0 ? '-' : '';
              return (
                <tr
                  key={ex.exec_id}
                  tabIndex={0}
                  onClick={() => onSelectExecution(ex)}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter' || e.key === ' ') {
                      e.preventDefault();
                      onSelectExecution(ex);
                    }
                  }}
                >
                  <th>#{ex.exec_id}</th>
                  <td className="mono-stat">{ex.time}</td>
                  <td className={ex.side === 'BUY' ? 'val-positive' : 'val-negative'}>
                    <strong>{ex.side}</strong>
                  </td>
                  <td className="mono-stat">{ex.quantity.toFixed(4)}</td>
                  <td className="mono-stat">${ex.raw_price.toFixed(2)}</td>
                  <td className="mono-stat">${ex.fill_price.toFixed(2)}</td>
                  <td className="mono-stat">${ex.commission.toFixed(2)}</td>
                  <td className={`mono-stat ${pnlClass}`}>
                    {ex.realized_pnl === 0
                      ? '—'
                      : `${sign}$${Math.abs(ex.realized_pnl).toFixed(2)}`}
                  </td>
                  <td className="mono-stat">${ex.cash_after.toFixed(2)}</td>
                  <td className="mono-stat">{ex.position_qty_after.toFixed(4)}</td>
                </tr>
              );
            })
          )}
        </tbody>
      </table>
    </div>
  );
}
