import { useState } from 'react';
import type {
  ManualPortfolioState,
  ManualSessionConfig,
  OHLCVBar,
} from '../types';

export interface ManualOrderTicketProps {
  symbol: string;
  portfolio: ManualPortfolioState | null;
  config: ManualSessionConfig;
  currentBar: OHLCVBar | null;
  prevBar: OHLCVBar | null;
  sessionActive: boolean;
  orderError: string | null;
  onClearError: () => void;
  onBuy: (rawQty: string) => void;
  onSell: (rawQty: string) => void;
  onClosePosition: () => void;
}

export function ManualOrderTicket({
  symbol,
  portfolio,
  config,
  currentBar,
  prevBar,
  sessionActive,
  orderError,
  onClearError,
  onBuy,
  onSell,
  onClosePosition,
}: ManualOrderTicketProps) {
  const [volumeInput, setVolumeInput] = useState<string>('10');

  const markPrice = currentBar?.close ?? portfolio?.mark_price ?? 0;
  const barChange =
    currentBar && prevBar && prevBar.close > 0
      ? ((currentBar.close / prevBar.close) - 1) * 100
      : 0;

  const parsedQty = Number(volumeInput);
  const validPreviewQty = Number.isFinite(parsedQty) && parsedQty > 0 ? parsedQty : 0;
  const slipFrac = config.slippage_bps / 10000;
  const commRate = config.commission_bps / 10000;

  const estBuyFill = markPrice * (1 + slipFrac);
  const estBuyNotional = validPreviewQty * estBuyFill;
  const estBuyFee = estBuyNotional * commRate + config.fixed_commission;
  const estBuyTotal = estBuyNotional + estBuyFee;

  const setPresetQty = (qty: number) => {
    onClearError();
    if (!Number.isFinite(qty) || qty <= 0) {
      setVolumeInput('0');
      return;
    }
    const formatted = config.allow_fractional_shares
      ? String(Math.floor(qty * 10000) / 10000)
      : String(Math.floor(qty));
    setVolumeInput(formatted);
  };

  return (
    <section className="studio-card" aria-label="Manual Order Ticket">
      <div className="studio-card-head">
        <h2>Order Ticket</h2>
        {currentBar && (
          <span className="mono-stat">
            ${markPrice.toFixed(2)}{' '}
            <span className={barChange >= 0 ? 'val-positive' : 'val-negative'}>
              ({barChange >= 0 ? '+' : ''}
              {barChange.toFixed(2)}%)
            </span>
          </span>
        )}
      </div>

      {currentBar ? (
        <div className="muted-caption mono-stat">
          Active Candle: {currentBar.time} • O:{currentBar.open.toFixed(2)} H:
          {currentBar.high.toFixed(2)} L:{currentBar.low.toFixed(2)} C:
          {currentBar.close.toFixed(2)}
        </div>
      ) : (
        <div className="muted-caption">
          Start a manual session to reveal candles and place buy/sell orders.
        </div>
      )}

      <div className="field">
        <label htmlFor="manual-volume-input">
          Volume (Shares / Units of {symbol.trim().toUpperCase() || 'TICKER'})
        </label>
        <input
          id="manual-volume-input"
          type="text"
          inputMode="decimal"
          value={volumeInput}
          aria-invalid={orderError ? 'true' : 'false'}
          aria-describedby={orderError ? 'manual-order-error-box' : undefined}
          onChange={(e) => {
            setVolumeInput(e.target.value);
            if (orderError) onClearError();
          }}
          placeholder={config.allow_fractional_shares ? 'e.g. 10 or 2.5' : 'e.g. 10'}
        />
      </div>

      {portfolio && (
        <div className="preset-qty-row" aria-label="Quick volume presets">
          <button
            type="button"
            className="btn btn-compact"
            disabled={!sessionActive}
            onClick={() => setPresetQty(portfolio.max_buy_qty * 0.25)}
          >
            25% Buy
          </button>
          <button
            type="button"
            className="btn btn-compact"
            disabled={!sessionActive}
            onClick={() => setPresetQty(portfolio.max_buy_qty * 0.5)}
          >
            50% Buy
          </button>
          <button
            type="button"
            className="btn btn-compact"
            disabled={!sessionActive}
            onClick={() => setPresetQty(portfolio.max_buy_qty)}
          >
            Max ({portfolio.max_buy_qty.toFixed(config.allow_fractional_shares ? 2 : 0)})
          </button>
          {Math.abs(portfolio.position_qty) > 1e-9 && (
            <>
              <button
                type="button"
                className="btn btn-compact"
                disabled={!sessionActive}
                onClick={() => setPresetQty(Math.abs(portfolio.position_qty) * 0.5)}
              >
                50% Pos
              </button>
              <button
                type="button"
                className="btn btn-compact"
                disabled={!sessionActive}
                onClick={() => {
                  onClearError();
                  onClosePosition();
                }}
              >
                Close All
              </button>
            </>
          )}
        </div>
      )}

      {markPrice > 0 && validPreviewQty > 0 && (
        <div className="muted-caption mono-stat">
          Est. Value: ${(validPreviewQty * markPrice).toLocaleString(undefined, { maximumFractionDigits: 2 })}{' '}
          | Buy Total (incl. fee/slip): $
          {estBuyTotal.toLocaleString(undefined, { maximumFractionDigits: 2 })}
        </div>
      )}

      <div className="manual-order-buttons">
        <button
          type="button"
          className="btn btn-buy"
          onClick={() => onBuy(volumeInput)}
        >
          Buy {symbol.trim().toUpperCase()}
        </button>
        <button
          type="button"
          className="btn btn-sell"
          onClick={() => onSell(volumeInput)}
        >
          Sell {symbol.trim().toUpperCase()}
        </button>
      </div>

      {orderError && (
        <div
          id="manual-order-error-box"
          className="manual-error-box"
          role="alert"
        >
          <div className="manual-error-head">
            <strong>Invalid / Illegal Transaction</strong>
            <button
              type="button"
              className="manual-error-dismiss"
              aria-label="Dismiss transaction error"
              onClick={onClearError}
            >
              ×
            </button>
          </div>
          <span>{orderError}</span>
        </div>
      )}
    </section>
  );
}
