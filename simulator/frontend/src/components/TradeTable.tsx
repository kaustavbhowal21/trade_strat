import type { TradeRecord } from '../types';

interface TradeTableProps {
  trades: TradeRecord[];
  onSelectTrade: (trade: TradeRecord) => void;
}

export function TradeTable({ trades, onSelectTrade }: TradeTableProps) {
  return (
    <div
      tabIndex={0}
      role="region"
      aria-labelledby="trade-table-caption"
      className="table-wrapper"
    >
      <table className="trade-table">
        <caption id="trade-table-caption">
          Executed Trades ({trades.length}) — click any row to focus chart
        </caption>
        <thead>
          <tr>
            <th>#</th>
            <th>Side</th>
            <th>Entry Time</th>
            <th>Entry Price</th>
            <th>Exit Time</th>
            <th>Exit Price</th>
            <th>Qty</th>
            <th>Net PnL</th>
            <th>Return</th>
            <th>Reason</th>
          </tr>
        </thead>
        <tbody>
          {trades.length === 0 ? (
            <tr>
              <td colSpan={10}>No completed trades in this simulation window yet.</td>
            </tr>
          ) : (
            trades.map((t) => {
              const isWin = t.net_pnl >= 0;
              const sign = isWin ? '+' : '-';
              return (
                <tr
                  key={t.trade_id}
                  tabIndex={0}
                  onClick={() => onSelectTrade(t)}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter' || e.key === ' ') {
                      e.preventDefault();
                      onSelectTrade(t);
                    }
                  }}
                >
                  <th>#{t.trade_id}</th>
                  <td>{t.side.toUpperCase()}</td>
                  <td className="mono-stat">{t.entry_time}</td>
                  <td className="mono-stat">${t.entry_price.toFixed(2)}</td>
                  <td className="mono-stat">{t.exit_time}</td>
                  <td className="mono-stat">${t.exit_price.toFixed(2)}</td>
                  <td className="mono-stat">{t.quantity.toFixed(4)}</td>
                  <td className={`mono-stat ${isWin ? 'val-positive' : 'val-negative'}`}>
                    {sign}${Math.abs(t.net_pnl).toFixed(2)}
                  </td>
                  <td className={`mono-stat ${isWin ? 'val-positive' : 'val-negative'}`}>
                    {sign}
                    {Math.abs(t.return_pct).toFixed(2)}%
                  </td>
                  <td>{t.exit_reason}</td>
                </tr>
              );
            })
          )}
        </tbody>
      </table>
    </div>
  );
}
