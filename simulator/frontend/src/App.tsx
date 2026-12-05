import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import type { Time, UTCTimestamp } from 'lightweight-charts';
import {
  buildManualTradeWebSocketUrl,
  buildReplayWebSocketUrl,
  clearMarketCache,
  computeIndicatorsForChart,
  downloadDataset,
  fetchCacheStats,
  fetchDatasetStatus,
  fetchIndicatorCatalog,
  fetchIntervals,
  fetchStrategyCatalog,
  fetchTickerMetadata,
  runBacktest,
} from './api';
import { downloadReportJson, downloadTradesCsv } from './utils/export';
import { ComparePanel } from './components/ComparePanel';
import { EquityChart } from './components/EquityChart';
import { IndicatorBrowserDialog } from './components/IndicatorBrowserDialog';
import { ManualControlBar } from './components/ManualControlBar';
import { ManualEndSummaryModal } from './components/ManualEndSummaryModal';
import { ManualExecutionsTable } from './components/ManualExecutionsTable';
import { ManualLiveSidebarPanel } from './components/ManualLiveSidebarPanel';
import { ManualOrderTicket } from './components/ManualOrderTicket';
import {
  ManualSessionSetup,
  type ManualSessionStatus,
} from './components/ManualSessionSetup';
import { MetricsPanel } from './components/MetricsPanel';
import { RuleBuilder, defaultCustomRules } from './components/RuleBuilder';
import { SweepPanel } from './components/SweepPanel';
import { TickerExplorerDialog } from './components/TickerExplorerDialog';
import { TradeTable } from './components/TradeTable';
import { TradingChart } from './components/TradingChart';
import type {
  BacktestConfig,
  CacheStatsResponse,
  CustomRuleDefinition,
  DatasetStatusResponse,
  EquityPoint,
  IndicatorConfig,
  IndicatorSeriesOutput,
  IndicatorSpec,
  IntervalSpec,
  ManualEndedMessage,
  ManualExecutionRecord,
  ManualPortfolioState,
  ManualServerMessage,
  ManualSessionConfig,
  OHLCVBar,
  OpenPositionSummary,
  PerformanceMetrics,
  ReplayIndicatorMeta,
  ReplayServerMessage,
  StrategySpec,
  TickerMetadata,
  TradeRecord,
} from './types';

const SYMBOL_VALID_RE = /^[A-Z0-9.=^-]{1,20}$/;

const STARTER_TICKERS: Array<{ symbol: string; label: string }> = [
  { symbol: 'AAPL', label: 'Apple Inc.' },
  { symbol: 'MSFT', label: 'Microsoft Corp.' },
  { symbol: 'NVDA', label: 'NVIDIA Corp.' },
  { symbol: 'TSLA', label: 'Tesla Inc.' },
  { symbol: 'SPY', label: 'SPDR S&P 500 ETF' },
  { symbol: 'QQQ', label: 'Invesco QQQ Trust' },
  { symbol: 'BTC-USD', label: 'Bitcoin USD' },
  { symbol: 'ETH-USD', label: 'Ethereum USD' },
  { symbol: 'RELIANCE.NS', label: 'Reliance Industries (NSE)' },
  { symbol: 'TCS.NS', label: 'Tata Consultancy Services (NSE)' },
];

type TabId = 'metrics' | 'equity' | 'trades' | 'compare' | 'sweep';
type ManualTabId = 'metrics' | 'equity' | 'trades' | 'executions';
type WorkspaceMode = 'strategy' | 'manual';
type ThemeMode = 'system' | 'dark' | 'light';

const DEFAULT_MANUAL_CONFIG: ManualSessionConfig = {
  initial_capital: 10000,
  commission_bps: 10,
  fixed_commission: 0,
  slippage_bps: 5,
  allow_short: false,
  allow_fractional_shares: true,
  interval: '1h',
  risk_free_rate: 0.0,
};

function toLocalDateTimeInput(date: Date): string {
  const pad = (n: number) => String(n).padStart(2, '0');
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`;
}

function localInputToUtcIso(value: string): string | null {
  const trimmed = value.trim();
  if (!trimmed) return null;
  const parsed = new Date(trimmed);
  if (Number.isNaN(parsed.getTime())) return null;
  return parsed.toISOString().slice(0, 19) + 'Z';
}

function defaultManualRange(): { start: string; end: string } {
  const end = new Date();
  const start = new Date(end);
  start.setDate(end.getDate() - 14);
  start.setHours(9, 30, 0, 0);
  return {
    start: toLocalDateTimeInput(start),
    end: toLocalDateTimeInput(end),
  };
}

const DEFAULT_CONFIG: BacktestConfig = {
  initial_capital: 10000,
  commission_bps: 10,
  fixed_commission: 0,
  slippage_bps: 5,
  allow_short: false,
  position_sizing: 'percent_equity',
  position_size_value: 1.0,
  allow_fractional_shares: true,
  stop_loss_pct: null,
  take_profit_pct: null,
  trailing_stop_pct: null,
  execution_timing: 'next_open',
  warmup_bars: 0,
  interval: '1d',
  risk_free_rate: 0.0,
  atr_period: 14,
};

function defaultDateRange(): { start: string; end: string } {
  const end = new Date();
  const start = new Date(end);
  start.setFullYear(end.getFullYear() - 1);
  return {
    start: start.toISOString().slice(0, 10),
    end: end.toISOString().slice(0, 10),
  };
}

export function App() {
  const initialDates = useMemo(() => defaultDateRange(), []);
  const initialManualDates = useMemo(() => defaultManualRange(), []);
  const [workspace, setWorkspace] = useState<WorkspaceMode>('strategy');

  // Theme management respecting prefers-color-scheme change events + optional manual override.
  const [themeMode, setThemeMode] = useState<ThemeMode>('system');
  const [systemPrefersDark, setSystemPrefersDark] = useState<boolean>(() =>
    window.matchMedia('(prefers-color-scheme: dark)').matches,
  );

  useEffect(() => {
    const mq = window.matchMedia('(prefers-color-scheme: dark)');
    const onChange = (e: MediaQueryListEvent) => setSystemPrefersDark(e.matches);
    mq.addEventListener('change', onChange);
    return () => mq.removeEventListener('change', onChange);
  }, []);

  useEffect(() => {
    const root = document.documentElement;
    if (themeMode === 'system') {
      root.removeAttribute('data-theme');
    } else {
      root.setAttribute('data-theme', themeMode);
    }
  }, [themeMode]);

  const isDark = themeMode === 'dark' || (themeMode === 'system' && systemPrefersDark);

  // Catalog state
  const [intervals, setIntervals] = useState<IntervalSpec[]>([]);
  const [indicatorCatalog, setIndicatorCatalog] = useState<IndicatorSpec[]>([]);
  const [strategyCatalog, setStrategyCatalog] = useState<StrategySpec[]>([]);

  // Market & Strategy inputs
  const [symbol, setSymbol] = useState('AAPL');
  const [interval, setInterval] = useState('1d');
  const [startDate, setStartDate] = useState(initialDates.start);
  const [endDate, setEndDate] = useState(initialDates.end);
  const [strategyId, setStrategyId] = useState('ma_crossover');
  const [strategyParams, setStrategyParams] = useState<Record<string, unknown>>({});
  const [customRules, setCustomRules] = useState<CustomRuleDefinition>(() => defaultCustomRules());
  const [extraIndicators, setExtraIndicators] = useState<IndicatorConfig[]>([
    { id: 'rsi', params: { period: 14 }, alias: 'rsi_14' },
  ]);
  const [newExtraIndId, setNewExtraIndId] = useState('bollinger');
  const [engine, setEngine] = useState<'event_driven' | 'vectorized'>('event_driven');
  const [config, setConfig] = useState<BacktestConfig>(DEFAULT_CONFIG);
  const [refreshData, setRefreshData] = useState(false);
  const [tickerInfo, setTickerInfo] = useState<TickerMetadata | null>(null);
  const [cacheStats, setCacheStats] = useState<CacheStatsResponse | null>(null);
  const [datasetStatus, setDatasetStatus] = useState<DatasetStatusResponse | null>(null);
  const [explorerOpen, setExplorerOpen] = useState(false);
  const [indicatorBrowserOpen, setIndicatorBrowserOpen] = useState(false);
  const [busyDownloadSymbol, setBusyDownloadSymbol] = useState<string | null>(null);
  const strategyIndConfigsRef = useRef<IndicatorConfig[]>([]);

  // Simulation / Chart output state
  const [mode, setMode] = useState<'idle' | 'backtest' | 'replay'>('idle');
  const [loading, setLoading] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [statusNote, setStatusNote] = useState<string>('Ready. Configure ticker and strategy, then Run Backtest or Start Live Replay.');

  const [bars, setBars] = useState<OHLCVBar[]>([]);
  const [warmupBars, setWarmupBars] = useState(0);
  const [indicators, setIndicators] = useState<IndicatorSeriesOutput[]>([]);
  const [trades, setTrades] = useState<TradeRecord[]>([]);
  const [openPosition, setOpenPosition] = useState<OpenPositionSummary | null>(null);
  const [equityCurve, setEquityCurve] = useState<EquityPoint[]>([]);
  const [metrics, setMetrics] = useState<PerformanceMetrics | null>(null);
  const [focusRange, setFocusRange] = useState<{ from: Time; to: Time } | null>(null);

  // Replay WebSocket state
  const wsRef = useRef<WebSocket | null>(null);
  const replayMetaRef = useRef<ReplayIndicatorMeta[]>([]);
  const warmupCountRef = useRef<number>(0);
  const [replayPlaying, setReplayPlaying] = useState(false);
  const [replayCursor, setReplayCursor] = useState(0);
  const [replayTotal, setReplayTotal] = useState(0);
  const [speedMs, setSpeedMs] = useState(120);

  // Manual Paper Trading state
  const manualWsRef = useRef<WebSocket | null>(null);
  const manualWarmupRef = useRef<number>(0);
  const [manualInterval, setManualInterval] = useState('1h');
  const [manualStartDT, setManualStartDT] = useState(initialManualDates.start);
  const [manualEndDT, setManualEndDT] = useState(initialManualDates.end);
  const [manualUseCurrentEnd, setManualUseCurrentEnd] = useState(true);
  const [manualConfig, setManualConfig] = useState<ManualSessionConfig>(DEFAULT_MANUAL_CONFIG);
  const [manualStatus, setManualStatus] = useState<ManualSessionStatus>('idle');
  const [manualPlaying, setManualPlaying] = useState(false);
  const [manualCursor, setManualCursor] = useState(0);
  const [manualTotal, setManualTotal] = useState(0);
  const [manualSecPerBar, setManualSecPerBar] = useState(3600);
  const [manualSpeedSec, setManualSpeedSec] = useState(3600);
  const [manualSkipGaps, setManualSkipGaps] = useState(true);
  const [manualCloseOnStop, setManualCloseOnStop] = useState(false);
  const [manualBars, setManualBars] = useState<OHLCVBar[]>([]);
  const [manualWarmupBars, setManualWarmupBars] = useState(0);
  const [manualIndicators, setManualIndicators] = useState<IndicatorSeriesOutput[]>([]);
  const [manualEquityCurve, setManualEquityCurve] = useState<EquityPoint[]>([]);
  const [manualTrades, setManualTrades] = useState<TradeRecord[]>([]);
  const [manualExecutions, setManualExecutions] = useState<ManualExecutionRecord[]>([]);
  const [manualPortfolio, setManualPortfolio] = useState<ManualPortfolioState | null>(null);
  const [manualOpenPosition, setManualOpenPosition] = useState<OpenPositionSummary | null>(null);
  const [manualMetrics, setManualMetrics] = useState<PerformanceMetrics | null>(null);
  const [manualSummary, setManualSummary] = useState<ManualEndedMessage | null>(null);
  const [manualSummaryOpen, setManualSummaryOpen] = useState(false);
  const [manualSetupError, setManualSetupError] = useState<string | null>(null);
  const [manualOrderError, setManualOrderError] = useState<string | null>(null);
  const [manualTab, setManualTab] = useState<ManualTabId>('metrics');

  // Accessible Tabs + beforematch state
  const [activeTab, setActiveTab] = useState<TabId>('metrics');
  const panelRefs = useRef<Record<TabId, HTMLDivElement | null>>({
    metrics: null,
    equity: null,
    trades: null,
    compare: null,
    sweep: null,
  });
  const tabRefs = useRef<Record<TabId, HTMLButtonElement | null>>({
    metrics: null,
    equity: null,
    trades: null,
    compare: null,
    sweep: null,
  });

  // Form validation accessibility sync (ARIA + polite live region)
  const formRef = useRef<HTMLFormElement | null>(null);
  const announcerRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    const form = formRef.current;
    if (!form) return;
    const flagged = new WeakSet<Element>();
    const syncAria = (el: EventTarget | null, announce = false) => {
      if (!(el instanceof HTMLInputElement || el instanceof HTMLSelectElement)) return;
      const invalid = el.matches(':user-invalid') || (!el.validity.valid && el.classList.contains('user-invalid-fallback'));
      const errorId = el.dataset.error;
      if (invalid) {
        el.setAttribute('aria-invalid', 'true');
        if (errorId) {
          const ids = (el.getAttribute('aria-describedby') || '').split(/\s+/).filter((id) => id && id !== errorId);
          ids.push(errorId);
          el.setAttribute('aria-describedby', ids.join(' '));
          const errEl = document.getElementById(errorId);
          if (announce && errEl && announcerRef.current) {
            announcerRef.current.textContent = errEl.textContent?.trim() || '';
          }
        }
        flagged.add(el);
      } else if (flagged.has(el) || el.getAttribute('aria-invalid') !== 'true') {
        el.setAttribute('aria-invalid', 'false');
        if (errorId) {
          const ids = (el.getAttribute('aria-describedby') || '').split(/\s+/).filter((id) => id && id !== errorId);
          if (ids.length) el.setAttribute('aria-describedby', ids.join(' '));
          else el.removeAttribute('aria-describedby');
        }
        flagged.delete(el);
      }
    };

    form.querySelectorAll('input, select').forEach((el) => el.setAttribute('aria-invalid', 'false'));
    const onBlur = (e: Event) => syncAria(e.target, true);
    const onInput = (e: Event) => {
      if (e.target instanceof HTMLElement && e.target.hasAttribute('aria-invalid')) {
        syncAria(e.target, false);
      }
    };
    const onInvalid = (e: Event) => {
      if (e.target instanceof HTMLElement) {
        e.target.classList.add('user-invalid-fallback');
        syncAria(e.target, true);
      }
    };

    form.addEventListener('blur', onBlur, true);
    form.addEventListener('input', onInput);
    form.addEventListener('invalid', onInvalid, true);
    return () => {
      form.removeEventListener('blur', onBlur, true);
      form.removeEventListener('input', onInput);
      form.removeEventListener('invalid', onInvalid, true);
    };
  }, []);

  // Load backend catalogs on mount.
  useEffect(() => {
    let active = true;
    Promise.all([
      fetchIntervals(),
      fetchIndicatorCatalog(),
      fetchStrategyCatalog(),
      fetchCacheStats().catch(() => null),
    ])
      .then(([intv, inds, strats, cache]) => {
        if (!active) return;
        setIntervals(intv);
        setIndicatorCatalog(inds);
        setStrategyCatalog(strats);
        if (cache) setCacheStats(cache);
        const first = strats.find((s) => s.id === 'ma_crossover') || strats[0];
        if (first) {
          const defaults: Record<string, unknown> = {};
          first.params.forEach((p) => {
            defaults[p.name] = p.default;
          });
          setStrategyParams(defaults);
        }
      })
      .catch((err: Error) => {
        if (active) setErrorMsg(`Failed to load backend catalogs: ${err.message}`);
      });
    return () => {
      active = false;
    };
  }, []);

  // Clean up WebSockets on unmount.
  useEffect(() => {
    return () => {
      wsRef.current?.close();
      manualWsRef.current?.close();
    };
  }, []);

  // Support find-in-page automatic tab reveal via beforematch.
  useEffect(() => {
    const cleanups: Array<() => void> = [];
    (['metrics', 'equity', 'trades', 'compare', 'sweep'] as TabId[]).forEach((tabId) => {
      const panel = panelRefs.current[tabId];
      if (!panel) return;
      const handler = () => setActiveTab(tabId);
      panel.addEventListener('beforematch', handler);
      cleanups.push(() => panel.removeEventListener('beforematch', handler));
    });
    return () => cleanups.forEach((fn) => fn());
  }, []);

  const activeStrategySpec = useMemo(
    () => strategyCatalog.find((s) => s.id === strategyId) ?? null,
    [strategyCatalog, strategyId],
  );

  const selectedIntervalSpec = useMemo(
    () => intervals.find((i) => i.interval === interval) ?? null,
    [intervals, interval],
  );

  const warmupHint = useMemo(() => {
    let maxPeriod = 60;
    for (const val of Object.values(strategyParams)) {
      if (typeof val === 'number' && Number.isFinite(val)) {
        maxPeriod = Math.max(maxPeriod, Math.ceil(val));
      }
    }
    for (const ind of extraIndicators) {
      for (const val of Object.values(ind.params)) {
        if (typeof val === 'number' && Number.isFinite(val)) {
          maxPeriod = Math.max(maxPeriod, Math.ceil(val));
        }
      }
    }
    return Math.min(250, maxPeriod);
  }, [strategyParams, extraIndicators]);

  const refreshDatasetMeta = useCallback(
    async (targetSymbol?: string) => {
      const sym = (targetSymbol ?? symbol).trim().toUpperCase();
      try {
        const stats = await fetchCacheStats();
        setCacheStats(stats);
      } catch {
        // Ignore transient cache stats errors.
      }
      if (!SYMBOL_VALID_RE.test(sym)) {
        setDatasetStatus(null);
        return;
      }
      try {
        const effInterval = workspace === 'manual' ? manualInterval : interval;
        const effStart =
          workspace === 'manual' ? localInputToUtcIso(manualStartDT) : startDate || null;
        const effEnd =
          workspace === 'manual'
            ? manualUseCurrentEnd
              ? null
              : localInputToUtcIso(manualEndDT)
            : endDate || null;
        const status = await fetchDatasetStatus({
          symbol: sym,
          interval: effInterval,
          start: effStart,
          end: effEnd,
          adjusted: true,
          warmup_bars: warmupHint,
        });
        setDatasetStatus(status);
        if (status.ticker) {
          setTickerInfo((prev) => (prev?.symbol === sym ? prev : status.ticker));
        }
      } catch {
        setDatasetStatus(null);
      }
    },
    [
      symbol,
      workspace,
      manualInterval,
      manualStartDT,
      manualUseCurrentEnd,
      manualEndDT,
      interval,
      startDate,
      endDate,
      warmupHint,
    ],
  );

  useEffect(() => {
    const timer = window.setTimeout(() => {
      void refreshDatasetMeta();
    }, 200);
    return () => window.clearTimeout(timer);
  }, [refreshDatasetMeta]);

  const datalistTickers = useMemo(() => {
    const map = new Map<string, string>();
    for (const s of cacheStats?.series ?? []) {
      if (!map.has(s.symbol)) {
        map.set(s.symbol, `Cached locally (${s.interval} • ${s.bar_count} bars)`);
      }
    }
    for (const item of STARTER_TICKERS) {
      if (!map.has(item.symbol)) {
        map.set(item.symbol, item.label);
      }
    }
    return Array.from(map.entries());
  }, [cacheStats]);

  const handleStrategySelect = (nextId: string) => {
    setStrategyId(nextId);
    const spec = strategyCatalog.find((s) => s.id === nextId);
    const defaults: Record<string, unknown> = {};
    spec?.params.forEach((p) => {
      defaults[p.name] = p.default;
    });
    setStrategyParams(defaults);
  };

  const closeReplaySocket = useCallback(() => {
    if (wsRef.current) {
      wsRef.current.close();
      wsRef.current = null;
    }
    setReplayPlaying(false);
  }, []);

  const closeManualSocket = useCallback(() => {
    if (manualWsRef.current) {
      manualWsRef.current.close();
      manualWsRef.current = null;
    }
    setManualPlaying(false);
  }, []);

  const handleSwitchWorkspace = (nextMode: WorkspaceMode) => {
    if (nextMode === workspace) return;
    if (nextMode === 'manual') {
      closeReplaySocket();
    } else {
      closeManualSocket();
    }
    setWorkspace(nextMode);
  };

  const sendManualCommand = useCallback((cmd: Record<string, unknown>) => {
    if (manualWsRef.current && manualWsRef.current.readyState === WebSocket.OPEN) {
      manualWsRef.current.send(JSON.stringify(cmd));
      return true;
    }
    return false;
  }, []);

  const handleStartManualSession = () => {
    const cleanSym = symbol.trim().toUpperCase();
    if (!SYMBOL_VALID_RE.test(cleanSym)) {
      setManualSetupError('Enter a valid ticker symbol (e.g. AAPL, BTC-USD, RELIANCE.NS).');
      return;
    }
    const startIso = localInputToUtcIso(manualStartDT);
    if (!startIso) {
      setManualSetupError('Select a valid Start Date & Time in the past.');
      return;
    }
    const startMs = Date.parse(startIso);
    if (startMs >= Date.now()) {
      setManualSetupError('Start Date & Time must be in the past.');
      return;
    }

    let endIso: string | null = null;
    if (!manualUseCurrentEnd) {
      endIso = localInputToUtcIso(manualEndDT);
      if (!endIso) {
        setManualSetupError('Select a valid End Date & Time.');
        return;
      }
      if (Date.parse(endIso) <= startMs) {
        setManualSetupError('End Date & Time must be later than Start Date & Time.');
        return;
      }
    }

    closeManualSocket();
    setManualSetupError(null);
    setManualOrderError(null);
    setManualSummary(null);
    setManualSummaryOpen(false);
    setFocusRange(null);
    setManualStatus('starting');

    const ws = new WebSocket(buildManualTradeWebSocketUrl());
    manualWsRef.current = ws;

    ws.onopen = () => {
      ws.send(
        JSON.stringify({
          action: 'start',
          close_on_stop: manualCloseOnStop,
          payload: {
            symbol: cleanSym,
            interval: manualInterval,
            start: startIso,
            end: endIso,
            adjusted: true,
            refresh: refreshData,
            extra_indicators: extraIndicators,
            auto_warmup: true,
            config: { ...manualConfig, interval: manualInterval },
            market_speed_sec: manualSpeedSec,
            skip_market_gaps: manualSkipGaps,
            auto_play: true,
          },
        }),
      );
    };

    ws.onmessage = (event) => {
      const msg = JSON.parse(event.data) as ManualServerMessage;

      if (msg.type === 'error') {
        setManualPlaying(false);
        setManualStatus((prev) => (prev === 'starting' ? 'idle' : prev));
        setManualSetupError(msg.detail);
        return;
      }

      if (msg.type === 'order_rejected') {
        setManualOrderError(msg.detail);
        return;
      }

      if (msg.type === 'init') {
        manualWarmupRef.current = msg.warmup.length;
        setManualWarmupBars(msg.warmup.length);
        setManualTotal(msg.total_eval_bars);
        setManualSecPerBar(msg.seconds_per_bar);
        setManualCursor(0);
        setManualBars(msg.warmup.map((w) => w.bar));
        setManualEquityCurve([]);
        setManualTrades([]);
        setManualExecutions([]);
        setManualPortfolio(msg.portfolio);
        setManualOpenPosition(null);
        setManualMetrics(msg.metrics);

        const initialInds: IndicatorSeriesOutput[] = msg.indicator_meta.map((m) => {
          const series: Record<string, Array<number | null>> = {};
          m.outputs.forEach((out) => {
            series[out] = msg.warmup.map((w) => w.indicators[m.key]?.[out] ?? null);
          });
          return { key: m.key, id: m.id, pane: m.pane, params: {}, series };
        });
        setManualIndicators(initialInds);
        setManualStatus('running');
        setManualPlaying(true);
        setStatusNote(
          `Manual session active on ${msg.symbol} (${msg.interval}) from ${msg.start} → ${msg.end}.`,
        );
        void refreshDatasetMeta(msg.symbol);
        return;
      }

      if (msg.type === 'tick') {
        setManualCursor(msg.eval_index);
        setManualBars((prev) => [...prev, ...msg.bars]);
        setManualEquityCurve((prev) => [...prev, ...msg.equity_points]);
        setManualPortfolio(msg.portfolio);
        setManualOpenPosition(msg.open_position);
        setManualMetrics(msg.metrics);
        setManualIndicators((prev) =>
          prev.map((ind) => {
            const nextSeries: Record<string, Array<number | null>> = {};
            for (const outName of Object.keys(ind.series)) {
              const incoming = msg.indicators[ind.key]?.[outName] ?? [];
              nextSeries[outName] = [...ind.series[outName], ...incoming];
            }
            return { ...ind, series: nextSeries };
          }),
        );
        return;
      }

      if (msg.type === 'order_filled') {
        setManualOrderError(null);
        setManualExecutions((prev) => [...prev, msg.execution]);
        if (msg.new_trades.length > 0) {
          setManualTrades((prev) => [...prev, ...msg.new_trades]);
        }
        setManualEquityCurve((prev) =>
          prev.length > 0 ? [...prev.slice(0, -1), msg.equity_point] : [msg.equity_point],
        );
        setManualPortfolio(msg.portfolio);
        setManualOpenPosition(msg.open_position);
        setManualMetrics(msg.metrics);
        return;
      }

      if (msg.type === 'indicators_updated') {
        const nextInds: IndicatorSeriesOutput[] = msg.indicator_meta.map((m) => ({
          key: m.key,
          id: m.id,
          pane: m.pane,
          params: {},
          series: msg.indicators[m.key] ?? {},
        }));
        setManualIndicators(nextInds);
        return;
      }

      if (msg.type === 'paused') {
        setManualPlaying(false);
        setManualStatus((prev) => (prev === 'running' ? 'paused' : prev));
        return;
      }

      if (msg.type === 'ended') {
        setManualPlaying(false);
        setManualStatus('ended');
        setManualPortfolio(msg.portfolio);
        setManualMetrics(msg.metrics);
        setManualEquityCurve(msg.equity_curve);
        setManualTrades(msg.trades);
        setManualExecutions(msg.executions);
        setManualOpenPosition(msg.open_position);
        setManualSummary(msg);
        setManualSummaryOpen(true);
        setStatusNote(
          `Manual session ${msg.reason === 'stopped' ? 'stopped' : 'completed'} at ${msg.evaluation_end} • Final Equity: $${msg.portfolio.equity.toFixed(2)} (${msg.metrics.total_return_pct >= 0 ? '+' : ''}${msg.metrics.total_return_pct.toFixed(2)}%).`,
        );
      }
    };

    ws.onerror = () => {
      setManualPlaying(false);
      setManualStatus('idle');
      setManualSetupError('WebSocket connection error during manual trading session.');
    };

    ws.onclose = () => {
      setManualPlaying(false);
      setManualStatus((prev) =>
        prev === 'running' || prev === 'paused' || prev === 'starting' ? 'ended' : prev,
      );
    };
  };

  const handleManualOrder = (side: 'buy' | 'sell', rawQty: string) => {
    if (manualStatus !== 'running' && manualStatus !== 'paused') {
      setManualOrderError('Start an active manual session before submitting buy or sell orders.');
      return;
    }
    const trimmed = rawQty.trim();
    const parsed = Number(trimmed);
    if (!trimmed || !Number.isFinite(parsed) || parsed <= 0) {
      setManualOrderError('Enter a valid positive trade volume greater than 0.');
      return;
    }
    if (!manualConfig.allow_fractional_shares && Math.abs(parsed - Math.round(parsed)) > 1e-6) {
      setManualOrderError('Fractional volumes are disabled. Enter a whole-number quantity.');
      return;
    }
    setManualOrderError(null);
    if (!sendManualCommand({ action: side, quantity: parsed })) {
      setManualOrderError('Trading connection is not open. Start a new session to trade.');
    }
  };

  const handleManualDownloadData = async () => {
    const cleanSym = symbol.trim().toUpperCase();
    if (!SYMBOL_VALID_RE.test(cleanSym)) {
      setManualSetupError('Enter a valid ticker symbol before downloading.');
      return;
    }
    const startIso = localInputToUtcIso(manualStartDT);
    const endIso = manualUseCurrentEnd ? null : localInputToUtcIso(manualEndDT);
    setBusyDownloadSymbol(cleanSym);
    setManualSetupError(null);
    try {
      const res = await downloadDataset({
        symbol: cleanSym,
        interval: manualInterval,
        start: startIso,
        end: endIso,
        adjusted: true,
        warmup_bars: Math.max(warmupHint, 120),
        refresh: refreshData,
        include_metadata: true,
      });
      setDatasetStatus(res.status);
      if (res.ticker) setTickerInfo(res.ticker);
      void refreshDatasetMeta(res.ohlcv.symbol);
      setStatusNote(
        `Downloaded ${res.ohlcv.bar_count} bars for ${res.ohlcv.symbol} (${res.ohlcv.interval}). Ready for Manual Trading.`,
      );
    } catch (err) {
      setManualSetupError(err instanceof Error ? err.message : 'Dataset download failed.');
    } finally {
      setBusyDownloadSymbol(null);
    }
  };

  const executeBacktestWithParams = async (
    overrideParams?: Record<string, unknown>,
    overrideSymbol?: string,
    skipValidityCheck = false,
  ) => {
    if (!skipValidityCheck && formRef.current && !formRef.current.reportValidity()) return;

    const targetSym = (overrideSymbol ?? symbol).trim().toUpperCase();
    closeReplaySocket();
    setLoading(true);
    setErrorMsg(null);
    setFocusRange(null);

    const effectiveParams = overrideParams ?? strategyParams;
    try {
      const res = await runBacktest({
        symbol: targetSym,
        interval,
        start: startDate || null,
        end: endDate || null,
        adjusted: true,
        refresh: refreshData,
        strategy_id: strategyId,
        params: strategyId === 'custom_rules' ? {} : effectiveParams,
        custom_rules: strategyId === 'custom_rules' ? customRules : null,
        extra_indicators: extraIndicators,
        engine,
        auto_warmup: true,
        config: { ...config, interval },
      });

      const extraKeys = new Set(
        extraIndicators.map((e) => (e.alias && e.alias.trim() ? e.alias.trim() : e.id)),
      );
      strategyIndConfigsRef.current = res.indicators
        .filter((i) => !extraKeys.has(i.key))
        .map((i) => ({
          id: i.id,
          params: i.params as Record<string, number | string>,
          alias: i.key,
        }));

      setMode('backtest');
      setBars(res.bars);
      setWarmupBars(res.result.warmup_bars);
      setIndicators(res.indicators);
      setTrades(res.result.trades);
      setOpenPosition(res.result.open_position);
      setEquityCurve(res.result.equity_curve);
      setMetrics(res.result.metrics);
      setStatusNote(
        `Backtest complete: ${res.symbol} (${res.interval}) • ${res.result.evaluation_bars} evaluation bars (${res.result.warmup_bars} warm-up bars) • Engine: ${res.result.engine}`,
      );
      void refreshDatasetMeta(res.symbol);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Backtest failed.');
    } finally {
      setLoading(false);
    }
  };

  const handleDownloadDataset = async (
    overrideSymbol?: string,
    options?: { runAfter?: boolean; keepModalOpen?: boolean },
  ): Promise<boolean> => {
    const targetSym = (overrideSymbol ?? symbol).trim().toUpperCase();
    if (!SYMBOL_VALID_RE.test(targetSym)) {
      if (formRef.current) formRef.current.reportValidity();
      setErrorMsg('Enter a valid ticker symbol before downloading (e.g. AAPL, TSLA, BTC-USD, RELIANCE.NS).');
      return false;
    }
    if (overrideSymbol) {
      setSymbol(targetSym);
    }

    closeReplaySocket();
    setBusyDownloadSymbol(targetSym);
    setErrorMsg(null);
    setFocusRange(null);

    try {
      const res = await downloadDataset({
        symbol: targetSym,
        interval,
        start: startDate || null,
        end: endDate || null,
        adjusted: true,
        warmup_bars: Math.max(warmupHint, 120),
        refresh: refreshData,
        include_metadata: true,
      });

      setDatasetStatus(res.status);
      if (res.ticker) setTickerInfo(res.ticker);
      void refreshDatasetMeta(res.ohlcv.symbol);

      if (res.ohlcv.warning && res.ohlcv.bar_count === 0) {
        setErrorMsg(res.ohlcv.warning);
        return false;
      }

      if (options?.runAfter) {
        if (!options.keepModalOpen) setExplorerOpen(false);
        await executeBacktestWithParams(undefined, res.ohlcv.symbol, true);
        return true;
      }

      strategyIndConfigsRef.current = [];
      setMode('backtest');
      setBars(res.ohlcv.bars);
      setWarmupBars(res.ohlcv.warmup_bars);
      setIndicators([]);
      setTrades([]);
      setOpenPosition(null);
      setEquityCurve([]);
      setMetrics(null);
      setStatusNote(
        `Downloaded ${res.ohlcv.bar_count} bars (${res.ohlcv.start} -> ${res.ohlcv.end}) for ${res.ohlcv.symbol} (${res.ohlcv.interval}) from yfinance. Ready to simulate ${activeStrategySpec?.name ?? strategyId}.`,
      );
      if (!options?.keepModalOpen) setExplorerOpen(false);
      return true;
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Dataset download failed.');
      return false;
    } finally {
      setBusyDownloadSymbol(null);
    }
  };

  const handleRunBacktest = async (e?: React.FormEvent) => {
    e?.preventDefault();
    await executeBacktestWithParams();
  };

  const handleApplySweepParams = (nextParams: Record<string, unknown>) => {
    setStrategyParams(nextParams);
    setActiveTab('metrics');
    void executeBacktestWithParams(nextParams);
  };

  const handleStartReplay = () => {
    if (formRef.current && !formRef.current.reportValidity()) return;

    closeReplaySocket();
    setLoading(true);
    setErrorMsg(null);
    setFocusRange(null);
    setMode('replay');

    const ws = new WebSocket(buildReplayWebSocketUrl());
    wsRef.current = ws;

    ws.onopen = () => {
      ws.send(
        JSON.stringify({
          action: 'start',
          payload: {
            symbol: symbol.trim().toUpperCase(),
            interval,
            start: startDate || null,
            end: endDate || null,
            adjusted: true,
            refresh: refreshData,
            strategy_id: strategyId,
            params: strategyId === 'custom_rules' ? {} : strategyParams,
            custom_rules: strategyId === 'custom_rules' ? customRules : null,
            extra_indicators: extraIndicators,
            auto_warmup: true,
            config: { ...config, interval },
            speed_ms: speedMs,
            auto_play: true,
          },
        }),
      );
    };

    ws.onmessage = (event) => {
      const msg = JSON.parse(event.data) as ReplayServerMessage;
      if (msg.type === 'error') {
        setLoading(false);
        setReplayPlaying(false);
        setErrorMsg(msg.detail);
        return;
      }

      if (msg.type === 'init') {
        setLoading(false);
        replayMetaRef.current = msg.indicator_meta;
        warmupCountRef.current = msg.warmup.length;
        setWarmupBars(msg.warmup.length);
        setReplayTotal(msg.total_eval_bars);
        setReplayCursor(0);
        setReplayPlaying(true);

        setBars(msg.warmup.map((w) => w.bar));
        setTrades([]);
        setOpenPosition(null);
        setEquityCurve([]);
        setMetrics(null);

        const initialInds: IndicatorSeriesOutput[] = msg.indicator_meta.map((m) => {
          const series: Record<string, Array<number | null>> = {};
          m.outputs.forEach((out) => {
            series[out] = msg.warmup.map((w) => w.indicators[m.key]?.[out] ?? null);
          });
          return { key: m.key, id: m.id, pane: m.pane, params: {}, series };
        });
        setIndicators(initialInds);
        setStatusNote(
          `Live Replay initialized for ${msg.symbol} (${msg.interval}): streaming ${msg.total_eval_bars} bars.`,
        );
        void refreshDatasetMeta(msg.symbol);
        return;
      }

      if (msg.type === 'tick') {
        setReplayCursor(msg.eval_index + 1);
        setBars((prev) => [...prev, msg.bar]);
        setEquityCurve((prev) => [...prev, msg.equity_point]);
        if (msg.new_trades.length > 0) {
          setTrades((prev) => [...prev, ...msg.new_trades]);
        }
        setOpenPosition(msg.open_position);
        setMetrics(msg.metrics);
        setIndicators((prev) =>
          prev.map((ind) => {
            const nextSeries: Record<string, Array<number | null>> = {};
            for (const outName of Object.keys(ind.series)) {
              const val = msg.indicators[ind.key]?.[outName] ?? null;
              nextSeries[outName] = [...ind.series[outName], val];
            }
            return { ...ind, series: nextSeries };
          }),
        );
        return;
      }

      if (msg.type === 'snapshot') {
        setReplayCursor(msg.eval_index);
        setReplayPlaying(false);
        setBars((prev) => {
          const warmupOnly = prev.slice(0, warmupCountRef.current);
          return [...warmupOnly, ...msg.bars];
        });
        setTrades(msg.trades);
        setOpenPosition(msg.open_position);
        setEquityCurve(msg.equity_curve);
        setMetrics(msg.metrics);
        setIndicators((prev) =>
          prev.map((ind) => {
            const nextSeries: Record<string, Array<number | null>> = {};
            for (const outName of Object.keys(ind.series)) {
              const warmupSlice = ind.series[outName].slice(0, warmupCountRef.current);
              const evalSlice = msg.indicators[ind.key]?.[outName] ?? [];
              nextSeries[outName] = [...warmupSlice, ...evalSlice];
            }
            return { ...ind, series: nextSeries };
          }),
        );
        return;
      }

      if (msg.type === 'paused') {
        setReplayPlaying(false);
        return;
      }

      if (msg.type === 'complete') {
        setReplayPlaying(false);
        setMetrics(msg.metrics);
        setOpenPosition(msg.open_position);
        setStatusNote(`Live Replay completed (${msg.total_eval_bars} bars evaluated).`);
      }
    };

    ws.onerror = () => {
      setLoading(false);
      setReplayPlaying(false);
      setErrorMsg('WebSocket replay connection error.');
    };

    ws.onclose = () => {
      setLoading(false);
      setReplayPlaying(false);
    };
  };

  const sendReplayCommand = (cmd: Record<string, unknown>) => {
    if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify(cmd));
    }
  };

  const handleSelectTrade = (trade: TradeRecord) => {
    const padSeconds = selectedIntervalSpec ? selectedIntervalSpec.seconds_per_bar * 6 : 86400 * 6;
    const isIntraday = trade.entry_time.includes('T');
    if (isIntraday) {
      setFocusRange({
        from: (trade.entry_timestamp - padSeconds) as UTCTimestamp,
        to: (trade.exit_timestamp + padSeconds) as UTCTimestamp,
      });
    } else {
      const fromD = new Date((trade.entry_timestamp - padSeconds) * 1000).toISOString().slice(0, 10);
      const toD = new Date((trade.exit_timestamp + padSeconds) * 1000).toISOString().slice(0, 10);
      setFocusRange({
        from: fromD as Time,
        to: toD as Time,
      });
    }
  };

  const handleVerifyTicker = async () => {
    setErrorMsg(null);
    try {
      const meta = await fetchTickerMetadata(symbol);
      setTickerInfo(meta);
      setStatusNote(
        `Verified ${meta.symbol}: ${meta.name ?? 'Instrument'} (${meta.exchange ?? 'Market'}, ${meta.currency ?? ''})${meta.regular_market_price ? ` • Last $${meta.regular_market_price.toFixed(2)}` : ''}`,
      );
      void refreshDatasetMeta(meta.symbol);
    } catch (err) {
      setTickerInfo(null);
      setErrorMsg(err instanceof Error ? err.message : 'Ticker lookup failed.');
    }
  };

  const handleClearCache = async (symOverride?: string) => {
    const targetSym = (symOverride ?? symbol).trim().toUpperCase();
    setErrorMsg(null);
    try {
      const res = await clearMarketCache(targetSym);
      setStatusNote(`Cleared ${res.deleted_bars} cached bars for ${targetSym}.`);
      await refreshDatasetMeta(targetSym);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Cache clear failed.');
    }
  };

  const groupedStrategies = useMemo(() => {
    const order: Array<[StrategySpec['category'], string]> = [
      ['trend', 'Trend Strategies'],
      ['momentum', 'Momentum Strategies'],
      ['mean_reversion', 'Mean Reversion Strategies'],
      ['volatility', 'Volatility & Breakout'],
      ['custom', 'Custom Builder & Plugins'],
    ];
    return order
      .map(([cat, label]) => ({
        category: cat,
        label,
        items: strategyCatalog.filter((s) => s.category === cat),
      }))
      .filter((g) => g.items.length > 0);
  }, [strategyCatalog]);

  const groupedIndicators = useMemo(() => {
    const order: Array<[IndicatorSpec['category'], string]> = [
      ['trend', 'Trend'],
      ['momentum', 'Momentum & Oscillators'],
      ['volatility', 'Volatility & Channels'],
      ['volume', 'Volume & Money Flow'],
    ];
    return order
      .map(([cat, label]) => ({
        category: cat,
        label,
        items: indicatorCatalog.filter((ind) => ind.category === cat),
      }))
      .filter((g) => g.items.length > 0);
  }, [indicatorCatalog]);

  const syncChartIndicators = useCallback(
    async (nextExtra: IndicatorConfig[], fetchIfEmpty = true) => {
      if (workspace === 'manual') {
        if (manualStatus === 'running' || manualStatus === 'paused') {
          sendManualCommand({
            action: 'update_indicators',
            extra_indicators: nextExtra,
          });
        }
        return;
      }
      if (mode === 'replay') return;
      const targetSym = symbol.trim().toUpperCase();
      if (!SYMBOL_VALID_RE.test(targetSym)) return;
      if (!fetchIfEmpty && bars.length === 0) return;

      const merged = [...strategyIndConfigsRef.current, ...nextExtra];
      setErrorMsg(null);
      try {
        const res = await computeIndicatorsForChart({
          symbol: targetSym,
          interval,
          start: startDate || null,
          end: endDate || null,
          adjusted: true,
          warmup_bars: Math.max(warmupHint, 120),
          refresh: false,
          indicators: merged,
        });
        setBars(res.bars);
        setWarmupBars(res.warmup_bars);
        setIndicators(res.indicators);
        void refreshDatasetMeta(res.symbol);
        if (!metrics) {
          setMode('backtest');
          setStatusNote(
            `Plotting ${res.indicators.length} chart indicator(s) on ${res.symbol} (${res.interval}). Run Backtest or Live Replay to evaluate strategies.`,
          );
        }
      } catch (err) {
        setErrorMsg(err instanceof Error ? err.message : 'Failed to compute chart indicators.');
      }
    },
    [
      workspace,
      manualStatus,
      sendManualCommand,
      mode,
      symbol,
      interval,
      startDate,
      endDate,
      warmupHint,
      bars.length,
      metrics,
      refreshDatasetMeta,
    ],
  );

  const handleAddIndicatorConfig = (nextCfg: IndicatorConfig) => {
    const nextList = [...extraIndicators, nextCfg];
    setExtraIndicators(nextList);
    void syncChartIndicators(nextList, true);
  };

  const handleAddExtraIndicator = () => {
    const spec = indicatorCatalog.find((s) => s.id === newExtraIndId);
    if (!spec) return;
    const defaults: Record<string, number | string> = {};
    spec.params.forEach((p) => {
      defaults[p.name] = p.default;
    });
    const alias = `${spec.id}_extra_${extraIndicators.length + 1}`;
    handleAddIndicatorConfig({ id: spec.id, params: defaults, alias });
  };

  const handleRemoveExtraIndicator = (idx: number) => {
    const nextList = extraIndicators.filter((_, i) => i !== idx);
    setExtraIndicators(nextList);
    void syncChartIndicators(nextList, false);
  };

  const handleTabKeyDown = (e: React.KeyboardEvent, idx: number) => {
    const order: TabId[] = ['metrics', 'equity', 'trades', 'compare', 'sweep'];
    let nextIdx: number | null = null;
    if (e.key === 'ArrowRight') nextIdx = (idx + 1) % order.length;
    else if (e.key === 'ArrowLeft') nextIdx = (idx - 1 + order.length) % order.length;
    else if (e.key === 'Home') nextIdx = 0;
    else if (e.key === 'End') nextIdx = order.length - 1;

    if (nextIdx !== null) {
      e.preventDefault();
      const targetId = order[nextIdx];
      setActiveTab(targetId);
      tabRefs.current[targetId]?.focus();
    }
  };

  return (
    <div className="app-shell">
      <div ref={announcerRef} aria-live="polite" className="visually-hidden" />

      <header className="top-header">
        <div className="brand-block">
          <h1 className="brand-title">Quant Trading Simulator</h1>
          <span className="phase-badge">yfinance</span>
          <div className="mode-switcher" role="group" aria-label="Simulator Workspace Mode">
            <button
              type="button"
              className="mode-tab"
              aria-pressed={workspace === 'strategy'}
              onClick={() => handleSwitchWorkspace('strategy')}
            >
              Strategy Backtest
            </button>
            <button
              type="button"
              className="mode-tab"
              aria-pressed={workspace === 'manual'}
              onClick={() => handleSwitchWorkspace('manual')}
            >
              Manual Trading
            </button>
          </div>
        </div>

        {workspace === 'strategy' ? (
          <form ref={formRef} className="market-form" onSubmit={handleRunBacktest}>
            <div className="field" style={{ inlineSize: '158px' }}>
              <label htmlFor="symbol-input">Ticker</label>
              <div className="ticker-input-group">
                <input
                  id="symbol-input"
                  name="symbol"
                  type="text"
                  list="popular-tickers"
                  required
                  pattern="[A-Za-z0-9.=^-]{1,20}"
                  autoCorrect="off"
                  spellCheck={false}
                  value={symbol}
                  data-error="symbol-error"
                  onChange={(e) => {
                    setSymbol(e.target.value.toUpperCase());
                    setTickerInfo(null);
                  }}
                  placeholder="AAPL"
                />
                <button
                  type="button"
                  className="btn btn-ticker-browse"
                  title="Browse & search all Yahoo Finance tickers and local datasets"
                  onClick={() => setExplorerOpen(true)}
                >
                  All…
                </button>
              </div>
              <datalist id="popular-tickers">
                {datalistTickers.map(([sym, label]) => (
                  <option key={sym} value={sym}>
                    {label}
                  </option>
                ))}
              </datalist>
              <span id="symbol-error" className="error-msg">
                Error: Enter a valid ticker (e.g. AAPL, BTC-USD, RELIANCE.NS).
              </span>
            </div>

            <div className="field" style={{ inlineSize: '132px' }}>
              <label htmlFor="interval-select">Interval</label>
              <select
                id="interval-select"
                value={interval}
                onChange={(e) => setInterval(e.target.value)}
              >
                {(intervals.length > 0
                  ? intervals
                  : [{ interval: '1d', label: '1 Day' } as IntervalSpec]
                ).map((item) => (
                  <option key={item.interval} value={item.interval}>
                    {item.label} ({item.interval})
                  </option>
                ))}
              </select>
            </div>

            <div className="field" style={{ inlineSize: '136px' }}>
              <label htmlFor="start-input">Start Date</label>
              <input
                id="start-input"
                type="date"
                required
                value={startDate}
                data-error="start-error"
                onChange={(e) => setStartDate(e.target.value)}
              />
              <span id="start-error" className="error-msg">
                Error: Select a valid start date.
              </span>
            </div>

            <div className="field" style={{ inlineSize: '136px' }}>
              <label htmlFor="end-input">End Date</label>
              <input
                id="end-input"
                type="date"
                required
                value={endDate}
                data-error="end-error"
                onChange={(e) => setEndDate(e.target.value)}
              />
              <span id="end-error" className="error-msg">
                Error: Select a valid end date.
              </span>
            </div>

            <div className="header-actions-wrap">
              <span className="field-spacer" aria-hidden="true">
                &nbsp;
              </span>
              <div className="header-actions">
                <button
                  type="button"
                  className={`btn ${
                    datasetStatus && !datasetStatus.window_cached ? 'btn-download-needed' : ''
                  }`}
                  title="Download OHLCV dataset from yfinance into local cache"
                  onClick={() => void handleDownloadDataset()}
                  disabled={loading || busyDownloadSymbol !== null}
                >
                  {busyDownloadSymbol !== null ? 'Downloading…' : 'Download Data'}
                </button>
                <button
                  type="submit"
                  className="btn btn-primary"
                  disabled={loading || busyDownloadSymbol !== null}
                >
                  {loading && mode !== 'replay' ? 'Running…' : 'Run Backtest'}
                </button>
                <button
                  type="button"
                  className="btn btn-secondary"
                  disabled={loading || busyDownloadSymbol !== null}
                  onClick={handleStartReplay}
                >
                  Live Replay
                </button>
                <select
                  aria-label="Color theme"
                  className="theme-select"
                  value={themeMode}
                  onChange={(e) => setThemeMode(e.target.value as ThemeMode)}
                >
                  <option value="system">Theme: Auto</option>
                  <option value="dark">Theme: Dark</option>
                  <option value="light">Theme: Light</option>
                </select>
              </div>
            </div>
          </form>
        ) : (
          <div className="header-actions-wrap">
            <div className="header-actions">
              <span className="muted-caption">
                Manual Paper Trading Mode • Fixed Portfolio:{' '}
                <strong className="mono-stat">
                  ${manualConfig.initial_capital.toLocaleString()}
                </strong>
              </span>
              <select
                aria-label="Color theme"
                className="theme-select"
                value={themeMode}
                onChange={(e) => setThemeMode(e.target.value as ThemeMode)}
              >
                <option value="system">Theme: Auto</option>
                <option value="dark">Theme: Dark</option>
                <option value="light">Theme: Light</option>
              </select>
            </div>
          </div>
        )}
      </header>

      <aside className="sidebar scroller" aria-label="Strategy and Execution Controls">
        {workspace === 'manual' ? (
          <>
            <ManualSessionSetup
              symbol={symbol}
              interval={manualInterval}
              intervals={intervals}
              startDateTime={manualStartDT}
              endDateTime={manualEndDT}
              useCurrentEnd={manualUseCurrentEnd}
              config={manualConfig}
              sessionStatus={manualStatus}
              setupError={manualSetupError}
              busyDownload={busyDownloadSymbol !== null}
              datasetStatus={datasetStatus}
              onSymbolChange={(next) => {
                setSymbol(next);
                setTickerInfo(null);
                setManualSetupError(null);
              }}
              onOpenExplorer={() => setExplorerOpen(true)}
              onIntervalChange={(next) => {
                setManualInterval(next);
                setManualConfig((prev) => ({ ...prev, interval: next }));
                setManualSetupError(null);
              }}
              onStartDateTimeChange={(next) => {
                setManualStartDT(next);
                setManualSetupError(null);
              }}
              onEndDateTimeChange={(next) => {
                setManualEndDT(next);
                setManualSetupError(null);
              }}
              onUseCurrentEndChange={(next) => {
                setManualUseCurrentEnd(next);
                setManualSetupError(null);
              }}
              onConfigChange={setManualConfig}
              onStartSession={handleStartManualSession}
              onDownloadData={() => void handleManualDownloadData()}
            />

            <ManualOrderTicket
              symbol={symbol}
              portfolio={manualPortfolio}
              config={manualConfig}
              currentBar={manualBars.length > manualWarmupBars ? manualBars[manualBars.length - 1] : null}
              prevBar={manualBars.length > manualWarmupBars + 1 ? manualBars[manualBars.length - 2] : null}
              sessionActive={manualStatus === 'running' || manualStatus === 'paused'}
              orderError={manualOrderError}
              onClearError={() => setManualOrderError(null)}
              onBuy={(qty) => handleManualOrder('buy', qty)}
              onSell={(qty) => handleManualOrder('sell', qty)}
              onClosePosition={() => {
                setManualOrderError(null);
                if (!sendManualCommand({ action: 'close_position' })) {
                  setManualOrderError('Start an active manual session before closing a position.');
                }
              }}
            />

            <ManualLiveSidebarPanel
              symbol={symbol.trim().toUpperCase()}
              portfolio={manualPortfolio}
              metrics={manualMetrics}
              openPosition={manualOpenPosition}
              initialCapital={manualConfig.initial_capital}
            />

            <section className="studio-card">
              <div className="studio-card-head">
                <h2>Chart Indicators ({indicatorCatalog.length})</h2>
                <button
                  type="button"
                  className="btn btn-compact btn-secondary"
                  onClick={() => setIndicatorBrowserOpen(true)}
                >
                  Browse All
                </button>
              </div>
              <div className="indicator-picker-row">
                <div className="field">
                  <label htmlFor="manual-extra-indicator-select">Overlay / Oscillator</label>
                  <select
                    id="manual-extra-indicator-select"
                    value={newExtraIndId}
                    onChange={(e) => setNewExtraIndId(e.target.value)}
                  >
                    {groupedIndicators.map((group) => (
                      <optgroup key={group.category} label={group.label}>
                        {group.items.map((ind) => (
                          <option key={ind.id} value={ind.id}>
                            {ind.name} ({ind.pane})
                          </option>
                        ))}
                      </optgroup>
                    ))}
                  </select>
                </div>
                <button type="button" className="btn btn-secondary" onClick={handleAddExtraIndicator}>
                  + Add
                </button>
              </div>
              <div className="indicator-pill-list">
                {extraIndicators.map((ind, idx) => (
                  <span key={`${ind.alias ?? ind.id}-${idx}`} className="indicator-chip">
                    <span>
                      {ind.id.toUpperCase()}
                      {Object.keys(ind.params).length > 0
                        ? `(${Object.values(ind.params).join(',')})`
                        : ''}
                    </span>
                    <button
                      type="button"
                      aria-label={`Remove ${ind.id}`}
                      onClick={() => handleRemoveExtraIndicator(idx)}
                    >
                      ×
                    </button>
                  </span>
                ))}
              </div>
            </section>
          </>
        ) : (
          <>
            <section className="studio-card">
          <h2>Strategy</h2>
          <div className="field">
            <label htmlFor="strategy-select">
              Strategy Preset / Builder ({strategyCatalog.length})
            </label>
            <select
              id="strategy-select"
              value={strategyId}
              onChange={(e) => handleStrategySelect(e.target.value)}
            >
              {groupedStrategies.map((group) => (
                <optgroup key={group.category} label={group.label}>
                  {group.items.map((s) => (
                    <option key={s.id} value={s.id}>
                      {s.name}
                    </option>
                  ))}
                </optgroup>
              ))}
            </select>
          </div>

          {activeStrategySpec && (
            <p style={{ margin: 0, fontSize: '0.78rem', color: 'var(--text-muted)' }}>
              {activeStrategySpec.description}
            </p>
          )}

          {strategyId === 'custom_rules' ? (
            <RuleBuilder
              value={customRules}
              indicatorCatalog={indicatorCatalog}
              onChange={setCustomRules}
            />
          ) : (
            <div style={{ display: 'flex', flexDirection: 'column', gap: '0.5rem' }}>
              {activeStrategySpec?.params.map((p) => (
                <div key={p.name} className="field">
                  {p.param_type === 'bool' ? (
                    <label className="checkbox-row">
                      <input
                        type="checkbox"
                        checked={Boolean(strategyParams[p.name] ?? p.default)}
                        onChange={(e) =>
                          setStrategyParams((prev) => ({
                            ...prev,
                            [p.name]: e.target.checked,
                          }))
                        }
                      />
                      <span>{p.label}</span>
                    </label>
                  ) : p.options ? (
                    <>
                      <label htmlFor={`param-${p.name}`}>{p.label}</label>
                      <select
                        id={`param-${p.name}`}
                        value={String(strategyParams[p.name] ?? p.default)}
                        onChange={(e) =>
                          setStrategyParams((prev) => ({
                            ...prev,
                            [p.name]: e.target.value,
                          }))
                        }
                      >
                        {p.options.map((opt) => (
                          <option key={opt} value={opt}>
                            {opt.toUpperCase()}
                          </option>
                        ))}
                      </select>
                    </>
                  ) : (
                    <>
                      <label htmlFor={`param-${p.name}`}>{p.label}</label>
                      <input
                        id={`param-${p.name}`}
                        type="number"
                        min={p.min_value ?? undefined}
                        max={p.max_value ?? undefined}
                        step={p.step ?? (p.param_type === 'int' ? 1 : 0.1)}
                        value={Number(strategyParams[p.name] ?? p.default)}
                        onChange={(e) =>
                          setStrategyParams((prev) => ({
                            ...prev,
                            [p.name]:
                              p.param_type === 'int'
                                ? parseInt(e.target.value || '0', 10)
                                : parseFloat(e.target.value || '0'),
                          }))
                        }
                      />
                    </>
                  )}
                </div>
              ))}
            </div>
          )}
        </section>

        <section className="studio-card">
          <div className="studio-card-head">
            <h2>Chart Indicators ({indicatorCatalog.length})</h2>
            <div className="row-actions">
              <button
                type="button"
                className="btn btn-compact"
                onClick={() => void syncChartIndicators(extraIndicators, true)}
                disabled={loading}
                title="Plot selected indicators directly onto the price chart"
              >
                Plot
              </button>
              <button
                type="button"
                className="btn btn-compact btn-secondary"
                onClick={() => setIndicatorBrowserOpen(true)}
              >
                Browse All
              </button>
            </div>
          </div>
          <div className="indicator-picker-row">
            <div className="field">
              <label htmlFor="extra-indicator-select">Overlay / Oscillator</label>
              <select
                id="extra-indicator-select"
                value={newExtraIndId}
                onChange={(e) => setNewExtraIndId(e.target.value)}
              >
                {groupedIndicators.map((group) => (
                  <optgroup key={group.category} label={group.label}>
                    {group.items.map((ind) => (
                      <option key={ind.id} value={ind.id}>
                        {ind.name} ({ind.pane})
                      </option>
                    ))}
                  </optgroup>
                ))}
              </select>
            </div>
            <button type="button" className="btn btn-secondary" onClick={handleAddExtraIndicator}>
              + Add
            </button>
          </div>
          <div className="indicator-pill-list">
            {extraIndicators.map((ind, idx) => (
              <span key={`${ind.alias ?? ind.id}-${idx}`} className="indicator-chip">
                <span>
                  {ind.id.toUpperCase()}
                  {Object.keys(ind.params).length > 0
                    ? `(${Object.values(ind.params).join(',')})`
                    : ''}
                </span>
                <button
                  type="button"
                  aria-label={`Remove ${ind.id}`}
                  onClick={() => handleRemoveExtraIndicator(idx)}
                >
                  ×
                </button>
              </span>
            ))}
          </div>
        </section>

        <section className="studio-card">
          <h2>Engine &amp; Risk Rules</h2>
          <div className="grid-2">
            <div className="field">
              <label htmlFor="engine-select">Engine</label>
              <select
                id="engine-select"
                value={engine}
                onChange={(e) =>
                  setEngine(e.target.value as 'event_driven' | 'vectorized')
                }
              >
                <option value="event_driven">Event-Driven</option>
                <option value="vectorized">Vectorized</option>
              </select>
            </div>
            <div className="field">
              <label htmlFor="capital-input">Capital ($)</label>
              <input
                id="capital-input"
                type="number"
                min={100}
                step={100}
                value={config.initial_capital}
                onChange={(e) =>
                  setConfig((prev) => ({
                    ...prev,
                    initial_capital: Number(e.target.value) || 10000,
                  }))
                }
              />
            </div>
            <div className="field">
              <label htmlFor="comm-input">Comm (bps)</label>
              <input
                id="comm-input"
                type="number"
                min={0}
                step={1}
                value={config.commission_bps}
                onChange={(e) =>
                  setConfig((prev) => ({
                    ...prev,
                    commission_bps: Number(e.target.value) || 0,
                  }))
                }
              />
            </div>
            <div className="field">
              <label htmlFor="slip-input">Slippage (bps)</label>
              <input
                id="slip-input"
                type="number"
                min={0}
                step={1}
                value={config.slippage_bps}
                onChange={(e) =>
                  setConfig((prev) => ({
                    ...prev,
                    slippage_bps: Number(e.target.value) || 0,
                  }))
                }
              />
            </div>
            <div className="field">
              <label htmlFor="sl-input">Stop Loss (%)</label>
              <input
                id="sl-input"
                type="number"
                min={0}
                max={99}
                step={0.5}
                placeholder="Off"
                value={config.stop_loss_pct !== null ? config.stop_loss_pct * 100 : ''}
                onChange={(e) =>
                  setConfig((prev) => ({
                    ...prev,
                    stop_loss_pct:
                      e.target.value === '' ? null : Number(e.target.value) / 100,
                  }))
                }
              />
            </div>
            <div className="field">
              <label htmlFor="tp-input">Take Profit (%)</label>
              <input
                id="tp-input"
                type="number"
                min={0}
                step={0.5}
                placeholder="Off"
                value={config.take_profit_pct !== null ? config.take_profit_pct * 100 : ''}
                onChange={(e) =>
                  setConfig((prev) => ({
                    ...prev,
                    take_profit_pct:
                      e.target.value === '' ? null : Number(e.target.value) / 100,
                  }))
                }
              />
            </div>
            <div className="field">
              <label htmlFor="tsl-input">Trailing Stop (%)</label>
              <input
                id="tsl-input"
                type="number"
                min={0}
                max={99}
                step={0.5}
                placeholder="Off"
                value={config.trailing_stop_pct !== null ? config.trailing_stop_pct * 100 : ''}
                onChange={(e) =>
                  setConfig((prev) => ({
                    ...prev,
                    trailing_stop_pct:
                      e.target.value === '' ? null : Number(e.target.value) / 100,
                  }))
                }
              />
            </div>
            <div className="field">
              <label htmlFor="exec-timing">Execution</label>
              <select
                id="exec-timing"
                value={config.execution_timing}
                onChange={(e) =>
                  setConfig((prev) => ({
                    ...prev,
                    execution_timing: e.target.value as 'next_open' | 'same_close',
                  }))
                }
              >
                <option value="next_open">Next Bar Open</option>
                <option value="same_close">Same Bar Close</option>
              </select>
            </div>
            <div className="field">
              <label htmlFor="sizing-mode">Position Sizing</label>
              <select
                id="sizing-mode"
                value={config.position_sizing}
                onChange={(e) =>
                  setConfig((prev) => ({
                    ...prev,
                    position_sizing: e.target.value as BacktestConfig['position_sizing'],
                  }))
                }
              >
                <option value="percent_equity">% Equity (0–1)</option>
                <option value="fixed_cash">Fixed Cash ($)</option>
                <option value="fixed_shares">Fixed Shares</option>
                <option value="atr_risk">ATR Risk Fraction</option>
              </select>
            </div>
            <div className="field">
              <label htmlFor="sizing-val">Size Value</label>
              <input
                id="sizing-val"
                type="number"
                min={0.01}
                step={config.position_sizing === 'percent_equity' ? 0.1 : 1}
                value={config.position_size_value}
                onChange={(e) =>
                  setConfig((prev) => ({
                    ...prev,
                    position_size_value: Math.max(0.01, Number(e.target.value) || 1),
                  }))
                }
              />
            </div>
          </div>

          <div className="checkbox-row">
            <input
              id="allow-short-chk"
              type="checkbox"
              checked={config.allow_short}
              onChange={(e) =>
                setConfig((prev) => ({ ...prev, allow_short: e.target.checked }))
              }
            />
            <label htmlFor="allow-short-chk">Allow Short Selling</label>
          </div>

          <div className="checkbox-row">
            <input
              id="frac-shares-chk"
              type="checkbox"
              checked={config.allow_fractional_shares}
              onChange={(e) =>
                setConfig((prev) => ({
                  ...prev,
                  allow_fractional_shares: e.target.checked,
                }))
              }
            />
            <label htmlFor="frac-shares-chk">Allow Fractional Shares</label>
          </div>
        </section>

        <section className="studio-card">
          <h2>Market Dataset &amp; Cache</h2>
          <div className="dataset-status-box">
            <div className="dataset-status-row">
              <strong>{symbol.trim().toUpperCase() || '—'}</strong>
              <span
                className={`cache-pill ${
                  datasetStatus?.window_cached
                    ? 'cached'
                    : datasetStatus?.has_local_bars
                      ? 'partial'
                      : 'missing'
                }`}
              >
                {datasetStatus?.window_cached
                  ? `Downloaded (${datasetStatus.local_bar_count} bars)`
                  : datasetStatus?.has_local_bars
                    ? `Partial Cache (${datasetStatus.local_bar_count} bars)`
                    : 'Not Downloaded Locally'}
              </span>
            </div>
            {datasetStatus?.local_earliest_time && datasetStatus.local_latest_time && (
              <div className="muted-caption">
                Local {datasetStatus.interval}: {datasetStatus.local_earliest_time} →{' '}
                {datasetStatus.local_latest_time}
              </div>
            )}
          </div>

          <div className="dataset-btn-grid">
            <button
              type="button"
              className="btn"
              onClick={() => setExplorerOpen(true)}
            >
              Browse All Tickers
            </button>
            <button
              type="button"
              className="btn"
              onClick={() => void handleDownloadDataset()}
              disabled={loading || busyDownloadSymbol !== null}
            >
              {busyDownloadSymbol ? 'Downloading…' : 'Download Dataset'}
            </button>
            <button
              type="button"
              className="btn btn-primary"
              onClick={() => void handleDownloadDataset(undefined, { runAfter: true })}
              disabled={loading || busyDownloadSymbol !== null}
            >
              Download &amp; Run
            </button>
            <button
              type="button"
              className="btn"
              onClick={handleVerifyTicker}
              disabled={loading || busyDownloadSymbol !== null}
            >
              Verify Ticker
            </button>
          </div>

          <div className="checkbox-row">
            <input
              id="refresh-data-chk"
              type="checkbox"
              checked={refreshData}
              onChange={(e) => setRefreshData(e.target.checked)}
            />
            <label htmlFor="refresh-data-chk">Bypass Cache (Force Refresh)</label>
          </div>

          <button type="button" className="btn" onClick={() => void handleClearCache()}>
            Clear Cached Data ({symbol.trim().toUpperCase()})
          </button>
        </section>
          </>
        )}
      </aside>

      <main className="main-workspace">
        {workspace === 'manual' ? (
          <>
            <div className="status-banner">
              <span>{statusNote}</span>
              {manualPortfolio && (
                <span className="phase-badge mono-stat">
                  Equity: ${manualPortfolio.equity.toFixed(2)} • Cash: $
                  {manualPortfolio.cash.toFixed(2)}
                </span>
              )}
              {manualSummary && (
                <div style={{ display: 'flex', gap: '0.4rem', marginInlineStart: 'auto' }}>
                  <button
                    type="button"
                    className="btn"
                    onClick={() =>
                      downloadTradesCsv(symbol, 'manual_trading', manualTrades)
                    }
                  >
                    Export CSV
                  </button>
                  <button
                    type="button"
                    className="btn"
                    onClick={() =>
                      downloadReportJson({
                        symbol: symbol.trim().toUpperCase(),
                        interval: manualInterval,
                        strategy_id: 'manual_trading',
                        params: {
                          reason: manualSummary.reason,
                          executions_count: manualExecutions.length,
                        },
                        config: {
                          ...manualConfig,
                          position_sizing: 'fixed_shares',
                          position_size_value: 1,
                          stop_loss_pct: null,
                          take_profit_pct: null,
                          trailing_stop_pct: null,
                          execution_timing: 'same_close',
                          warmup_bars: manualWarmupBars,
                          atr_period: 14,
                        },
                        metrics: manualSummary.metrics,
                        trades: manualTrades,
                        bars: manualBars,
                      })
                    }
                  >
                    Export JSON
                  </button>
                </div>
              )}
            </div>

            <ManualControlBar
              sessionStatus={manualStatus}
              playing={manualPlaying}
              evalCursor={manualCursor}
              totalBars={manualTotal}
              currentBar={
                manualBars.length > manualWarmupBars
                  ? manualBars[manualBars.length - 1]
                  : null
              }
              secondsPerBar={manualSecPerBar}
              marketSpeedSec={manualSpeedSec}
              skipMarketGaps={manualSkipGaps}
              closeOnStop={manualCloseOnStop}
              onPlay={() => {
                setManualPlaying(true);
                setManualStatus('running');
                sendManualCommand({ action: 'play' });
              }}
              onPause={() => {
                sendManualCommand({ action: 'pause' });
              }}
              onStep={(count) => {
                setManualPlaying(false);
                setManualStatus('paused');
                sendManualCommand({ action: 'step', count });
              }}
              onSpeedChange={(nextSpeed) => {
                setManualSpeedSec(nextSpeed);
                sendManualCommand({
                  action: 'set_speed',
                  market_speed_sec: nextSpeed,
                  skip_market_gaps: manualSkipGaps,
                });
              }}
              onToggleSkipGaps={(nextSkip) => {
                setManualSkipGaps(nextSkip);
                sendManualCommand({
                  action: 'set_speed',
                  market_speed_sec: manualSpeedSec,
                  skip_market_gaps: nextSkip,
                });
              }}
              onToggleCloseOnStop={(nextClose) => setManualCloseOnStop(nextClose)}
              onStop={() => {
                setManualPlaying(false);
                sendManualCommand({
                  action: 'stop',
                  close_on_stop: manualCloseOnStop,
                });
              }}
              onOpenReport={() => setManualSummaryOpen(true)}
            />

            <TradingChart
              bars={manualBars}
              indicators={manualIndicators}
              trades={manualTrades}
              executions={manualExecutions}
              openPosition={manualOpenPosition}
              warmupBars={manualWarmupBars}
              isDark={isDark}
              focusRange={focusRange}
            />

            <section className="tabs-container" aria-label="Manual Trading Analytics">
              <div role="tablist" aria-label="Manual Analytics sections" className="tablist">
                {(
                  [
                    { id: 'metrics', label: 'Performance & Heatmap' },
                    { id: 'equity', label: 'Equity & Drawdown' },
                    { id: 'trades', label: `Trade Ledger (${manualTrades.length})` },
                    { id: 'executions', label: `Order Executions (${manualExecutions.length})` },
                  ] as Array<{ id: ManualTabId; label: string }>
                ).map((t) => (
                  <button
                    key={t.id}
                    type="button"
                    role="tab"
                    id={`manual-tab-${t.id}`}
                    aria-selected={manualTab === t.id}
                    onClick={() => setManualTab(t.id)}
                  >
                    {t.label}
                  </button>
                ))}
              </div>

              <div role="tabpanel" aria-labelledby="manual-tab-metrics" hidden={manualTab !== 'metrics'}>
                <div className="tab-panel-body">
                  <MetricsPanel metrics={manualMetrics} openPosition={manualOpenPosition} />
                </div>
              </div>

              <div role="tabpanel" aria-labelledby="manual-tab-equity" hidden={manualTab !== 'equity'}>
                <div className="tab-panel-body">
                  {manualEquityCurve.length > 0 ? (
                    <EquityChart equityCurve={manualEquityCurve} isDark={isDark} />
                  ) : (
                    <p style={{ margin: 0, color: 'var(--text-muted)' }}>
                      Start a manual trading session to view live Equity vs. Buy &amp; Hold and Underwater Drawdown.
                    </p>
                  )}
                </div>
              </div>

              <div role="tabpanel" aria-labelledby="manual-tab-trades" hidden={manualTab !== 'trades'}>
                <div className="tab-panel-body">
                  <TradeTable trades={manualTrades} onSelectTrade={handleSelectTrade} />
                </div>
              </div>

              <div role="tabpanel" aria-labelledby="manual-tab-executions" hidden={manualTab !== 'executions'}>
                <div className="tab-panel-body">
                  <ManualExecutionsTable
                    executions={manualExecutions}
                    onSelectExecution={(ex) => {
                      const padSeconds = manualSecPerBar * 6;
                      if (ex.time.includes('T')) {
                        setFocusRange({
                          from: (ex.timestamp - padSeconds) as UTCTimestamp,
                          to: (ex.timestamp + padSeconds) as UTCTimestamp,
                        });
                      } else {
                        const fromD = new Date((ex.timestamp - padSeconds) * 1000).toISOString().slice(0, 10);
                        const toD = new Date((ex.timestamp + padSeconds) * 1000).toISOString().slice(0, 10);
                        setFocusRange({ from: fromD as Time, to: toD as Time });
                      }
                    }}
                  />
                </div>
              </div>
            </section>
          </>
        ) : (
          <>
        {errorMsg ? (
          <div className="status-banner error" role="alert">
            <strong>Error:</strong>
            <span>{errorMsg}</span>
          </div>
        ) : (
          <div className="status-banner">
            <span>{statusNote}</span>
            {datasetStatus && (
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
                  ? `Local Data Ready (${datasetStatus.local_bar_count} bars)`
                  : datasetStatus.has_local_bars
                    ? `Partial Local Data (${datasetStatus.local_bar_count} bars)`
                    : 'Not Downloaded Locally'}
              </span>
            )}
            {datasetStatus && !datasetStatus.window_cached && (
              <div className="row-actions">
                <button
                  type="button"
                  className="btn btn-compact"
                  disabled={loading || busyDownloadSymbol !== null}
                  onClick={() => void handleDownloadDataset()}
                >
                  Download from yfinance
                </button>
                <button
                  type="button"
                  className="btn btn-primary btn-compact"
                  disabled={loading || busyDownloadSymbol !== null}
                  onClick={() => void handleDownloadDataset(undefined, { runAfter: true })}
                >
                  Download &amp; Run
                </button>
              </div>
            )}
            {tickerInfo && (
              <span className="phase-badge">
                {tickerInfo.symbol} • {tickerInfo.name ?? 'Verified'}
              </span>
            )}
            {selectedIntervalSpec?.max_age_days && (
              <span style={{ marginInlineStart: 'auto', color: 'var(--text-muted)' }}>
                Yahoo lookback limit for {selectedIntervalSpec.interval}: {selectedIntervalSpec.max_age_days} days
              </span>
            )}
            {metrics && (
              <div style={{ display: 'flex', gap: '0.4rem', marginInlineStart: selectedIntervalSpec?.max_age_days ? '0.5rem' : 'auto' }}>
                <button
                  type="button"
                  className="btn"
                  onClick={() => downloadTradesCsv(symbol, strategyId, trades)}
                >
                  Export CSV
                </button>
                <button
                  type="button"
                  className="btn"
                  onClick={() =>
                    downloadReportJson({
                      symbol: symbol.trim().toUpperCase(),
                      interval,
                      strategy_id: strategyId,
                      params: strategyParams,
                      config,
                      metrics,
                      trades,
                      bars,
                    })
                  }
                >
                  Export JSON
                </button>
              </div>
            )}
          </div>
        )}

        {mode === 'replay' && (
          <section className="replay-bar" aria-label="Live Replay Playback Controls">
            {replayPlaying ? (
              <button
                type="button"
                className="btn btn-primary"
                onClick={() => sendReplayCommand({ action: 'pause' })}
              >
                Pause
              </button>
            ) : (
              <button
                type="button"
                className="btn btn-primary"
                disabled={replayTotal === 0 || replayCursor >= replayTotal}
                onClick={() => {
                  setReplayPlaying(true);
                  sendReplayCommand({ action: 'play' });
                }}
              >
                Play
              </button>
            )}

            <button
              type="button"
              className="btn"
              disabled={replayTotal === 0 || replayCursor >= replayTotal}
              onClick={() => {
                setReplayPlaying(false);
                sendReplayCommand({ action: 'step', count: 1 });
              }}
            >
              Step +1
            </button>

            <button
              type="button"
              className="btn"
              disabled={replayTotal === 0 || replayCursor >= replayTotal}
              onClick={() => {
                setReplayPlaying(false);
                sendReplayCommand({ action: 'step', count: 5 });
              }}
            >
              Step +5
            </button>

            <label className="field" style={{ flexDirection: 'row', alignItems: 'center', gap: '0.35rem' }}>
              <span>Speed</span>
              <select
                value={speedMs}
                onChange={(e) => {
                  const next = Number(e.target.value);
                  setSpeedMs(next);
                  sendReplayCommand({ action: 'speed', speed_ms: next });
                }}
              >
                <option value={500}>0.25x (500ms)</option>
                <option value={250}>0.5x (250ms)</option>
                <option value={120}>1x (120ms)</option>
                <option value={50}>2.5x (50ms)</option>
                <option value={20}>6x (20ms)</option>
              </select>
            </label>

            <div className="replay-progress-wrap">
              <input
                type="range"
                aria-label="Replay bar timeline"
                min={0}
                max={Math.max(1, replayTotal)}
                value={replayCursor}
                onChange={(e) =>
                  sendReplayCommand({
                    action: 'seek',
                    bar_index: Number(e.target.value),
                  })
                }
              />
              <span className="mono-stat">
                {replayCursor} / {replayTotal} bars
              </span>
            </div>

            <button
              type="button"
              className="btn"
              onClick={() => {
                setReplayPlaying(false);
                sendReplayCommand({ action: 'seek', bar_index: 0 });
              }}
            >
              Reset
            </button>
          </section>
        )}

        <TradingChart
          bars={bars}
          indicators={indicators}
          trades={trades}
          openPosition={openPosition}
          warmupBars={warmupBars}
          isDark={isDark}
          focusRange={focusRange}
        />

        <section className="tabs-container" aria-label="Performance Analytics">
          <div
            role="tablist"
            aria-label="Analytics sections"
            {...({ focusgroup: 'tablist nomemory' } as Record<string, string>)}
            className="tablist"
          >
            {(
              [
                { id: 'metrics', label: 'Performance & Heatmap' },
                { id: 'equity', label: 'Equity & Drawdown' },
                { id: 'trades', label: `Trade Ledger (${trades.length})` },
                { id: 'compare', label: 'Strategy Comparison' },
                { id: 'sweep', label: 'Parameter Sweep' },
              ] as Array<{ id: TabId; label: string }>
            ).map((t, idx) => (
              <button
                key={t.id}
                ref={(el) => {
                  tabRefs.current[t.id] = el;
                }}
                type="button"
                role="tab"
                id={`tab-${t.id}`}
                aria-selected={activeTab === t.id}
                tabIndex={activeTab === t.id ? 0 : -1}
                {...(activeTab === t.id ? { focusgroupstart: '' } : {})}
                onClick={() => setActiveTab(t.id)}
                onKeyDown={(e) => handleTabKeyDown(e, idx)}
              >
                {t.label}
              </button>
            ))}
          </div>

          <div
            ref={(el) => {
              panelRefs.current.metrics = el;
            }}
            role="tabpanel"
            aria-labelledby="tab-metrics"
            tabIndex={activeTab === 'metrics' ? 0 : undefined}
            hidden={activeTab !== 'metrics'}
          >
            <div className="tab-panel-body">
              <MetricsPanel metrics={metrics} openPosition={openPosition} />
            </div>
          </div>

          <div
            ref={(el) => {
              panelRefs.current.equity = el;
            }}
            role="tabpanel"
            aria-labelledby="tab-equity"
            tabIndex={activeTab === 'equity' ? 0 : undefined}
            hidden={activeTab !== 'equity'}
          >
            <div className="tab-panel-body">
              {equityCurve.length > 0 ? (
                <EquityChart equityCurve={equityCurve} isDark={isDark} />
              ) : (
                <p style={{ margin: 0, color: 'var(--text-muted)' }}>
                  Run a backtest or live replay to inspect the Equity vs. Buy &amp; Hold curve and Underwater Drawdown.
                </p>
              )}
            </div>
          </div>

          <div
            ref={(el) => {
              panelRefs.current.trades = el;
            }}
            role="tabpanel"
            aria-labelledby="tab-trades"
            tabIndex={activeTab === 'trades' ? 0 : undefined}
            hidden={activeTab !== 'trades'}
          >
            <div className="tab-panel-body">
              <TradeTable trades={trades} onSelectTrade={handleSelectTrade} />
            </div>
          </div>

          <div
            ref={(el) => {
              panelRefs.current.compare = el;
            }}
            role="tabpanel"
            aria-labelledby="tab-compare"
            tabIndex={activeTab === 'compare' ? 0 : undefined}
            hidden={activeTab !== 'compare'}
          >
            <div className="tab-panel-body">
              <ComparePanel
                symbol={symbol}
                interval={interval}
                startDate={startDate}
                endDate={endDate}
                config={config}
                currentStrategyId={strategyId}
                currentStrategyName={activeStrategySpec?.name ?? strategyId}
                currentParams={strategyParams}
                currentCustomRules={customRules}
                currentEngine={engine}
                isDark={isDark}
              />
            </div>
          </div>

          <div
            ref={(el) => {
              panelRefs.current.sweep = el;
            }}
            role="tabpanel"
            aria-labelledby="tab-sweep"
            tabIndex={activeTab === 'sweep' ? 0 : undefined}
            hidden={activeTab !== 'sweep'}
          >
            <div className="tab-panel-body">
              <SweepPanel
                symbol={symbol}
                interval={interval}
                startDate={startDate}
                endDate={endDate}
                config={config}
                strategySpec={activeStrategySpec}
                baseParams={strategyParams}
                onApplyParams={handleApplySweepParams}
              />
            </div>
          </div>
        </section>
          </>
        )}
      </main>

      <ManualEndSummaryModal
        open={manualSummaryOpen}
        symbol={symbol.trim().toUpperCase()}
        interval={manualInterval}
        config={manualConfig}
        bars={manualBars}
        summary={manualSummary}
        isDark={isDark}
        onClose={() => setManualSummaryOpen(false)}
        onStartNewSession={() => {
          setManualSummaryOpen(false);
          handleStartManualSession();
        }}
      />

      <TickerExplorerDialog
        open={explorerOpen}
        currentSymbol={symbol.trim().toUpperCase()}
        currentInterval={interval}
        startDate={startDate}
        endDate={endDate}
        strategyName={activeStrategySpec?.name ?? strategyId}
        cacheStats={cacheStats}
        busySymbol={busyDownloadSymbol}
        downloadError={errorMsg}
        onClose={() => setExplorerOpen(false)}
        onSelectSymbol={(sym) => {
          setSymbol(sym);
          setTickerInfo(null);
        }}
        onDownloadSymbol={handleDownloadDataset}
        onDeleteCachedSymbol={handleClearCache}
      />

      <IndicatorBrowserDialog
        open={indicatorBrowserOpen}
        indicatorCatalog={indicatorCatalog}
        activeIndicators={extraIndicators}
        onClose={() => setIndicatorBrowserOpen(false)}
        onAddIndicator={handleAddIndicatorConfig}
        onRemoveIndicator={handleRemoveExtraIndicator}
      />
    </div>
  );
}
