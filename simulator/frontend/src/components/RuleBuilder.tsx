import type {
  CustomRuleDefinition,
  IndicatorConfig,
  IndicatorSpec,
  RuleCondition,
  RuleOperand,
} from '../types';

interface RuleBuilderProps {
  value: CustomRuleDefinition;
  indicatorCatalog: IndicatorSpec[];
  onChange: (next: CustomRuleDefinition) => void;
}

const OPERATORS: Array<{ value: RuleCondition['operator']; label: string }> = [
  { value: 'cross_above', label: 'Crosses Above' },
  { value: 'cross_below', label: 'Crosses Below' },
  { value: 'gt', label: '>' },
  { value: 'gte', label: '>=' },
  { value: 'lt', label: '<' },
  { value: 'lte', label: '<=' },
];

export function defaultCustomRules(): CustomRuleDefinition {
  return {
    indicators: [
      { id: 'ema', params: { period: 10 }, alias: 'ema_fast' },
      { id: 'ema', params: { period: 25 }, alias: 'ema_slow' },
    ],
    entry_long: {
      logic: 'all',
      conditions: [
        {
          left: { kind: 'indicator', indicator_key: 'ema_fast', output: 'value' },
          operator: 'cross_above',
          right: { kind: 'indicator', indicator_key: 'ema_slow', output: 'value' },
        },
      ],
    },
    exit_long: {
      logic: 'all',
      conditions: [
        {
          left: { kind: 'indicator', indicator_key: 'ema_fast', output: 'value' },
          operator: 'cross_below',
          right: { kind: 'indicator', indicator_key: 'ema_slow', output: 'value' },
        },
      ],
    },
  };
}

export function RuleBuilder({ value, indicatorCatalog, onChange }: RuleBuilderProps) {
  const indicatorOutputs = (key: string | undefined): string[] => {
    const cfg = value.indicators.find((i) => (i.alias || i.id) === key);
    const spec = indicatorCatalog.find((s) => s.id === cfg?.id);
    return spec?.outputs ?? ['value'];
  };

  const addIndicator = () => {
    const idx = value.indicators.length + 1;
    const nextInd: IndicatorConfig = {
      id: 'rsi',
      params: { period: 14 },
      alias: `ind_${idx}`,
    };
    onChange({ ...value, indicators: [...value.indicators, nextInd] });
  };

  const updateIndicator = (idx: number, patch: Partial<IndicatorConfig>) => {
    const updated = value.indicators.map((item, i) =>
      i === idx ? { ...item, ...patch } : item,
    );
    onChange({ ...value, indicators: updated });
  };

  const removeIndicator = (idx: number) => {
    if (value.indicators.length <= 1) return;
    onChange({
      ...value,
      indicators: value.indicators.filter((_, i) => i !== idx),
    });
  };

  const renderOperand = (
    op: RuleOperand,
    onUpdate: (next: RuleOperand) => void,
    labelPrefix: string,
  ) => (
    <div className="grid-2" style={{ gap: '0.35rem' }}>
      <select
        aria-label={`${labelPrefix} kind`}
        value={op.kind}
        onChange={(e) => {
          const kind = e.target.value as RuleOperand['kind'];
          if (kind === 'price') {
            onUpdate({ kind: 'price', field: 'close' });
          } else if (kind === 'constant') {
            onUpdate({ kind: 'constant', value: 50 });
          } else {
            const firstKey = value.indicators[0]?.alias || value.indicators[0]?.id || 'ema_fast';
            onUpdate({
              kind: 'indicator',
              indicator_key: firstKey,
              output: indicatorOutputs(firstKey)[0],
            });
          }
        }}
      >
        <option value="indicator">Indicator</option>
        <option value="price">Price Field</option>
        <option value="constant">Constant</option>
      </select>

      {op.kind === 'price' && (
        <select
          aria-label={`${labelPrefix} price field`}
          value={op.field ?? 'close'}
          onChange={(e) =>
            onUpdate({ ...op, field: e.target.value as RuleOperand['field'] })
          }
        >
          <option value="close">Close</option>
          <option value="open">Open</option>
          <option value="high">High</option>
          <option value="low">Low</option>
          <option value="volume">Volume</option>
        </select>
      )}

      {op.kind === 'constant' && (
        <input
          type="number"
          step="any"
          aria-label={`${labelPrefix} numeric constant`}
          value={op.value ?? 0}
          onChange={(e) => onUpdate({ ...op, value: Number(e.target.value) })}
        />
      )}

      {op.kind === 'indicator' && (
        <select
          aria-label={`${labelPrefix} indicator key`}
          value={`${op.indicator_key ?? ''}::${op.output ?? 'value'}`}
          onChange={(e) => {
            const [indicator_key, output] = e.target.value.split('::');
            onUpdate({ kind: 'indicator', indicator_key, output });
          }}
        >
          {value.indicators.map((ind) => {
            const key = ind.alias || ind.id;
            return indicatorOutputs(key).map((outName) => (
              <option key={`${key}::${outName}`} value={`${key}::${outName}`}>
                {key}.{outName}
              </option>
            ));
          })}
        </select>
      )}
    </div>
  );

  const renderConditionGroup = (
    title: string,
    groupKey: 'entry_long' | 'exit_long',
  ) => {
    const group = value[groupKey] ?? { logic: 'all' as const, conditions: [] };
    return (
      <div style={{ display: 'flex', flexDirection: 'column', gap: '0.45rem' }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
          <strong style={{ fontSize: '0.82rem' }}>{title}</strong>
          <select
            aria-label={`${title} logic`}
            value={group.logic}
            onChange={(e) =>
              onChange({
                ...value,
                [groupKey]: { ...group, logic: e.target.value as 'all' | 'any' },
              })
            }
          >
            <option value="all">Match ALL (AND)</option>
            <option value="any">Match ANY (OR)</option>
          </select>
        </div>

        {group.conditions.map((cond, idx) => (
          <div key={idx} className="rule-row">
            {renderOperand(
              cond.left,
              (left) => {
                const nextConds = group.conditions.map((c, i) =>
                  i === idx ? { ...c, left } : c,
                );
                onChange({ ...value, [groupKey]: { ...group, conditions: nextConds } });
              },
              `${title} rule ${idx + 1} left`,
            )}

            <select
              aria-label={`${title} rule ${idx + 1} operator`}
              value={cond.operator}
              onChange={(e) => {
                const operator = e.target.value as RuleCondition['operator'];
                const nextConds = group.conditions.map((c, i) =>
                  i === idx ? { ...c, operator } : c,
                );
                onChange({ ...value, [groupKey]: { ...group, conditions: nextConds } });
              }}
            >
              {OPERATORS.map((op) => (
                <option key={op.value} value={op.value}>
                  {op.label}
                </option>
              ))}
            </select>

            {renderOperand(
              cond.right,
              (right) => {
                const nextConds = group.conditions.map((c, i) =>
                  i === idx ? { ...c, right } : c,
                );
                onChange({ ...value, [groupKey]: { ...group, conditions: nextConds } });
              },
              `${title} rule ${idx + 1} right`,
            )}

            {group.conditions.length > 1 && (
              <button
                type="button"
                className="btn"
                onClick={() =>
                  onChange({
                    ...value,
                    [groupKey]: {
                      ...group,
                      conditions: group.conditions.filter((_, i) => i !== idx),
                    },
                  })
                }
              >
                Remove Condition
              </button>
            )}
          </div>
        ))}

        <button
          type="button"
          className="btn"
          onClick={() => {
            const firstKey = value.indicators[0]?.alias || value.indicators[0]?.id || 'ema_fast';
            const nextCond: RuleCondition = {
              left: { kind: 'price', field: 'close' },
              operator: 'gt',
              right: {
                kind: 'indicator',
                indicator_key: firstKey,
                output: indicatorOutputs(firstKey)[0],
              },
            };
            onChange({
              ...value,
              [groupKey]: {
                ...group,
                conditions: [...group.conditions, nextCond],
              },
            });
          }}
        >
          + Add {title} Condition
        </button>
      </div>
    );
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '0.75rem' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
        <strong style={{ fontSize: '0.82rem' }}>Rule Indicators</strong>
        <button type="button" className="btn" onClick={addIndicator}>
          + Indicator
        </button>
      </div>

      {value.indicators.map((ind, idx) => {
        const spec = indicatorCatalog.find((s) => s.id === ind.id);
        return (
          <div key={idx} className="rule-row">
            <div className="grid-2">
              <div className="field">
                <label>Alias</label>
                <input
                  type="text"
                  value={ind.alias ?? ''}
                  required
                  onChange={(e) => updateIndicator(idx, { alias: e.target.value })}
                />
              </div>
              <div className="field">
                <label>Type</label>
                <select
                  value={ind.id}
                  onChange={(e) => {
                    const nextSpec = indicatorCatalog.find((s) => s.id === e.target.value);
                    const defaults: Record<string, number | string> = {};
                    nextSpec?.params.forEach((p) => {
                      defaults[p.name] = p.default;
                    });
                    updateIndicator(idx, { id: e.target.value, params: defaults });
                  }}
                >
                  {indicatorCatalog.map((s) => (
                    <option key={s.id} value={s.id}>
                      {s.id.toUpperCase()}
                    </option>
                  ))}
                </select>
              </div>
            </div>

            <div className="grid-2">
              {spec?.params.map((p) => (
                <div key={p.name} className="field">
                  <label>{p.label}</label>
                  {p.options ? (
                    <select
                      value={String(ind.params[p.name] ?? p.default)}
                      onChange={(e) =>
                        updateIndicator(idx, {
                          params: { ...ind.params, [p.name]: e.target.value },
                        })
                      }
                    >
                      {p.options.map((opt) => (
                        <option key={opt} value={opt}>
                          {opt}
                        </option>
                      ))}
                    </select>
                  ) : (
                    <input
                      type="number"
                      min={p.min_value ?? undefined}
                      max={p.max_value ?? undefined}
                      step={p.step ?? 1}
                      value={Number(ind.params[p.name] ?? p.default)}
                      onChange={(e) =>
                        updateIndicator(idx, {
                          params: { ...ind.params, [p.name]: Number(e.target.value) },
                        })
                      }
                    />
                  )}
                </div>
              ))}
            </div>

            {value.indicators.length > 1 && (
              <button type="button" className="btn" onClick={() => removeIndicator(idx)}>
                Remove Indicator
              </button>
            )}
          </div>
        );
      })}

      {renderConditionGroup('Entry Long', 'entry_long')}
      {renderConditionGroup('Exit Long', 'exit_long')}
    </div>
  );
}
