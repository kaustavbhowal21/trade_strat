import { useEffect, useId, useMemo, useRef, useState } from 'react';
import { searchTickers } from '../api';
import type { CacheStatsResponse, TickerSearchItem } from '../types';

const SYMBOL_REGEX = /^[A-Z0-9.=^-]{1,20}$/;

const DISCOVERY_QUICK_QUERIES: Array<{ label: string; query: string }> = [
  { label: 'US Tech', query: 'NASDAQ' },
  { label: 'ETFs', query: 'SPDR ETF' },
  { label: 'India NSE', query: '.NS' },
  { label: 'Crypto', query: '-USD' },
  { label: 'Indices', query: '^' },
  { label: 'Forex', query: '=X' },
];

export interface TickerExplorerDialogProps {
  open: boolean;
  currentSymbol: string;
  currentInterval: string;
  startDate: string;
  endDate: string;
  strategyName: string;
  cacheStats: CacheStatsResponse | null;
  busySymbol: string | null;
  downloadError: string | null;
  onClose: () => void;
  onSelectSymbol: (symbol: string) => void;
  onDownloadSymbol: (
    symbol: string,
    options?: { runAfter?: boolean; keepModalOpen?: boolean },
  ) => Promise<boolean>;
  onDeleteCachedSymbol: (symbol: string) => Promise<void>;
}

export function TickerExplorerDialog({
  open,
  currentSymbol,
  currentInterval,
  startDate,
  endDate,
  strategyName,
  cacheStats,
  busySymbol,
  downloadError,
  onClose,
  onSelectSymbol,
  onDownloadSymbol,
  onDeleteCachedSymbol,
}: TickerExplorerDialogProps) {
  const titleId = useId();
  const dialogRef = useRef<HTMLDialogElement | null>(null);
  const searchInputRef = useRef<HTMLInputElement | null>(null);

  const [query, setQuery] = useState('');
  const [searching, setSearching] = useState(false);
  const [searchError, setSearchError] = useState<string | null>(null);
  const [results, setResults] = useState<TickerSearchItem[]>([]);
  const [filterType, setFilterType] = useState<'all' | 'local'>('all');
  const [modalNotice, setModalNotice] = useState<string | null>(null);

  // Sync React open prop with native top-layer <dialog>.showModal().
  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return;

    if (open && !dialog.open) {
      setModalNotice(null);
      setSearchError(null);
      dialog.showModal();
      searchInputRef.current?.focus();
    } else if (!open && dialog.open) {
      dialog.close();
    }
  }, [open]);

  // Keep React state in sync with Esc/backdrop dismiss and clear stale returnValue.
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

  // Fallback light-dismiss for browsers without native closedby="any" support.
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

  const executeSearch = async (rawQuery: string) => {
    const trimmed = rawQuery.trim();
    if (!trimmed) {
      setResults([]);
      setSearchError(null);
      return;
    }

    setSearching(true);
    setSearchError(null);
    try {
      const res = await searchTickers(trimmed, 20);
      setResults(res.results);
      if (res.results.length === 0) {
        setSearchError(
          `No Yahoo Finance directory hits for "${trimmed}". You can still enter the exact symbol directly below.`,
        );
      }
    } catch (err) {
      setSearchError(
        err instanceof Error
          ? `${err.message}. Showing local datasets and direct symbol entry.`
          : 'Live ticker search failed.',
      );
    } finally {
      setSearching(false);
    }
  };

  // Debounced live global search when user types in modal.
  useEffect(() => {
    if (!open) return;
    const trimmed = query.trim();
    if (!trimmed) {
      setResults([]);
      setSearchError(null);
      return;
    }
    const timer = window.setTimeout(() => {
      void executeSearch(trimmed);
    }, 320);
    return () => window.clearTimeout(timer);
  }, [query, open]);

  const cachedMap = useMemo(() => {
    const map = new Map<string, { intervals: string[]; totalBars: number }>();
    for (const s of cacheStats?.series ?? []) {
      const entry = map.get(s.symbol) ?? { intervals: [], totalBars: 0 };
      if (!entry.intervals.includes(s.interval)) entry.intervals.push(s.interval);
      entry.totalBars += s.bar_count;
      map.set(s.symbol, entry);
    }
    return map;
  }, [cacheStats]);

  const localSeriesFiltered = useMemo(() => {
    const list = cacheStats?.series ?? [];
    const q = query.trim().toUpperCase();
    if (!q) return list;
    return list.filter(
      (s) => s.symbol.includes(q) || s.interval.toUpperCase().includes(q),
    );
  }, [cacheStats, query]);

  const normalizedDirectSymbol = query.trim().toUpperCase();
  const isValidDirectSymbol =
    normalizedDirectSymbol.length > 0 && SYMBOL_REGEX.test(normalizedDirectSymbol);
  const directSymbolCache = isValidDirectSymbol
    ? cachedMap.get(normalizedDirectSymbol)
    : undefined;

  const displayedResults = useMemo(() => {
    const annotated = results.map((item) => {
      const cacheEntry = cachedMap.get(item.symbol);
      return {
        ...item,
        cached_locally: cacheEntry ? cacheEntry.totalBars > 0 : item.cached_locally,
        cached_intervals: cacheEntry ? cacheEntry.intervals : item.cached_intervals,
        cached_bars: cacheEntry ? cacheEntry.totalBars : item.cached_bars,
      };
    });
    if (filterType === 'local') {
      return annotated.filter((r) => r.cached_locally);
    }
    return annotated;
  }, [results, cachedMap, filterType]);

  const handleDownloadAction = async (sym: string, runAfter: boolean) => {
    setModalNotice(null);
    onSelectSymbol(sym);
    const ok = await onDownloadSymbol(sym, { runAfter, keepModalOpen: !runAfter });
    if (ok && !runAfter) {
      setModalNotice(
        `Downloaded dataset for ${sym} (${currentInterval}). Ready to run ${strategyName}.`,
      );
    }
  };

  return (
    <dialog
      ref={dialogRef}
      {...({ closedby: 'any' } as Record<string, string>)}
      aria-labelledby={titleId}
      className="ticker-dialog"
    >
      <div className="ticker-dialog-shell">
        <header className="ticker-dialog-header">
          <div>
            <h1 id={titleId} className="ticker-dialog-title">
              Browse All Tickers &amp; Local Datasets
            </h1>
            <p className="ticker-dialog-subtitle">
              Search any global symbol on Yahoo Finance (stocks, ETFs, crypto, indices, FX),
              download its dataset locally for <strong>{currentInterval}</strong> ({startDate} to{' '}
              {endDate}), and run <strong>{strategyName}</strong>.
            </p>
          </div>
          <button
            type="button"
            className="btn"
            onClick={() => dialogRef.current?.close()}
          >
            Close
          </button>
        </header>

        <form
          className="ticker-search-bar"
          onSubmit={(e) => {
            e.preventDefault();
            void executeSearch(query);
          }}
        >
          <input
            ref={searchInputRef}
            type="search"
            autoFocus
            aria-label="Search ticker symbol or instrument name"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search any ticker or company (e.g. TSLA, Reliance, ^NSEI, BTC-USD, ASML)..."
          />
          <button type="submit" className="btn btn-primary" disabled={searching || !query.trim()}>
            {searching ? 'Searching…' : 'Search All'}
          </button>
        </form>

        <div className="ticker-quick-row">
          <span className="ticker-quick-label">Discover:</span>
          {DISCOVERY_QUICK_QUERIES.map((chip) => (
            <button
              key={chip.label}
              type="button"
              className="chip-btn"
              onClick={() => {
                setFilterType('all');
                setQuery(chip.query);
              }}
            >
              {chip.label}
            </button>
          ))}
          <button
            type="button"
            className={`chip-btn ${filterType === 'local' ? 'active' : ''}`}
            onClick={() => setFilterType((prev) => (prev === 'local' ? 'all' : 'local'))}
          >
            Cached Only ({cacheStats?.cached_series_count ?? 0})
          </button>
        </div>

        {downloadError && (
          <div className="status-banner error" role="alert" style={{ marginBlock: '0.25rem' }}>
            <strong>Error:</strong>
            <span>{downloadError}</span>
          </div>
        )}

        {modalNotice && (
          <div className="status-banner" style={{ marginBlock: '0.25rem' }}>
            <span>{modalNotice}</span>
            <button
              type="button"
              className="btn btn-primary"
              style={{ marginInlineStart: 'auto' }}
              onClick={() => {
                dialogRef.current?.close();
                void onDownloadSymbol(currentSymbol, { runAfter: true, keepModalOpen: false });
              }}
            >
              Run Strategy on {currentSymbol}
            </button>
          </div>
        )}

        {isValidDirectSymbol && (
          <div className="direct-symbol-card">
            <div>
              <strong>Direct Ticker: {normalizedDirectSymbol}</strong>{' '}
              <span
                className={`cache-pill ${
                  directSymbolCache && directSymbolCache.totalBars > 0 ? 'cached' : 'missing'
                }`}
              >
                {directSymbolCache && directSymbolCache.totalBars > 0
                  ? `Downloaded (${directSymbolCache.intervals.join(', ')} • ${directSymbolCache.totalBars} bars)`
                  : 'Not Downloaded Locally'}
              </span>
            </div>
            <div className="row-actions">
              <button
                type="button"
                className="btn"
                onClick={() => {
                  onSelectSymbol(normalizedDirectSymbol);
                  dialogRef.current?.close();
                }}
              >
                Select Only
              </button>
              <button
                type="button"
                className="btn"
                disabled={busySymbol !== null}
                onClick={() => void handleDownloadAction(normalizedDirectSymbol, false)}
              >
                {busySymbol === normalizedDirectSymbol ? 'Downloading…' : 'Download Dataset'}
              </button>
              <button
                type="button"
                className="btn btn-primary"
                disabled={busySymbol !== null}
                onClick={() => void handleDownloadAction(normalizedDirectSymbol, true)}
              >
                Download &amp; Run
              </button>
            </div>
          </div>
        )}

        <div className="ticker-dialog-body scroller">
          {query.trim().length > 0 && (
            <section className="ticker-section">
              <div className="section-head">
                <h2>Global Yahoo Finance Results</h2>
                <span className="muted-caption">
                  {searching ? 'Querying Yahoo Finance…' : `${displayedResults.length} match(es)`}
                </span>
              </div>

              {searchError && <p className="muted-caption">{searchError}</p>}

              {displayedResults.length > 0 && (
                <div className="table-wrap">
                  <table className="data-table ticker-table">
                    <thead>
                      <tr>
                        <th>Symbol</th>
                        <th>Name</th>
                        <th>Exchange / Type</th>
                        <th>Local Dataset</th>
                        <th>Actions</th>
                      </tr>
                    </thead>
                    <tbody>
                      {displayedResults.map((item) => {
                        const isBusy = busySymbol === item.symbol;
                        return (
                          <tr
                            key={item.symbol}
                            className={item.symbol === currentSymbol ? 'row-selected' : undefined}
                          >
                            <td className="mono-cell">
                              <strong>{item.symbol}</strong>
                            </td>
                            <td>
                              <div>{item.name ?? 'Instrument'}</div>
                              {(item.sector || item.industry) && (
                                <div className="muted-caption">
                                  {[item.sector, item.industry].filter(Boolean).join(' • ')}
                                </div>
                              )}
                            </td>
                            <td>
                              <div>{item.exchange ?? 'Global'}</div>
                              {item.quote_type && (
                                <div className="muted-caption">{item.quote_type}</div>
                              )}
                            </td>
                            <td>
                              <span
                                className={`cache-pill ${
                                  item.cached_locally ? 'cached' : 'missing'
                                }`}
                              >
                                {item.cached_locally
                                  ? `Downloaded (${item.cached_intervals.join(', ')} • ${item.cached_bars})`
                                  : 'Not Downloaded'}
                              </span>
                            </td>
                            <td>
                              <div className="row-actions">
                                <button
                                  type="button"
                                  className="btn btn-compact"
                                  onClick={() => {
                                    onSelectSymbol(item.symbol);
                                    dialogRef.current?.close();
                                  }}
                                >
                                  Select
                                </button>
                                <button
                                  type="button"
                                  className="btn btn-compact"
                                  disabled={busySymbol !== null}
                                  onClick={() => void handleDownloadAction(item.symbol, false)}
                                >
                                  {isBusy ? 'Fetching…' : 'Download'}
                                </button>
                                <button
                                  type="button"
                                  className="btn btn-primary btn-compact"
                                  disabled={busySymbol !== null}
                                  onClick={() => void handleDownloadAction(item.symbol, true)}
                                >
                                  Download &amp; Run
                                </button>
                              </div>
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              )}
            </section>
          )}

          <section className="ticker-section">
            <div className="section-head">
              <h2>Locally Downloaded Datasets (SQLite Cache)</h2>
              <span className="muted-caption">
                {cacheStats
                  ? `${cacheStats.cached_series_count} series • ${cacheStats.total_bars.toLocaleString()} total bars`
                  : 'Loading local cache…'}
              </span>
            </div>

            {localSeriesFiltered.length === 0 ? (
              <p className="muted-caption">
                No matching datasets downloaded locally yet. Search above and click Download Dataset
                to fetch historical OHLCV bars from yfinance.
              </p>
            ) : (
              <div className="table-wrap">
                <table className="data-table ticker-table">
                  <thead>
                    <tr>
                      <th>Symbol</th>
                      <th>Interval</th>
                      <th>Bars</th>
                      <th>Cached Window</th>
                      <th>Actions</th>
                    </tr>
                  </thead>
                  <tbody>
                    {localSeriesFiltered.map((entry) => (
                      <tr
                        key={`${entry.symbol}-${entry.interval}-${entry.adjusted}`}
                        className={entry.symbol === currentSymbol ? 'row-selected' : undefined}
                      >
                        <td className="mono-cell">
                          <strong>{entry.symbol}</strong>
                        </td>
                        <td>{entry.interval}</td>
                        <td className="mono-cell">{entry.bar_count.toLocaleString()}</td>
                        <td className="mono-cell">
                          {entry.earliest_time ?? '—'} → {entry.latest_time ?? '—'}
                        </td>
                        <td>
                          <div className="row-actions">
                            <button
                              type="button"
                              className="btn btn-compact"
                              onClick={() => {
                                onSelectSymbol(entry.symbol);
                                dialogRef.current?.close();
                              }}
                            >
                              Select
                            </button>
                            <button
                              type="button"
                              className="btn btn-primary btn-compact"
                              disabled={busySymbol !== null}
                              onClick={() => void handleDownloadAction(entry.symbol, true)}
                            >
                              Run Strategy
                            </button>
                            <button
                              type="button"
                              className="btn btn-compact"
                              disabled={busySymbol !== null}
                              onClick={() => void onDeleteCachedSymbol(entry.symbol)}
                            >
                              Delete
                            </button>
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        </div>
      </div>
    </dialog>
  );
}
