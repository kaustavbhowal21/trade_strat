import type { OHLCVBar } from '../types';
import type { ManualSessionStatus } from './ManualSessionSetup';

export const MARKET_SPEED_PRESETS: Array<{ label: string; secondsPerSec: number }> = [
  { label: '15 min / sec', secondsPerSec: 900 },
  { label: '1 hour / sec', secondsPerSec: 3600 },
  { label: '4 hours / sec', secondsPerSec: 14400 },
  { label: '12 hours / sec', secondsPerSec: 43200 },
  { label: '1 day / sec', secondsPerSec: 86400 },
  { label: '3 days / sec', secondsPerSec: 259200 },
  { label: '1 week / sec', secondsPerSec: 604800 },
];

export interface ManualControlBarProps {
  sessionStatus: ManualSessionStatus;
  playing: boolean;
  evalCursor: number;
  totalBars: number;
  currentBar: OHLCVBar | null;
  secondsPerBar: number;
  marketSpeedSec: number;
  skipMarketGaps: boolean;
  closeOnStop: boolean;
  onPlay: () => void;
  onPause: () => void;
  onStep: (count: number) => void;
  onSpeedChange: (speedSec: number) => void;
  onToggleSkipGaps: (next: boolean) => void;
  onToggleCloseOnStop: (next: boolean) => void;
  onStop: () => void;
  onOpenReport?: () => void;
}

function formatPaceSummary(speedSec: number, secondsPerBar: number): string {
  if (secondsPerBar <= 0) return '';
  const barsPerSec = speedSec / secondsPerBar;
  if (barsPerSec >= 1) {
    return `${barsPerSec >= 10 ? barsPerSec.toFixed(0) : barsPerSec.toFixed(1)} candles/sec`;
  }
  const secPerBar = secondsPerBar / speedSec;
  return `1 candle / ${secPerBar.toFixed(1)}s`;
}

export function ManualControlBar({
  sessionStatus,
  playing,
  evalCursor,
  totalBars,
  currentBar,
  secondsPerBar,
  marketSpeedSec,
  skipMarketGaps,
  closeOnStop,
  onPlay,
  onPause,
  onStep,
  onSpeedChange,
  onToggleSkipGaps,
  onToggleCloseOnStop,
  onStop,
  onOpenReport,
}: ManualControlBarProps) {
  const isActive = sessionStatus === 'running' || sessionStatus === 'paused';
  const atEnd = totalBars > 0 && evalCursor >= totalBars;
  const paceText = formatPaceSummary(marketSpeedSec, secondsPerBar);
  const progressPct = totalBars > 0 ? Math.min(100, (evalCursor / totalBars) * 100) : 0;

  return (
    <section className="replay-bar manual-control-bar" aria-label="Manual Trading Playback & Speed Controls">
      {playing ? (
        <button
          type="button"
          className="btn btn-primary"
          disabled={!isActive}
          onClick={onPause}
        >
          Pause Market
        </button>
      ) : (
        <button
          type="button"
          className="btn btn-primary"
          disabled={!isActive || atEnd}
          onClick={onPlay}
        >
          Play Market
        </button>
      )}

      <button
        type="button"
        className="btn"
        disabled={!isActive || atEnd}
        onClick={() => onStep(1)}
      >
        +1 Candle
      </button>

      <label className="field" style={{ flexDirection: 'row', alignItems: 'center', gap: '0.35rem' }}>
        <span>Time Speed</span>
        <select
          aria-label="Market simulation speed"
          value={marketSpeedSec}
          disabled={!isActive && sessionStatus !== 'idle'}
          onChange={(e) => onSpeedChange(Number(e.target.value))}
        >
          {MARKET_SPEED_PRESETS.map((p) => (
            <option key={p.secondsPerSec} value={p.secondsPerSec}>
              {p.label}
            </option>
          ))}
        </select>
      </label>

      {paceText && (
        <span className="phase-badge mono-stat" title="Effective candlestick rate at selected interval">
          {paceText}
        </span>
      )}

      <label className="checkbox-row" style={{ gap: '0.3rem' }}>
        <input
          type="checkbox"
          checked={skipMarketGaps}
          disabled={!isActive && sessionStatus !== 'idle'}
          onChange={(e) => onToggleSkipGaps(e.target.checked)}
        />
        <span>Skip Closed-Market Gaps</span>
      </label>

      <div className="replay-progress-wrap">
        <progress
          aria-label="Session timeline progress"
          max={Math.max(1, totalBars)}
          value={evalCursor}
          style={{ inlineSize: '100%' }}
        />
        <span className="mono-stat">
          {evalCursor} / {totalBars} ({progressPct.toFixed(0)}%)
          {currentBar ? ` • ${currentBar.time}` : ''}
        </span>
      </div>

      <label className="checkbox-row" style={{ gap: '0.3rem' }}>
        <input
          type="checkbox"
          checked={closeOnStop}
          disabled={!isActive}
          onChange={(e) => onToggleCloseOnStop(e.target.checked)}
        />
        <span>Liquidate on Stop</span>
      </label>

      {isActive ? (
        <button
          type="button"
          className="btn btn-danger"
          onClick={onStop}
        >
          Stop Session
        </button>
      ) : (
        sessionStatus === 'ended' &&
        onOpenReport && (
          <button
            type="button"
            className="btn btn-secondary"
            onClick={onOpenReport}
          >
            View Final Evaluation
          </button>
        )
      )}
    </section>
  );
}
