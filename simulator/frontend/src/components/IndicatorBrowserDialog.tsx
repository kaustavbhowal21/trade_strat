import { useEffect, useId, useMemo, useRef, useState } from 'react';
import type { IndicatorConfig, IndicatorSpec } from '../types';

export interface IndicatorBrowserDialogProps {
  open: boolean;
  indicatorCatalog: IndicatorSpec[];
  activeIndicators: IndicatorConfig[];
  onClose: () => void;
  onAddIndicator: (config: IndicatorConfig) => void;
  onRemoveIndicator: (index: number) => void;
}

type FilterMode = 'all' | 'trend' | 'momentum' | 'volatility' | 'volume' | 'overlay' | 'subpane';

export function IndicatorBrowserDialog({
  open,
  indicatorCatalog,
  activeIndicators,
  onClose,
  onAddIndicator,
  onRemoveIndicator,
}: IndicatorBrowserDialogProps) {
  const titleId = useId();
  const dialogRef = useRef<HTMLDialogElement | null>(null);
  const searchRef = useRef<HTMLInputElement | null>(null);

  const [query, setQuery] = useState('');
  const [filterMode, setFilterMode] = useState<FilterMode>('all');
  const [draftParams, setDraftParams] = useState<Record<string, Record<string, number | string>>>({});

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return;

    if (open && !dialog.open) {
      dialog.showModal();
      searchRef.current?.focus();
    } else if (!open && dialog.open) {
      dialog.close();
    }
  }, [open]);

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

  const getParamsFor = (spec: IndicatorSpec): Record<string, number | string> => {
    const defaults: Record<string, number | string> = {};
    for (const p of spec.params) {
      defaults[p.name] = p.default;
    }
    return { ...defaults, ...(draftParams[spec.id] ?? {}) };
  };

  const setDraftParam = (indId: string, paramName: string, val: number | string) => {
    setDraftParams((prev) => ({
      ...prev,
      [indId]: { ...(prev[indId] ?? {}), [paramName]: val },
    }));
  };

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    return indicatorCatalog.filter((spec) => {
      if (filterMode === 'overlay' || filterMode === 'subpane') {
        if (spec.pane !== filterMode) return false;
      } else if (filterMode !== 'all') {
        if (spec.category !== filterMode) return false;
      }
      if (!q) return true;
      return (
        spec.name.toLowerCase().includes(q) ||
        spec.id.toLowerCase().includes(q) ||
        spec.description.toLowerCase().includes(q) ||
        spec.category.toLowerCase().includes(q)
      );
    });
  }, [indicatorCatalog, filterMode, query]);

  const activeCountById = useMemo(() => {
    const map = new Map<string, number>();
    for (const item of activeIndicators) {
      map.set(item.id, (map.get(item.id) ?? 0) + 1);
    }
    return map;
  }, [activeIndicators]);

  const handleAdd = (spec: IndicatorSpec) => {
    const params = getParamsFor(spec);
    const paramPart = Object.values(params).join('_').replace(/[^a-zA-Z0-9_]/g, '');
    const seq = activeIndicators.length + 1;
    const alias = paramPart ? `${spec.id}_${paramPart}_${seq}` : `${spec.id}_${seq}`;
    onAddIndicator({ id: spec.id, params, alias });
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
              TradingView Chart Indicators Library ({indicatorCatalog.length})
            </h1>
            <p className="ticker-dialog-subtitle">
              Choose overlays and oscillators to plot live on the candlestick chart and sub-panes.
            </p>
          </div>
          <button
            type="button"
            className="btn"
            onClick={() => dialogRef.current?.close()}
          >
            Done
          </button>
        </header>

        <div className="ticker-search-bar" style={{ gridTemplateColumns: '1fr' }}>
          <input
            ref={searchRef}
            type="search"
            autoFocus
            aria-label="Search chart indicators"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search indicators by name or type (e.g. Ichimoku, Parabolic SAR, RSI, Bollinger, OBV, ADX)..."
          />
        </div>

        <div className="ticker-quick-row">
          {(
            [
              ['all', `All (${indicatorCatalog.length})`],
              ['trend', 'Trend'],
              ['momentum', 'Momentum'],
              ['volatility', 'Volatility'],
              ['volume', 'Volume'],
              ['overlay', 'Price Overlays'],
              ['subpane', 'Sub-Panes'],
            ] as Array<[FilterMode, string]>
          ).map(([mode, label]) => (
            <button
              key={mode}
              type="button"
              className={`chip-btn ${filterMode === mode ? 'active' : ''}`}
              onClick={() => setFilterMode(mode)}
            >
              {label}
            </button>
          ))}
        </div>

        {activeIndicators.length > 0 && (
          <div className="direct-symbol-card">
            <strong style={{ fontSize: '0.78rem' }}>Active on Chart ({activeIndicators.length}):</strong>
            <div className="indicator-pill-list" style={{ flex: '1 1 auto' }}>
              {activeIndicators.map((ind, idx) => (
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
                    onClick={() => onRemoveIndicator(idx)}
                  >
                    ×
                  </button>
                </span>
              ))}
            </div>
          </div>
        )}

        <div className="ticker-dialog-body scroller">
          <div className="indicator-browser-grid">
            {filtered.map((spec) => {
              const currentParams = getParamsFor(spec);
              const count = activeCountById.get(spec.id) ?? 0;
              return (
                <div
                  key={spec.id}
                  className={`indicator-browser-card ${count > 0 ? 'row-selected' : ''}`}
                >
                  <div className="indicator-card-head">
                    <div>
                      <strong>{spec.name}</strong>
                      <div className="muted-caption">{spec.description}</div>
                    </div>
                    <div className="indicator-badges">
                      <span className="phase-badge">{spec.category}</span>
                      <span className="phase-badge">{spec.pane}</span>
                    </div>
                  </div>

                  {spec.params.length > 0 && (
                    <div className="indicator-param-row">
                      {spec.params.map((p) => (
                        <div key={p.name} className="field">
                          <label htmlFor={`ind-dlg-${spec.id}-${p.name}`}>{p.label}</label>
                          {p.options ? (
                            <select
                              id={`ind-dlg-${spec.id}-${p.name}`}
                              value={String(currentParams[p.name] ?? p.default)}
                              onChange={(e) => setDraftParam(spec.id, p.name, e.target.value)}
                            >
                              {p.options.map((opt) => (
                                <option key={opt} value={opt}>
                                  {opt}
                                </option>
                              ))}
                            </select>
                          ) : (
                            <input
                              id={`ind-dlg-${spec.id}-${p.name}`}
                              type="number"
                              min={p.min_value ?? undefined}
                              max={p.max_value ?? undefined}
                              step={p.step ?? (p.param_type === 'int' ? 1 : 0.1)}
                              value={Number(currentParams[p.name] ?? p.default)}
                              onChange={(e) =>
                                setDraftParam(
                                  spec.id,
                                  p.name,
                                  p.param_type === 'int'
                                    ? parseInt(e.target.value || '0', 10)
                                    : parseFloat(e.target.value || '0'),
                                )
                              }
                            />
                          )}
                        </div>
                      ))}
                    </div>
                  )}

                  <div className="indicator-card-foot">
                    <span className="muted-caption">
                      Outputs: {spec.outputs.join(', ')}
                    </span>
                    <button
                      type="button"
                      className={`btn btn-compact ${count > 0 ? 'btn-secondary' : 'btn-primary'}`}
                      onClick={() => handleAdd(spec)}
                    >
                      {count > 0 ? `+ Add Another (${count} active)` : '+ Add to Chart'}
                    </button>
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      </div>
    </dialog>
  );
}
