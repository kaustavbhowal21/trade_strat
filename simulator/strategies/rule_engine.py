"""Declarative custom rule strategy evaluator (DSL -> causal signals)."""

from __future__ import annotations

import math
from typing import Any

import numpy as np
import pandas as pd

from backend.models.backtest import IndicatorConfig
from backend.models.strategy import (
    CustomRuleDefinition,
    RuleCondition,
    RuleGroup,
    RuleOperand,
    StrategySpec,
)
from backend.services.indicators import (
    INDICATOR_CATALOG,
    IndicatorValidationError,
    compute_indicator_series,
    default_indicator_key,
)
from strategies.base import BaseStrategy, StrategyValidationError


class CustomRuleStrategy(BaseStrategy):
    """Evaluates user-defined JSON entry/exit rule groups against OHLCV & indicators."""

    spec = StrategySpec(
        id="custom_rules",
        name="Custom Rule Builder",
        category="custom",
        description="Build custom multi-indicator entry and exit strategies using AND/OR conditions and crossover operators.",
        supports_short=True,
        params=[],
        default_indicators=[],
    )

    def __init__(self, definition: CustomRuleDefinition) -> None:
        self.definition = definition
        self._key_map = self._validate_definition(definition)

    def _validate_definition(
        self, definition: CustomRuleDefinition
    ) -> dict[str, tuple[str, list[str]]]:
        if not definition.entry_long.conditions:
            raise StrategyValidationError(
                "custom_rules.entry_long must contain at least one condition."
            )

        key_outputs: dict[str, tuple[str, list[str]]] = {}
        for cfg in definition.indicators:
            ind_id = cfg.id.strip().lower()
            spec = INDICATOR_CATALOG.get(ind_id)
            if spec is None:
                raise StrategyValidationError(
                    f"Unsupported indicator '{cfg.id}' in custom_rules."
                )
            # Validate indicator params via compute_indicator_series on empty df.
            empty_df = pd.DataFrame(
                columns=["timestamp", "time", "open", "high", "low", "close", "volume"]
            )
            try:
                key, resolved_spec, _, _ = compute_indicator_series(empty_df, cfg)
            except IndicatorValidationError as exc:
                raise StrategyValidationError(str(exc)) from exc
            if key in key_outputs:
                raise StrategyValidationError(
                    f"Duplicate indicator key '{key}' in custom_rules."
                )
            key_outputs[key] = (resolved_spec.id, resolved_spec.outputs)

        for group in (
            definition.entry_long,
            definition.exit_long,
            definition.entry_short,
            definition.exit_short,
        ):
            if group is None:
                continue
            for cond in group.conditions:
                self._validate_operand(cond.left, key_outputs)
                self._validate_operand(cond.right, key_outputs)

        return key_outputs

    @staticmethod
    def _validate_operand(
        op: RuleOperand, key_outputs: dict[str, tuple[str, list[str]]]
    ) -> None:
        if op.kind == "price":
            if op.field not in ("open", "high", "low", "close", "volume"):
                raise StrategyValidationError(
                    "Price operand requires field in {open, high, low, close, volume}."
                )
        elif op.kind == "constant":
            if op.value is None or not math.isfinite(op.value):
                raise StrategyValidationError(
                    "Constant operand requires a finite numeric 'value'."
                )
        elif op.kind == "indicator":
            if not op.indicator_key or op.indicator_key not in key_outputs:
                raise StrategyValidationError(
                    f"Indicator operand references unknown key '{op.indicator_key}'. "
                    f"Declared keys: {sorted(key_outputs.keys())}"
                )
            _, outputs = key_outputs[op.indicator_key]
            if op.output not in outputs:
                raise StrategyValidationError(
                    f"Indicator '{op.indicator_key}' has outputs {outputs}, not '{op.output}'."
                )

    def required_warmup_bars(self, params: dict[str, Any]) -> int:
        max_period = 0
        for cfg in self.definition.indicators:
            p = cfg.params or {}
            for key in ("period", "slow", "k_period"):
                if key in p:
                    try:
                        max_period = max(max_period, int(p[key]))
                    except (TypeError, ValueError):
                        pass
            if cfg.id.lower() == "macd":
                max_period = max(
                    max_period,
                    int(p.get("slow", 26)) + int(p.get("signal", 9)),
                )
            elif cfg.id.lower() in ("sma", "ema", "wma", "bollinger", "roc", "volume_sma"):
                max_period = max(max_period, int(p.get("period", 20)))
            elif cfg.id.lower() in ("rsi", "atr"):
                max_period = max(max_period, int(p.get("period", 14)) + 2)
            elif cfg.id.lower() == "supertrend":
                max_period = max(max_period, int(p.get("period", 10)) + 5)
            elif cfg.id.lower() == "stochastic":
                max_period = max(
                    max_period,
                    int(p.get("k_period", 14))
                    + int(p.get("smooth_k", 3))
                    + int(p.get("d_period", 3)),
                )
        return max_period

    def indicator_configs(self, params: dict[str, Any]) -> list[IndicatorConfig]:
        # Normalize keys so computed indicators always match operand indicator_key.
        normalized: list[IndicatorConfig] = []
        empty_df = pd.DataFrame(
            columns=["timestamp", "time", "open", "high", "low", "close", "volume"]
        )
        for cfg in self.definition.indicators:
            key, _, resolved_params, _ = compute_indicator_series(empty_df, cfg)
            normalized.append(
                IndicatorConfig(
                    id=cfg.id.strip().lower(),
                    params=resolved_params,
                    alias=cfg.alias or key or default_indicator_key(cfg.id, resolved_params),
                )
            )
        return normalized

    def generate_signals(
        self,
        df: pd.DataFrame,
        indicators: dict[str, dict[str, pd.Series]],
        params: dict[str, Any],
        allow_short: bool,
    ) -> list[int | None]:
        n = len(df)
        if n == 0:
            return []

        entry_long = self._eval_group(self.definition.entry_long, df, indicators)
        exit_long = (
            self._eval_group(self.definition.exit_long, df, indicators)
            if self.definition.exit_long and self.definition.exit_long.conditions
            else np.zeros(n, dtype=bool)
        )
        entry_short = (
            self._eval_group(self.definition.entry_short, df, indicators)
            if self.definition.entry_short and self.definition.entry_short.conditions
            else np.zeros(n, dtype=bool)
        )
        exit_short = (
            self._eval_group(self.definition.exit_short, df, indicators)
            if self.definition.exit_short and self.definition.exit_short.conditions
            else np.zeros(n, dtype=bool)
        )

        signals: list[int | None] = []
        state = 0
        for i in range(n):
            el = bool(entry_long[i])
            xl = bool(exit_long[i])
            raw_es = bool(entry_short[i])
            es = raw_es if allow_short else False
            xs = bool(exit_short[i]) if allow_short else False

            if state == 0:
                if el:
                    state = 1
                    signals.append(1)
                elif es:
                    state = -1
                    signals.append(-1)
                else:
                    signals.append(None)
            elif state == 1:
                if es:
                    state = -1
                    signals.append(-1)
                elif xl or (not allow_short and raw_es):
                    state = 0
                    signals.append(0)
                else:
                    signals.append(None)
            else:  # state == -1
                if el:
                    state = 1
                    signals.append(1)
                elif xs:
                    state = 0
                    signals.append(0)
                else:
                    signals.append(None)

        return signals

    def _eval_group(
        self,
        group: RuleGroup,
        df: pd.DataFrame,
        indicators: dict[str, dict[str, pd.Series]],
    ) -> np.ndarray:
        n = len(df)
        if not group.conditions:
            return np.zeros(n, dtype=bool)

        masks = [
            self._eval_condition(cond, df, indicators)
            for cond in group.conditions
        ]
        result = masks[0].copy()
        for mask in masks[1:]:
            if group.logic == "all":
                result &= mask
            else:
                result |= mask
        return result

    def _eval_condition(
        self,
        cond: RuleCondition,
        df: pd.DataFrame,
        indicators: dict[str, dict[str, pd.Series]],
    ) -> np.ndarray:
        left = self._resolve_operand_array(cond.left, df, indicators)
        right = self._resolve_operand_array(cond.right, df, indicators)

        valid = np.isfinite(left) & np.isfinite(right)
        out = np.zeros(len(df), dtype=bool)

        op = cond.operator
        if op == "gt":
            out[valid] = left[valid] > right[valid]
        elif op == "gte":
            out[valid] = left[valid] >= right[valid]
        elif op == "lt":
            out[valid] = left[valid] < right[valid]
        elif op == "lte":
            out[valid] = left[valid] <= right[valid]
        elif op == "cross_above":
            if len(df) > 1:
                prev_valid = valid[:-1] & valid[1:]
                cross = (left[:-1] <= right[:-1]) & (left[1:] > right[1:])
                hit_indices = np.flatnonzero(prev_valid & cross) + 1
                out[hit_indices] = True
        elif op == "cross_below":
            if len(df) > 1:
                prev_valid = valid[:-1] & valid[1:]
                cross = (left[:-1] >= right[:-1]) & (left[1:] < right[1:])
                hit_indices = np.flatnonzero(prev_valid & cross) + 1
                out[hit_indices] = True

        return out

    @staticmethod
    def _resolve_operand_array(
        op: RuleOperand,
        df: pd.DataFrame,
        indicators: dict[str, dict[str, pd.Series]],
    ) -> np.ndarray:
        if op.kind == "price":
            assert op.field is not None
            return df[op.field].to_numpy(dtype=float)
        if op.kind == "constant":
            assert op.value is not None
            return np.full(len(df), float(op.value), dtype=float)
        assert op.indicator_key is not None
        return indicators[op.indicator_key][op.output].to_numpy(dtype=float)
