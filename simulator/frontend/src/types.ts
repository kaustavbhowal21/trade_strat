export interface IntervalSpec {
  interval: string;
  label: string;
  is_intraday: boolean;
  seconds_per_bar: number;
  max_age_days: number | null;
  max_range_days: number | null;
  default_lookback_days: number;
}

export interface OHLCVBar {
  timestamp: number;
  time: string;
  open: number;
  high: number;
  low: number;
  close: number;
  volume: number;
}

export interface IndicatorParamSpec {
  name: string;
  label: string;
  param_type: 'int' | 'float' | 'string';
  default: number | string;
  min_value: number | null;
  max_value: number | null;
  step: number | null;
  options: string[] | null;
}

export interface IndicatorSpec {
  id: string;
  name: string;
  category: 'trend' | 'momentum' | 'volatility' | 'volume';
  pane: 'overlay' | 'subpane';
  outputs: string[];
  params: IndicatorParamSpec[];
  description: string;
}

export interface IndicatorConfig {
  id: string;
  params: Record<string, number | string>;
  alias?: string | null;
}

export interface IndicatorSeriesOutput {
  key: string;
  id: string;
  pane: 'overlay' | 'subpane';
  params: Record<string, unknown>;
  series: Record<string, Array<number | null>>;
}

export interface StrategyParamSpec {
  name: string;
  label: string;
  param_type: 'int' | 'float' | 'string' | 'bool';
  default: number | string | boolean;
  min_value: number | null;
  max_value: number | null;
  step: number | null;
  options: string[] | null;
  description: string;
}

export interface StrategySpec {
  id: string;
  name: string;
  category: 'trend' | 'mean_reversion' | 'momentum' | 'volatility' | 'custom';
  description: string;
  supports_short: boolean;
  params: StrategyParamSpec[];
  default_indicators: IndicatorConfig[];
}

export interface RuleOperand {
  kind: 'price' | 'indicator' | 'constant';
  field?: 'open' | 'high' | 'low' | 'close' | 'volume';
  indicator_key?: string;
  output?: string;
  value?: number;
}

export interface RuleCondition {
  left: RuleOperand;
  operator: 'gt' | 'gte' | 'lt' | 'lte' | 'cross_above' | 'cross_below';
  right: RuleOperand;
}

export interface RuleGroup {
  logic: 'all' | 'any';
  conditions: RuleCondition[];
}

export interface CustomRuleDefinition {
  indicators: IndicatorConfig[];
  entry_long: RuleGroup;
  exit_long?: RuleGroup | null;
  entry_short?: RuleGroup | null;
  exit_short?: RuleGroup | null;
}

export interface BacktestConfig {
  initial_capital: number;
  commission_bps: number;
  fixed_commission: number;
  slippage_bps: number;
  allow_short: boolean;
  position_sizing: 'percent_equity' | 'fixed_cash' | 'fixed_shares' | 'atr_risk';
  position_size_value: number;
  allow_fractional_shares: boolean;
  stop_loss_pct: number | null;
  take_profit_pct: number | null;
  trailing_stop_pct: number | null;
  execution_timing: 'next_open' | 'same_close';
  warmup_bars: number;
  interval: string;
  risk_free_rate: number;
  atr_period: number;
}

export interface TradeRecord {
  trade_id: number;
  side: 'long' | 'short';
  entry_timestamp: number;
  entry_time: string;
  entry_price: number;
  exit_timestamp: number;
  exit_time: string;
  exit_price: number;
  quantity: number;
  gross_pnl: number;
  commission_paid: number;
  slippage_cost: number;
  net_pnl: number;
  return_pct: number;
  holding_bars: number;
  exit_reason: 'signal' | 'stop_loss' | 'take_profit' | 'trailing_stop' | 'reversal' | 'manual';
}

export interface OpenPositionSummary {
  side: 'long' | 'short';
  entry_timestamp: number;
  entry_time: string;
  entry_price: number;
  mark_price: number;
  quantity: number;
  unrealized_pnl: number;
  unrealized_return_pct: number;
}

export interface EquityPoint {
  timestamp: number;
  time: string;
  equity: number;
  cash: number;
  position_qty: number;
  close: number;
  benchmark_equity: number;
  drawdown_pct: number;
}

export interface MonthlyReturnEntry {
  year: number;
  month: number;
  return_pct: number;
}

export interface PerformanceMetrics {
  initial_capital: number;
  final_equity: number;
  net_profit: number;
  total_return_pct: number;
  cagr_pct: number;
  benchmark_return_pct: number;
  excess_return_pct: number;
  alpha_pct: number;
  beta: number;
  annualized_volatility_pct: number;
  sharpe_ratio: number;
  sortino_ratio: number;
  calmar_ratio: number | null;
  omega_ratio: number | null;
  var_95_pct: number;
  cvar_95_pct: number;
  max_drawdown_pct: number;
  max_drawdown_duration_bars: number;
  avg_drawdown_pct: number;
  total_trades: number;
  winning_trades: number;
  losing_trades: number;
  win_rate_pct: number;
  profit_factor: number | null;
  expectancy: number;
  expectancy_pct: number;
  avg_win: number;
  avg_loss: number;
  largest_win: number;
  largest_loss: number;
  avg_trade_duration_bars: number;
  max_consecutive_wins: number;
  max_consecutive_losses: number;
  exposure_pct: number;
  total_commissions: number;
  total_slippage_cost: number;
  monthly_returns: MonthlyReturnEntry[];
}

export interface BacktestResult {
  engine: 'event_driven' | 'vectorized';
  config: BacktestConfig;
  evaluation_start: string;
  evaluation_end: string;
  evaluation_bars: number;
  warmup_bars: number;
  metrics: PerformanceMetrics;
  equity_curve: EquityPoint[];
  trades: TradeRecord[];
  open_position: OpenPositionSummary | null;
}

export interface BacktestRunResponse {
  symbol: string;
  interval: string;
  start: string;
  end: string;
  strategy_id: string;
  strategy_name: string;
  params: Record<string, unknown>;
  bars: OHLCVBar[];
  indicators: IndicatorSeriesOutput[];
  signals: Array<number | null>;
  result: BacktestResult;
}

export interface ReplayIndicatorMeta {
  key: string;
  id: string;
  pane: 'overlay' | 'subpane';
  outputs: string[];
}

export interface ReplayInitMessage {
  type: 'init';
  symbol: string;
  interval: string;
  start: string;
  end: string;
  strategy_id: string;
  strategy_name: string;
  params: Record<string, unknown>;
  total_eval_bars: number;
  indicator_meta: ReplayIndicatorMeta[];
  warmup: Array<{
    bar: OHLCVBar;
    indicators: Record<string, Record<string, number | null>>;
  }>;
}

export interface ReplayTickMessage {
  type: 'tick';
  eval_index: number;
  total_eval_bars: number;
  bar: OHLCVBar;
  indicators: Record<string, Record<string, number | null>>;
  signal: number | null;
  equity_point: EquityPoint;
  new_trades: TradeRecord[];
  open_position: OpenPositionSummary | null;
  metrics: PerformanceMetrics;
}

export interface ReplaySnapshotMessage {
  type: 'snapshot';
  eval_index: number;
  total_eval_bars: number;
  bars: OHLCVBar[];
  indicators: Record<string, Record<string, Array<number | null>>>;
  signals: Array<number | null>;
  equity_curve: EquityPoint[];
  trades: TradeRecord[];
  open_position: OpenPositionSummary | null;
  metrics: PerformanceMetrics;
}

export type ReplayServerMessage =
  | ReplayInitMessage
  | ReplayTickMessage
  | ReplaySnapshotMessage
  | { type: 'paused'; eval_index: number }
  | { type: 'stopped' }
  | {
      type: 'complete';
      total_eval_bars: number;
      metrics: PerformanceMetrics;
      open_position: OpenPositionSummary | null;
    }
  | { type: 'error'; detail: string };

export interface StrategyRunSpec {
  label: string;
  strategy_id: string;
  params: Record<string, unknown>;
  custom_rules?: CustomRuleDefinition | null;
  engine: 'event_driven' | 'vectorized';
}

export interface ComparedRunResult {
  label: string;
  strategy_id: string;
  strategy_name: string;
  params: Record<string, unknown>;
  result: BacktestResult;
}

export interface BacktestCompareResponse {
  symbol: string;
  interval: string;
  start: string;
  end: string;
  warmup_bars: number;
  runs: ComparedRunResult[];
}

export type SweepMetricKey =
  | 'sharpe_ratio'
  | 'total_return_pct'
  | 'sortino_ratio'
  | 'calmar_ratio'
  | 'net_profit'
  | 'win_rate_pct';

export interface SweepResultEntry {
  rank: number;
  params: Record<string, unknown>;
  metrics: PerformanceMetrics;
}

export interface TickerMetadata {
  symbol: string;
  valid: boolean;
  name: string | null;
  exchange: string | null;
  currency: string | null;
  quote_type: string | null;
  timezone: string | null;
  regular_market_price: number | null;
  previous_close: number | null;
}

export interface ParameterSweepResponse {
  symbol: string;
  interval: string;
  start: string;
  end: string;
  strategy_id: string;
  engine: 'vectorized' | 'event_driven';
  sort_by: SweepMetricKey;
  total_combinations: number;
  results: SweepResultEntry[];
}

export interface TickerSearchItem {
  symbol: string;
  name: string | null;
  exchange: string | null;
  quote_type: string | null;
  sector: string | null;
  industry: string | null;
  cached_locally: boolean;
  cached_intervals: string[];
  cached_bars: number;
}

export interface TickerSearchResponse {
  query: string;
  results: TickerSearchItem[];
}

export interface CachedSeriesSummary {
  symbol: string;
  interval: string;
  adjusted: boolean;
  bar_count: number;
  earliest_time: string | null;
  latest_time: string | null;
}

export interface CacheStatsResponse {
  db_path: string;
  cached_series_count: number;
  total_bars: number;
  series: CachedSeriesSummary[];
}

export interface DatasetStatusResponse {
  symbol: string;
  interval: string;
  start: string;
  end: string;
  adjusted: boolean;
  warmup_bars: number;
  window_cached: boolean;
  has_local_bars: boolean;
  local_bar_count: number;
  local_earliest_time: string | null;
  local_latest_time: string | null;
  cached_intervals: string[];
  metadata_cached: boolean;
  ticker: TickerMetadata | null;
}

export interface OHLCVResponse {
  symbol: string;
  interval: string;
  start: string;
  end: string;
  adjusted: boolean;
  cache_hit: boolean;
  bar_count: number;
  warmup_bars: number;
  warning: string | null;
  bars: OHLCVBar[];
}

export interface DatasetDownloadResponse {
  ohlcv: OHLCVResponse;
  ticker: TickerMetadata | null;
  status: DatasetStatusResponse;
}

export interface ManualSessionConfig {
  initial_capital: number;
  commission_bps: number;
  fixed_commission: number;
  slippage_bps: number;
  allow_short: boolean;
  allow_fractional_shares: boolean;
  interval: string;
  risk_free_rate: number;
}

export interface ManualExecutionRecord {
  exec_id: number;
  bar_index: number;
  timestamp: number;
  time: string;
  side: 'BUY' | 'SELL';
  quantity: number;
  raw_price: number;
  fill_price: number;
  notional: number;
  commission: number;
  slippage_cost: number;
  realized_pnl: number;
  cash_after: number;
  position_qty_after: number;
}

export interface ManualPortfolioState {
  initial_capital: number;
  cash: number;
  equity: number;
  stock_value: number;
  position_side: 'long' | 'short' | 'flat';
  position_qty: number;
  avg_entry_price: number | null;
  mark_price: number;
  unrealized_pnl: number;
  unrealized_return_pct: number;
  realized_pnl: number;
  total_return_pct: number;
  total_volume_traded: number;
  buy_count: number;
  sell_count: number;
  max_buy_qty: number;
  max_sell_qty: number;
}

export interface ManualInitMessage {
  type: 'init';
  symbol: string;
  interval: string;
  start: string;
  end: string;
  total_eval_bars: number;
  seconds_per_bar: number;
  indicator_meta: ReplayIndicatorMeta[];
  warmup: Array<{
    bar: OHLCVBar;
    indicators: Record<string, Record<string, number | null>>;
  }>;
  portfolio: ManualPortfolioState;
  metrics: PerformanceMetrics;
}

export interface ManualTickMessage {
  type: 'tick';
  eval_index: number;
  total_eval_bars: number;
  bars: OHLCVBar[];
  indicators: Record<string, Record<string, Array<number | null>>>;
  equity_points: EquityPoint[];
  portfolio: ManualPortfolioState;
  open_position: OpenPositionSummary | null;
  metrics: PerformanceMetrics;
}

export interface ManualOrderAckMessage {
  type: 'order_filled';
  execution: ManualExecutionRecord;
  new_trades: TradeRecord[];
  equity_point: EquityPoint;
  portfolio: ManualPortfolioState;
  open_position: OpenPositionSummary | null;
  metrics: PerformanceMetrics;
}

export interface ManualOrderRejectedMessage {
  type: 'order_rejected';
  code: string;
  detail: string;
  side: 'buy' | 'sell';
  requested_qty: number | null;
}

export interface ManualIndicatorsUpdatedMessage {
  type: 'indicators_updated';
  indicator_meta: ReplayIndicatorMeta[];
  indicators: Record<string, Record<string, Array<number | null>>>;
}

export interface ManualEndedMessage {
  type: 'ended';
  reason: 'stopped' | 'completed';
  eval_index: number;
  total_eval_bars: number;
  evaluation_start: string;
  evaluation_end: string;
  closed_on_stop: boolean;
  forced_closing_execution: ManualExecutionRecord | null;
  portfolio: ManualPortfolioState;
  metrics: PerformanceMetrics;
  equity_curve: EquityPoint[];
  trades: TradeRecord[];
  executions: ManualExecutionRecord[];
  open_position: OpenPositionSummary | null;
}

export type ManualServerMessage =
  | ManualInitMessage
  | ManualTickMessage
  | ManualOrderAckMessage
  | ManualOrderRejectedMessage
  | ManualIndicatorsUpdatedMessage
  | ManualEndedMessage
  | { type: 'paused'; eval_index: number }
  | { type: 'error'; detail: string };
