import type {
  DatasetStatusResponse,
  IntervalSpec,
  ManualSessionConfig,
} from '../types';

export type ManualSessionStatus = 'idle' | 'starting' | 'running' | 'paused' | 'ended';

export interface ManualSessionSetupProps {
  symbol: string;
  interval: string;
  intervals: IntervalSpec[];
  startDateTime: string;
  endDateTime: string;
  useCurrentEnd: boolean;
  config: ManualSessionConfig;
  sessionStatus: ManualSessionStatus;
  setupError: string | null;
  busyDownload: boolean;
  datasetStatus: DatasetStatusResponse | null;
  onSymbolChange: (next: string) => void;
  onOpenExplorer: () => void;
  onIntervalChange: (next: string) => void;
  onStartDateTimeChange: (next: string) => void;
  onEndDateTimeChange: (next: string) => void;
  onUseCurrentEndChange: (next: boolean) => void;
  onConfigChange: (next: ManualSessionConfig) => void;
  onStartSession: () => void;
  onDownloadData: () => void;
}

export function ManualSessionSetup({
  symbol,
  interval,
  intervals,
  startDateTime,
  endDateTime,
  useCurrentEnd,
  config,
  sessionStatus,
  setupError,
  busyDownload,
  datasetStatus,
  onSymbolChange,
  onOpenExplorer,
  onIntervalChange,
  onStartDateTimeChange,
  onEndDateTimeChange,
  onUseCurrentEndChange,
  onConfigChange,
  onStartSession,
  onDownloadData,
}: ManualSessionSetupProps) {
  const locked = sessionStatus === 'running' || sessionStatus === 'paused' || sessionStatus === 'starting';
  const selectedInterval = intervals.find((i) => i.interval === interval) ?? null;

  return (
    <section className="studio-card" aria-label="Manual Trading Session Setup">
      <div className="studio-card-head">
        <h2>Manual Session Setup</h2>
        {locked && <span className="phase-badge">Locked Active</span>}
      </div>

      <div className="field">
        <label htmlFor="manual-symbol-input">Ticker Symbol</label>
        <div className="ticker-input-group">
          <input
            id="manual-symbol-input"
            type="text"
            value={symbol}
            disabled={locked}
            autoCorrect="off"
            spellCheck={false}
            placeholder="AAPL"
            onChange={(e) => onSymbolChange(e.target.value.toUpperCase())}
          />
          <button
            type="button"
            className="btn btn-ticker-browse"
            disabled={locked}
            onClick={onOpenExplorer}
          >
            All…
          </button>
        </div>
      </div>

      <div className="grid-2">
        <div className="field">
          <label htmlFor="manual-interval-select">Candle Interval</label>
          <select
            id="manual-interval-select"
            value={interval}
            disabled={locked}
            onChange={(e) => onIntervalChange(e.target.value)}
          >
            {(intervals.length > 0
              ? intervals
              : [{ interval: '1h', label: '1 Hour' } as IntervalSpec]
            ).map((item) => (
              <option key={item.interval} value={item.interval}>
                {item.label} ({item.interval})
              </option>
            ))}
          </select>
        </div>

        <div className="field">
          <label htmlFor="manual-capital-input">Fixed Portfolio ($)</label>
          <input
            id="manual-capital-input"
            type="number"
            min={100}
            step={500}
            disabled={locked}
            value={config.initial_capital}
            onChange={(e) =>
              onConfigChange({
                ...config,
                initial_capital: Math.max(100, Number(e.target.value) || 10000),
              })
            }
          />
        </div>
      </div>

      <div className="field">
        <label htmlFor="manual-start-dt">Start Date &amp; Time (Past)</label>
        <input
          id="manual-start-dt"
          type="datetime-local"
          disabled={locked}
          value={startDateTime}
          onChange={(e) => onStartDateTimeChange(e.target.value)}
        />
      </div>

      <div className="checkbox-row">
        <input
          id="manual-now-chk"
          type="checkbox"
          disabled={locked}
          checked={useCurrentEnd}
          onChange={(e) => onUseCurrentEndChange(e.target.checked)}
        />
        <label htmlFor="manual-now-chk">Trade up to Current Date &amp; Time</label>
      </div>

      {!useCurrentEnd && (
        <div className="field">
          <label htmlFor="manual-end-dt">End Date &amp; Time</label>
          <input
            id="manual-end-dt"
            type="datetime-local"
            disabled={locked}
            value={endDateTime}
            onChange={(e) => onEndDateTimeChange(e.target.value)}
          />
        </div>
      )}

      {selectedInterval?.max_age_days && (
        <div className="muted-caption">
          Yahoo limit for {selectedInterval.interval}: max last {selectedInterval.max_age_days} days.
        </div>
      )}

      <div className="grid-2">
        <div className="field">
          <label htmlFor="manual-comm-input">Comm (bps)</label>
          <input
            id="manual-comm-input"
            type="number"
            min={0}
            step={1}
            disabled={locked}
            value={config.commission_bps}
            onChange={(e) =>
              onConfigChange({
                ...config,
                commission_bps: Math.max(0, Number(e.target.value) || 0),
              })
            }
          />
        </div>
        <div className="field">
          <label htmlFor="manual-slip-input">Slippage (bps)</label>
          <input
            id="manual-slip-input"
            type="number"
            min={0}
            step={1}
            disabled={locked}
            value={config.slippage_bps}
            onChange={(e) =>
              onConfigChange({
                ...config,
                slippage_bps: Math.max(0, Number(e.target.value) || 0),
              })
            }
          />
        </div>
      </div>

      <div className="checkbox-row">
        <input
          id="manual-short-chk"
          type="checkbox"
          disabled={locked}
          checked={config.allow_short}
          onChange={(e) =>
            onConfigChange({ ...config, allow_short: e.target.checked })
          }
        />
        <label htmlFor="manual-short-chk">Allow Short Selling</label>
      </div>

      <div className="checkbox-row">
        <input
          id="manual-frac-chk"
          type="checkbox"
          disabled={locked}
          checked={config.allow_fractional_shares}
          onChange={(e) =>
            onConfigChange({ ...config, allow_fractional_shares: e.target.checked })
          }
        />
        <label htmlFor="manual-frac-chk">Allow Fractional Volumes</label>
      </div>

      {datasetStatus && (
        <div className="dataset-status-row">
          <span className="muted-caption">Dataset cache:</span>
          <span
            className={`cache-pill ${
              datasetStatus.window_cached
                ? 'cached'
                : datasetStatus.has_local_bars
                  ? 'partial'
                  : 'missing'
            }`}
          >
            {datasetStatus.window_cached
              ? `Ready (${datasetStatus.local_bar_count} bars)`
              : datasetStatus.has_local_bars
                ? 'Partial Cache'
                : 'Will Fetch yfinance'}
          </span>
        </div>
      )}

      {setupError && (
        <div className="manual-error-box" role="alert">
          <strong>Setup Error:</strong> <span>{setupError}</span>
        </div>
      )}

      <div className="manual-setup-actions">
        <button
          type="button"
          className="btn btn-primary"
          disabled={locked || busyDownload}
          onClick={onStartSession}
        >
          {sessionStatus === 'starting'
            ? 'Loading Market…'
            : sessionStatus === 'ended'
              ? 'Start New Session'
              : 'Start Manual Trading'}
        </button>
        <button
          type="button"
          className="btn"
          disabled={locked || busyDownload}
          onClick={onDownloadData}
          title="Pre-download historical candles for this window"
        >
          {busyDownload ? 'Downloading…' : 'Download'}
        </button>
      </div>
    </section>
  );
}
