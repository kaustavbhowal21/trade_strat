import type {
  BacktestConfig,
  OHLCVBar,
  PerformanceMetrics,
  TradeRecord,
} from '../types';

function csvCell(value: string | number): string {
  const str = String(value);
  if (/[",\n\r]/.test(str)) {
    return `"${str.replace(/"/g, '""')}"`;
  }
  return str;
}

function triggerDownload(filename: string, content: string, mimeType: string): void {
  const blob = new Blob([content], { type: mimeType });
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement('a');
  anchor.href = url;
  anchor.download = filename;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export function downloadTradesCsv(
  symbol: string,
  strategyId: string,
  trades: TradeRecord[],
): void {
  const headers = [
    'trade_id',
    'side',
    'entry_time',
    'entry_price',
    'exit_time',
    'exit_price',
    'quantity',
    'gross_pnl',
    'commission_paid',
    'slippage_cost',
    'net_pnl',
    'return_pct',
    'holding_bars',
    'exit_reason',
  ];
  const rows = trades.map((t) =>
    [
      t.trade_id,
      t.side,
      t.entry_time,
      t.entry_price.toFixed(6),
      t.exit_time,
      t.exit_price.toFixed(6),
      t.quantity.toFixed(6),
      t.gross_pnl.toFixed(4),
      t.commission_paid.toFixed(4),
      t.slippage_cost.toFixed(4),
      t.net_pnl.toFixed(4),
      t.return_pct.toFixed(4),
      t.holding_bars,
      t.exit_reason,
    ]
      .map(csvCell)
      .join(','),
  );
  const csv = [headers.join(','), ...rows].join('\n');
  const safeSym = symbol.replace(/[^A-Za-z0-9._-]+/g, '_') || 'ticker';
  const safeStrat = strategyId.replace(/[^A-Za-z0-9._-]+/g, '_') || 'strategy';
  triggerDownload(`${safeSym}_${safeStrat}_trades.csv`, csv, 'text/csv;charset=utf-8');
}

export function downloadReportJson(payload: {
  symbol: string;
  interval: string;
  strategy_id: string;
  params: Record<string, unknown>;
  config: BacktestConfig;
  metrics: PerformanceMetrics;
  trades: TradeRecord[];
  bars: OHLCVBar[];
}): void {
  const safeSym = payload.symbol.replace(/[^A-Za-z0-9._-]+/g, '_') || 'ticker';
  const safeStrat = payload.strategy_id.replace(/[^A-Za-z0-9._-]+/g, '_') || 'strategy';
  triggerDownload(
    `${safeSym}_${safeStrat}_report.json`,
    JSON.stringify(payload, null, 2),
    'application/json;charset=utf-8',
  );
}
