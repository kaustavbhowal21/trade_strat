import type {
  BacktestCompareResponse,
  BacktestConfig,
  BacktestRunResponse,
  CustomRuleDefinition,
  IndicatorConfig,
  IndicatorSpec,
  IntervalSpec,
  ParameterSweepResponse,
  StrategyRunSpec,
  StrategySpec,
  SweepMetricKey,
  TickerMetadata,
} from './types';

async function fetchJson<T>(url: string, init?: RequestInit): Promise<T> {
  const response = await fetch(url, init);
  if (!response.ok) {
    let message = `Request failed (${response.status})`;
    try {
      const data = await response.json();
      if (data && typeof data.detail === 'string') {
        message = data.detail;
      }
    } catch {
      // Keep default HTTP status message if response is non-JSON.
    }
    throw new Error(message);
  }
  return response.json() as Promise<T>;
}

export function fetchIntervals(): Promise<IntervalSpec[]> {
  return fetchJson<IntervalSpec[]>('/api/data/intervals');
}

export function fetchIndicatorCatalog(): Promise<IndicatorSpec[]> {
  return fetchJson<IndicatorSpec[]>('/api/indicators');
}

export function fetchStrategyCatalog(): Promise<StrategySpec[]> {
  return fetchJson<StrategySpec[]>('/api/strategies');
}

export function fetchTickerMetadata(symbol: string): Promise<TickerMetadata> {
  return fetchJson<TickerMetadata>(
    `/api/data/ticker/${encodeURIComponent(symbol.trim().toUpperCase())}`,
  );
}

export function clearMarketCache(symbol?: string): Promise<{ deleted_bars: number }> {
  const qs = symbol ? `?symbol=${encodeURIComponent(symbol.trim().toUpperCase())}` : '';
  return fetchJson<{ deleted_bars: number }>(`/api/data/cache${qs}`, {
    method: 'DELETE',
  });
}

export interface RunBacktestParams {
  symbol: string;
  interval: string;
  start: string | null;
  end: string | null;
  adjusted: boolean;
  refresh: boolean;
  strategy_id: string;
  params: Record<string, unknown>;
  custom_rules: CustomRuleDefinition | null;
  extra_indicators: IndicatorConfig[];
  engine: 'event_driven' | 'vectorized';
  auto_warmup: boolean;
  config: BacktestConfig;
}

export function runBacktest(payload: RunBacktestParams): Promise<BacktestRunResponse> {
  return fetchJson<BacktestRunResponse>('/api/backtest/run', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
}

export function buildReplayWebSocketUrl(): string {
  const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
  return `${protocol}//${window.location.host}/ws/simulate`;
}

export interface CompareStrategiesParams {
  symbol: string;
  interval: string;
  start: string | null;
  end: string | null;
  adjusted: boolean;
  refresh: boolean;
  auto_warmup: boolean;
  config: BacktestConfig;
  runs: StrategyRunSpec[];
}

export function compareStrategies(
  payload: CompareStrategiesParams,
): Promise<BacktestCompareResponse> {
  return fetchJson<BacktestCompareResponse>('/api/backtest/compare', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
}

export interface ParameterSweepParams {
  symbol: string;
  interval: string;
  start: string | null;
  end: string | null;
  adjusted: boolean;
  refresh: boolean;
  strategy_id: string;
  base_params: Record<string, unknown>;
  param_grid: Record<string, unknown[]>;
  engine: 'vectorized' | 'event_driven';
  sort_by: SweepMetricKey;
  max_combinations: number;
  auto_warmup: boolean;
  config: BacktestConfig;
}

export function runParameterSweep(
  payload: ParameterSweepParams,
): Promise<ParameterSweepResponse> {
  return fetchJson<ParameterSweepResponse>('/api/backtest/sweep', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
}
