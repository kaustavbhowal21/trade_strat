import { useEffect, useRef } from 'react';
import {
  CandlestickSeries,
  ColorType,
  HistogramSeries,
  LineSeries,
  LineStyle,
  LineType,
  createChart,
  createSeriesMarkers,
  type CandlestickData,
  type HistogramData,
  type IChartApi,
  type ISeriesApi,
  type ISeriesMarkersPluginApi,
  type LineData,
  type SeriesMarker,
  type Time,
  type UTCTimestamp,
} from 'lightweight-charts';
import type {
  IndicatorSeriesOutput,
  ManualExecutionRecord,
  OHLCVBar,
  OpenPositionSummary,
  TradeRecord,
} from '../types';

const PALETTE = [
  '#2962FF',
  '#FF6D00',
  '#AB47BC',
  '#00ACC1',
  '#EC407A',
  '#F59E0B',
  '#14B8A6',
  '#22C55E',
  '#EF4444',
  '#A855F7',
  '#38BDF8',
  '#EAB308',
];

const ZERO_BASELINE_INDICATORS = new Set([
  'macd',
  'ppo',
  'vwmacd',
  'awesome',
  'cmf',
  'roc',
  'momentum',
  'cmo',
  'trix',
  'tsi',
  'chaikin_osc',
  'bop',
  'elder_force',
  'coppock',
  'dpo',
  'fisher',
]);

function isHistogramOutput(indId: string, outName: string): boolean {
  if ((indId === 'macd' || indId === 'ppo' || indId === 'vwmacd') && outName === 'histogram') {
    return true;
  }
  return (indId === 'awesome' || indId === 'bop' || indId === 'coppock') && outName === 'value';
}

function getReferenceLevels(indId: string): number[] {
  switch (indId) {
    case 'rsi':
    case 'stoch_rsi':
      return [70, 30];
    case 'stochastic':
    case 'mfi':
      return [80, 20];
    case 'williams_r':
      return [-20, -80];
    case 'cci':
      return [100, -100];
    case 'adx':
      return [25];
    case 'choppiness':
      return [61.8, 38.2];
    case 'bb_pct_b':
      return [1, 0];
    default:
      return ZERO_BASELINE_INDICATORS.has(indId) ? [0] : [];
  }
}

function toChartTime(bar: OHLCVBar): Time {
  return bar.time.includes('T') ? (bar.timestamp as UTCTimestamp) : bar.time;
}

function toMarkerTime(timestamp: number, timeStr: string): Time {
  return timeStr.includes('T') ? (timestamp as UTCTimestamp) : timeStr;
}

function buildMarkers(
  trades: TradeRecord[],
  openPosition: OpenPositionSummary | null,
  isDark: boolean,
  executions?: ManualExecutionRecord[],
): SeriesMarker<Time>[] {
  const buyColor = isDark ? '#3dd68c' : '#116634';
  const sellColor = isDark ? '#ff6b6b' : '#b91c1c';
  const tpColor = isDark ? '#4ea1ff' : '#0f52ba';
  const markers: SeriesMarker<Time>[] = [];

  if (executions && executions.length > 0) {
    for (const ex of executions) {
      const isBuy = ex.side === 'BUY';
      const pnlSuffix =
        ex.realized_pnl !== 0
          ? ` (${ex.realized_pnl >= 0 ? '+' : '-'}$${Math.abs(ex.realized_pnl).toFixed(0)})`
          : '';
      markers.push({
        time: toMarkerTime(ex.timestamp, ex.time),
        position: isBuy ? 'belowBar' : 'aboveBar',
        color: isBuy ? buyColor : sellColor,
        shape: isBuy ? 'arrowUp' : 'arrowDown',
        text: `${ex.side} ${Number(ex.quantity.toFixed(2))} @${ex.fill_price.toFixed(2)}${pnlSuffix}`,
      });
    }
    const toSec = (tm: Time): number =>
      typeof tm === 'number' ? tm : Date.parse(String(tm)) / 1000;
    markers.sort((a, b) => toSec(a.time) - toSec(b.time));
    return markers;
  }

  for (const t of trades) {
    markers.push({
      time: toMarkerTime(t.entry_timestamp, t.entry_time),
      position: t.side === 'long' ? 'belowBar' : 'aboveBar',
      color: t.side === 'long' ? buyColor : sellColor,
      shape: t.side === 'long' ? 'arrowUp' : 'arrowDown',
      text: `${t.side === 'long' ? 'BUY' : 'SHORT'} @${t.entry_price.toFixed(2)}`,
    });

    const reasonTag =
      t.exit_reason === 'stop_loss'
        ? 'SL'
        : t.exit_reason === 'take_profit'
          ? 'TP'
          : t.exit_reason === 'trailing_stop'
            ? 'TSL'
            : t.side === 'long'
              ? 'SELL'
              : 'COVER';
    const pnlSign = t.net_pnl >= 0 ? '+' : '';
    markers.push({
      time: toMarkerTime(t.exit_timestamp, t.exit_time),
      position: t.side === 'long' ? 'aboveBar' : 'belowBar',
      color: t.exit_reason === 'take_profit' ? tpColor : t.net_pnl >= 0 ? buyColor : sellColor,
      shape: t.side === 'long' ? 'arrowDown' : 'arrowUp',
      text: `${reasonTag} ${pnlSign}$${t.net_pnl.toFixed(0)}`,
    });
  }

  if (openPosition) {
    markers.push({
      time: toMarkerTime(openPosition.entry_timestamp, openPosition.entry_time),
      position: openPosition.side === 'long' ? 'belowBar' : 'aboveBar',
      color: openPosition.side === 'long' ? buyColor : sellColor,
      shape: openPosition.side === 'long' ? 'arrowUp' : 'arrowDown',
      text: `OPEN ${openPosition.side.toUpperCase()} @${openPosition.entry_price.toFixed(2)}`,
    });
  }

  // Lightweight Charts requires markers sorted ascending by time.
  const toSec = (tm: Time): number =>
    typeof tm === 'number' ? tm : Date.parse(String(tm)) / 1000;
  markers.sort((a, b) => toSec(a.time) - toSec(b.time));
  return markers;
}

export interface TradingChartProps {
  bars: OHLCVBar[];
  indicators: IndicatorSeriesOutput[];
  trades: TradeRecord[];
  executions?: ManualExecutionRecord[];
  openPosition: OpenPositionSummary | null;
  warmupBars: number;
  isDark: boolean;
  focusRange: { from: Time; to: Time } | null;
}

export function TradingChart({
  bars,
  indicators,
  trades,
  executions,
  openPosition,
  warmupBars,
  isDark,
  focusRange,
}: TradingChartProps) {
  const hostRef = useRef<HTMLDivElement | null>(null);
  const chartRef = useRef<IChartApi | null>(null);
  const candleSeriesRef = useRef<ISeriesApi<'Candlestick'> | null>(null);
  const volumeSeriesRef = useRef<ISeriesApi<'Histogram'> | null>(null);
  const markersPluginRef = useRef<ISeriesMarkersPluginApi<Time> | null>(null);
  const indSeriesRefs = useRef<
    Map<string, ISeriesApi<'Line'> | ISeriesApi<'Histogram'>>
  >(new Map());
  const structureSigRef = useRef<string>('');

  const isIntraday = bars.length > 0 && bars[0].time.includes('T');
  const subpanes = indicators.filter((ind) => ind.pane === 'subpane');
  const structureSig = [
    isIntraday ? 'intra' : 'daily',
    ...indicators.map((i) => `${i.key}:${i.pane}:${Object.keys(i.series).join(',')}`),
  ].join('|');

  // Rebuild chart instance only when indicator pane layout or theme changes.
  useEffect(() => {
    const host = hostRef.current;
    if (!host) return;

    const bgColor = isDark ? '#161b22' : '#ffffff';
    const textColor = isDark ? '#cbd5e1' : '#1f2937';
    const gridColor = isDark ? '#232b36' : '#e5e7eb';
    const borderColor = isDark ? '#303a48' : '#cbd5e1';

    const chart = createChart(host, {
      layout: {
        background: { type: ColorType.Solid, color: bgColor },
        textColor,
      },
      grid: {
        vertLines: { color: gridColor },
        horzLines: { color: gridColor },
      },
      crosshair: { mode: 0 },
      rightPriceScale: { borderColor },
      timeScale: {
        borderColor,
        timeVisible: isIntraday,
        secondsVisible: false,
      },
      width: host.clientWidth,
      height: Math.max(380, 360 + subpanes.length * 135),
    });

    const candleSeries = chart.addSeries(CandlestickSeries, {
      upColor: isDark ? '#3dd68c' : '#16a34a',
      downColor: isDark ? '#ff6b6b' : '#dc2626',
      borderVisible: false,
      wickUpColor: isDark ? '#3dd68c' : '#16a34a',
      wickDownColor: isDark ? '#ff6b6b' : '#dc2626',
    }, 0);

    const volumeSeries = chart.addSeries(HistogramSeries, {
      priceFormat: { type: 'volume' },
      priceScaleId: 'volume',
    }, 0);
    chart.priceScale('volume', 0).applyOptions({
      scaleMargins: { top: 0.82, bottom: 0 },
    });

    const markersPlugin = createSeriesMarkers(candleSeries, []);

    const indMap = new Map<string, ISeriesApi<'Line'> | ISeriesApi<'Histogram'>>();
    let colorIdx = 0;
    let nextSubPane = 1;

    for (const ind of indicators) {
      const targetPane = ind.pane === 'overlay' ? 0 : nextSubPane++;
      let addedRefLines = false;

      for (const outName of Object.keys(ind.series)) {
        // Internal binary direction flags (1/-1) shouldn't distort the price axis.
        if ((ind.id === 'supertrend' || ind.id === 'sar') && outName === 'direction') {
          continue;
        }
        const seriesKey = `${ind.key}.${outName}`;
        const color = PALETTE[colorIdx % PALETTE.length];
        colorIdx += 1;

        let createdSeries: ISeriesApi<'Line'> | ISeriesApi<'Histogram'>;
        if (isHistogramOutput(ind.id, outName)) {
          createdSeries = chart.addSeries(
            HistogramSeries,
            { title: seriesKey },
            targetPane,
          );
        } else if (ind.id === 'sar' && outName === 'value') {
          createdSeries = chart.addSeries(
            LineSeries,
            {
              color: isDark ? '#F59E0B' : '#D97706',
              lineVisible: false,
              pointMarkersVisible: true,
              pointMarkersRadius: 3,
              title: seriesKey,
              lastValueVisible: true,
              priceLineVisible: false,
            },
            targetPane,
          );
        } else {
          const isDashed =
            outName === 'upper' ||
            outName === 'lower' ||
            outName === 'signal' ||
            outName === 'd' ||
            outName === 'senkou_a' ||
            outName === 'senkou_b' ||
            outName === 'minus_di' ||
            outName === 'down' ||
            outName === 'vi_minus' ||
            outName === 'r1' ||
            outName === 'r2' ||
            outName === 's1' ||
            outName === 's2';
          createdSeries = chart.addSeries(
            LineSeries,
            {
              color,
              lineWidth: outName === 'middle' ? 1 : 2,
              lineStyle: isDashed ? LineStyle.Dashed : LineStyle.Solid,
              lineType: ind.id === 'pivot_points' ? LineType.WithSteps : LineType.Simple,
              title: seriesKey,
              lastValueVisible: true,
              priceLineVisible: false,
            },
            targetPane,
          );
        }

        if (!addedRefLines && ind.pane === 'subpane') {
          addedRefLines = true;
          const refColor = isDark ? 'rgba(155, 166, 181, 0.35)' : 'rgba(75, 85, 99, 0.35)';
          for (const level of getReferenceLevels(ind.id)) {
            createdSeries.createPriceLine({
              price: level,
              color: refColor,
              lineWidth: 1,
              lineStyle: LineStyle.Dotted,
              axisLabelVisible: true,
              title: '',
            });
          }
        }

        indMap.set(seriesKey, createdSeries);
      }
    }

    chartRef.current = chart;
    candleSeriesRef.current = candleSeries;
    volumeSeriesRef.current = volumeSeries;
    markersPluginRef.current = markersPlugin;
    indSeriesRefs.current = indMap;
    structureSigRef.current = structureSig;

    const ro = new ResizeObserver((entries) => {
      for (const entry of entries) {
        if (entry.contentRect.width > 0) {
          chart.applyOptions({ width: Math.floor(entry.contentRect.width) });
        }
      }
    });
    ro.observe(host);

    return () => {
      ro.disconnect();
      chart.remove();
      chartRef.current = null;
      candleSeriesRef.current = null;
      volumeSeriesRef.current = null;
      markersPluginRef.current = null;
      indSeriesRefs.current.clear();
    };
  }, [structureSig, isDark, isIntraday, subpanes.length]);

  // Populate or stream data into existing series without recreating chart.
  useEffect(() => {
    const candleSeries = candleSeriesRef.current;
    const volumeSeries = volumeSeriesRef.current;
    const markersPlugin = markersPluginRef.current;
    if (!candleSeries || !volumeSeries || !markersPlugin) return;

    const candleData: CandlestickData<Time>[] = bars.map((b) => ({
      time: toChartTime(b),
      open: b.open,
      high: b.high,
      low: b.low,
      close: b.close,
    }));

    const volumeData: HistogramData<Time>[] = bars.map((b, i) => ({
      time: toChartTime(b),
      value: b.volume,
      color:
        i < warmupBars
          ? isDark
            ? 'rgba(155, 166, 181, 0.22)'
            : 'rgba(100, 116, 139, 0.22)'
          : b.close >= b.open
            ? isDark
              ? 'rgba(61, 214, 140, 0.35)'
              : 'rgba(22, 163, 74, 0.35)'
            : isDark
              ? 'rgba(255, 107, 107, 0.35)'
              : 'rgba(220, 38, 38, 0.35)',
    }));

    candleSeries.setData(candleData);
    volumeSeries.setData(volumeData);

    for (const ind of indicators) {
      for (const [outName, values] of Object.entries(ind.series)) {
        const seriesKey = `${ind.key}.${outName}`;
        const api = indSeriesRefs.current.get(seriesKey);
        if (!api) continue;

        if (isHistogramOutput(ind.id, outName)) {
          const histPoints: HistogramData<Time>[] = [];
          for (let i = 0; i < bars.length; i++) {
            const v = values[i];
            if (v !== null && v !== undefined && Number.isFinite(v)) {
              histPoints.push({
                time: toChartTime(bars[i]),
                value: v,
                color:
                  v >= 0
                    ? isDark
                      ? 'rgba(61, 214, 140, 0.6)'
                      : 'rgba(22, 163, 74, 0.6)'
                    : isDark
                      ? 'rgba(255, 107, 107, 0.6)'
                      : 'rgba(220, 38, 38, 0.6)',
              });
            }
          }
          (api as ISeriesApi<'Histogram'>).setData(histPoints);
        } else {
          const linePoints: LineData<Time>[] = [];
          for (let i = 0; i < bars.length; i++) {
            const v = values[i];
            if (v !== null && v !== undefined && Number.isFinite(v)) {
              linePoints.push({ time: toChartTime(bars[i]), value: v });
            }
          }
          (api as ISeriesApi<'Line'>).setData(linePoints);
        }
      }
    }

    markersPlugin.setMarkers(buildMarkers(trades, openPosition, isDark, executions));
  }, [bars, indicators, trades, executions, openPosition, warmupBars, isDark]);

  // Focus visible range when user selects a trade in the ledger.
  useEffect(() => {
    const chart = chartRef.current;
    if (!chart || !focusRange) return;
    chart.timeScale().setVisibleRange(focusRange);
  }, [focusRange]);

  return (
    <div className="chart-card">
      <div className="chart-header">
        <strong>Price, Volume &amp; Real-Time Indicators</strong>
        <div className="chart-legend">
          {indicators.map((ind, idx) => (
            <span key={ind.key} style={{ color: PALETTE[idx % PALETTE.length] }}>
              ● {ind.key} ({ind.pane})
            </span>
          ))}
          {warmupBars > 0 && <span>Warm-up bars: {warmupBars}</span>}
        </div>
      </div>
      <div ref={hostRef} className="chart-host" style={{ blockSize: `${Math.max(380, 360 + subpanes.length * 135)}px` }} />
    </div>
  );
}
