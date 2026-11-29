import { useEffect, useRef } from 'react';
import {
  AreaSeries,
  ColorType,
  LineSeries,
  LineStyle,
  createChart,
  type AreaData,
  type IChartApi,
  type ISeriesApi,
  type LineData,
  type Time,
  type UTCTimestamp,
} from 'lightweight-charts';
import type { EquityPoint } from '../types';

function toPointTime(pt: EquityPoint): Time {
  return pt.time.includes('T') ? (pt.timestamp as UTCTimestamp) : pt.time;
}

export interface EquityChartProps {
  equityCurve: EquityPoint[];
  isDark: boolean;
}

export function EquityChart({ equityCurve, isDark }: EquityChartProps) {
  const hostRef = useRef<HTMLDivElement | null>(null);
  const chartRef = useRef<IChartApi | null>(null);
  const stratRef = useRef<ISeriesApi<'Area'> | null>(null);
  const benchRef = useRef<ISeriesApi<'Line'> | null>(null);
  const ddRef = useRef<ISeriesApi<'Area'> | null>(null);

  const isIntraday = equityCurve.length > 0 && equityCurve[0].time.includes('T');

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
      rightPriceScale: { borderColor },
      timeScale: {
        borderColor,
        timeVisible: isIntraday,
        secondsVisible: false,
      },
      width: host.clientWidth,
      height: 360,
    });

    const stratSeries = chart.addSeries(
      AreaSeries,
      {
        lineColor: isDark ? '#4ea1ff' : '#0f52ba',
        topColor: isDark ? 'rgba(78, 161, 255, 0.35)' : 'rgba(15, 82, 186, 0.28)',
        bottomColor: 'rgba(78, 161, 255, 0.02)',
        lineWidth: 2,
        title: 'Strategy Equity',
      },
      0,
    );

    const benchSeries = chart.addSeries(
      LineSeries,
      {
        color: isDark ? '#9ba6b5' : '#64748b',
        lineWidth: 2,
        lineStyle: LineStyle.Dashed,
        title: 'Buy & Hold Benchmark',
      },
      0,
    );

    const ddSeries = chart.addSeries(
      AreaSeries,
      {
        lineColor: isDark ? '#ff6b6b' : '#dc2626',
        topColor: 'rgba(220, 38, 38, 0.02)',
        bottomColor: isDark ? 'rgba(255, 107, 107, 0.35)' : 'rgba(220, 38, 38, 0.28)',
        lineWidth: 2,
        title: 'Drawdown %',
      },
      1,
    );

    chartRef.current = chart;
    stratRef.current = stratSeries;
    benchRef.current = benchSeries;
    ddRef.current = ddSeries;

    const ro = new ResizeObserver((entries) => {
      for (const entry of entries) {
        if (entry.contentRect.width > 0) {
          chart.applyOptions({ width: Math.floor(entry.contentRect.width) });
          chart.timeScale().fitContent();
        }
      }
    });
    ro.observe(host);

    return () => {
      ro.disconnect();
      chart.remove();
      chartRef.current = null;
      stratRef.current = null;
      benchRef.current = null;
      ddRef.current = null;
    };
  }, [isDark, isIntraday]);

  useEffect(() => {
    if (!stratRef.current || !benchRef.current || !ddRef.current) return;
    const stratData: AreaData<Time>[] = equityCurve.map((pt) => ({
      time: toPointTime(pt),
      value: pt.equity,
    }));
    const benchData: LineData<Time>[] = equityCurve.map((pt) => ({
      time: toPointTime(pt),
      value: pt.benchmark_equity,
    }));
    const ddData: AreaData<Time>[] = equityCurve.map((pt) => ({
      time: toPointTime(pt),
      value: pt.drawdown_pct,
    }));

    stratRef.current.setData(stratData);
    benchRef.current.setData(benchData);
    ddRef.current.setData(ddData);
    chartRef.current?.timeScale().fitContent();
  }, [equityCurve]);

  return (
    <div>
      <div className="chart-legend" style={{ marginBlockEnd: '0.5rem' }}>
        <span>Blue Solid: Strategy Equity ($)</span>
        <span>Gray Dashed: Buy &amp; Hold ($)</span>
        <span>Red Lower Pane: Underwater Drawdown (%)</span>
      </div>
      <div ref={hostRef} style={{ inlineSize: '100%', blockSize: '360px' }} />
    </div>
  );
}
