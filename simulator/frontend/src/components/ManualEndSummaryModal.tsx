import { useEffect, useId, useRef } from 'react';
import type { ManualEndedMessage, ManualSessionConfig, OHLCVBar } from '../types';
import { downloadReportJson, downloadTradesCsv } from '../utils/export';
import { EquityChart } from './EquityChart';
import { MetricsPanel } from './MetricsPanel';
import { TradeTable } from './TradeTable';

export interface ManualEndSummaryModalProps {
  open: boolean;
  symbol: string;
  interval: string;
  config: ManualSessionConfig;
  bars: OHLCVBar[];
  summary: ManualEndedMessage | null;
  isDark: boolean;
  onClose: () => void;
  onStartNewSession: () => void;
}

export function ManualEndSummaryModal({
  open,
  symbol,
  interval,
  config,
  bars,
  summary,
  isDark,
  onClose,
  onStartNewSession,
}: ManualEndSummaryModalProps) {
  const titleId = useId();
  const dialogRef = useRef<HTMLDialogElement | null>(null);
  const closeBtnRef = useRef<HTMLButtonElement | null>(null);

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return;

    if (open && summary && !dialog.open) {
      dialog.showModal();
      closeBtnRef.current?.focus();
    } else if ((!open || !summary) && dialog.open) {
      dialog.close();
    }
  }, [open, summary]);

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return;
    const handleClose = () => {
      dialog.returnValue = '';
      onClose();
    };
    dialog.addEventListener('close', handleClose);
    return () => dialog.removeEventListener('close', handleClose);
  }, [onClose]);

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog || 'closedBy' in HTMLDialogElement.prototype) return;

    let pressedOutside = false;
    const isOutside = (e: PointerEvent): boolean => {
      const r = dialog.getBoundingClientRect();
      return (
        e.clientX < r.left ||
        e.clientX > r.right ||
        e.clientY < r.top ||
        e.clientY > r.bottom
      );
    };

    const onPointerDown = (e: PointerEvent) => {
      pressedOutside = isOutside(e);
    };
    const onPointerUp = (e: PointerEvent) => {
      if (pressedOutside && isOutside(e)) {
        dialog.close();
      }
      pressedOutside = false;
    };

    dialog.addEventListener('pointerdown', onPointerDown);
    dialog.addEventListener('pointerup', onPointerUp);
    return () => {
      dialog.removeEventListener('pointerdown', onPointerDown);
      dialog.removeEventListener('pointerup', onPointerUp);
    };
  }, []);

  if (!summary) {
    return (
      <dialog
        ref={dialogRef}
        className="ticker-dialog summary-eval-dialog"
        aria-labelledby={titleId}
        {...({ closedby: 'any' } as Record<string, string>)}
      />
    );
  }

  const { portfolio, metrics, trades, executions, equity_curve, open_position } = summary;

  return (
    <dialog
      ref={dialogRef}
      className="ticker-dialog summary-eval-dialog"
      aria-labelledby={titleId}
      {...({ closedby: 'any' } as Record<string, string>)}
    >
      <div className="ticker-dialog-shell">
        <header className="ticker-dialog-header">
          <div>
            <h1 id={titleId} className="ticker-dialog-title">
              Manual Trading Evaluation — {symbol} ({interval})
            </h1>
            <p className="ticker-dialog-subtitle">
              {summary.reason === 'stopped'
                ? 'Session stopped early by trader'
                : 'Session reached target end date/time'}{' '}
              • {summary.evaluation_start} → {summary.evaluation_end} ({summary.eval_index} /{' '}
              {summary.total_eval_bars} bars)
              {summary.closed_on_stop ? ' • Open position auto-liquidated on stop' : ''}
            </p>
          </div>

          <div className="row-actions">
            <button
              type="button"
              className="btn"
              onClick={() => downloadTradesCsv(symbol, 'manual_trading', trades)}
            >
              Export CSV
            </button>
            <button
              type="button"
              className="btn"
              onClick={() =>
                downloadReportJson({
                  symbol,
                  interval,
                  strategy_id: 'manual_trading',
                  params: {
                    reason: summary.reason,
                    executions_count: executions.length,
                    volume_traded: portfolio.total_volume_traded,
                  },
                  config: {
                    ...config,
                    position_sizing: 'fixed_shares',
                    position_size_value: 1,
                    stop_loss_pct: null,
                    take_profit_pct: null,
                    trailing_stop_pct: null,
                    execution_timing: 'same_close',
                    warmup_bars: 0,
                    atr_period: 14,
                  },
                  metrics,
                  trades,
                  bars,
                })
              }
            >
              Export JSON
            </button>
            <button
              type="button"
              className="btn btn-primary"
              onClick={onStartNewSession}
            >
              New Session
            </button>
            <button
              ref={closeBtnRef}
              type="button"
              className="btn"
              onClick={() => dialogRef.current?.close()}
            >
              Close &amp; Inspect Tabs
            </button>
          </div>
        </header>

        <div className="ticker-dialog-body scroller">
          <div className="status-banner">
            <span>
              <strong>Orders:</strong> {portfolio.buy_count} Buy / {portfolio.sell_count} Sell •{' '}
              <strong>Total Volume:</strong> {portfolio.total_volume_traded.toFixed(4)} shares •{' '}
              <strong>Realized PnL:</strong>{' '}
              <span className={portfolio.realized_pnl >= 0 ? 'val-positive' : 'val-negative'}>
                {portfolio.realized_pnl >= 0 ? '+' : '-'}$
                {Math.abs(portfolio.realized_pnl).toFixed(2)}
              </span>{' '}
              • <strong>Ending Cash:</strong> ${portfolio.cash.toFixed(2)}
            </span>
          </div>

          <MetricsPanel metrics={metrics} openPosition={open_position} />

          {equity_curve.length > 0 && (
            <div>
              <h2 className="section-heading" style={{ marginBlockEnd: '0.5rem' }}>
                Portfolio Equity vs. Buy &amp; Hold Benchmark
              </h2>
              <EquityChart equityCurve={equity_curve} isDark={isDark} />
            </div>
          )}

          <TradeTable trades={trades} onSelectTrade={() => dialogRef.current?.close()} />
        </div>
      </div>
    </dialog>
  );
}
