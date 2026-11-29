"""Strategy registry and orchestration for backtests, comparisons, and parameter sweeps."""

from __future__ import annotations

import importlib.util
import inspect
import itertools
from pathlib import Path
from typing import Any

import pandas as pd

from backend.models.backtest import BacktestConfig, IndicatorConfig, IndicatorSeriesOutput
from backend.models.strategy import (
    BacktestCompareRequest,
    BacktestCompareResponse,
    BacktestRunRequest,
    BacktestRunResponse,
    ComparedRunResult,
    CustomRuleDefinition,
    IndicatorComputeRequest,
    IndicatorComputeResponse,
    ParameterSweepRequest,
    ParameterSweepResponse,
    StrategySpec,
    SweepResultEntry,
)
from backend.services.backtester import (
    BacktestValidationError,
    EventDrivenBacktester,
    VectorizedBacktester,
)
from backend.services.indicators import (
    bars_to_dataframe,
    compute_indicator_series,
    compute_indicators,
    compute_indicators_map,
)
from backend.services.market_data import MarketDataService
from strategies.base import (
    BaseStrategy,
    StrategyNotFoundError,
    StrategyValidationError,
)
from strategies.presets import BUILTIN_STRATEGIES
from strategies.rule_engine import CustomRuleStrategy

_RESERVED_STRATEGY_FILES = {"__init__.py", "base.py", "presets.py", "rule_engine.py"}


class StrategyRegistry:
    """Discovers and resolves built-in, plugin (.py), and custom rule strategies."""

    def __init__(self, strategies_dir: Path | None = None) -> None:
        self._strategies: dict[str, BaseStrategy] = dict(BUILTIN_STRATEGIES)
        if strategies_dir is not None and strategies_dir.exists():
            self._discover_plugins(strategies_dir)

    def _discover_plugins(self, strategies_dir: Path) -> None:
        for file_path in sorted(strategies_dir.glob("*.py")):
            if file_path.name in _RESERVED_STRATEGY_FILES or file_path.name.startswith("_"):
                continue
            spec = importlib.util.spec_from_file_location(
                f"strategies.{file_path.stem}", file_path
            )
            if spec is None or spec.loader is None:
                continue
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            for _, obj in inspect.getmembers(module, inspect.isclass):
                if (
                    issubclass(obj, BaseStrategy)
                    and obj is not BaseStrategy
                    and obj.__module__ == module.__name__
                ):
                    instance = obj()
                    self._strategies[instance.spec.id] = instance

    def list_specs(self) -> list[StrategySpec]:
        """Return metadata for all preset, plugin, and custom rule strategies."""
        specs = [s.spec for s in self._strategies.values()]
        specs.append(CustomRuleStrategy.spec)
        return specs

    def get_spec(self, strategy_id: str) -> StrategySpec:
        """Return StrategySpec by ID or raise StrategyNotFoundError."""
        clean_id = strategy_id.strip().lower()
        if clean_id == CustomRuleStrategy.spec.id:
            return CustomRuleStrategy.spec
        strategy = self._strategies.get(clean_id)
        if strategy is None:
            raise StrategyNotFoundError(f"Strategy '{strategy_id}' not found.")
        return strategy.spec

    def resolve(
        self,
        strategy_id: str,
        params: dict[str, Any] | None = None,
        custom_rules: CustomRuleDefinition | None = None,
    ) -> tuple[BaseStrategy, dict[str, Any]]:
        """Instantiate/fetch strategy and validate parameters."""
        clean_id = strategy_id.strip().lower()
        if clean_id == CustomRuleStrategy.spec.id:
            if custom_rules is None:
                raise StrategyValidationError(
                    "custom_rules payload is required when strategy_id is 'custom_rules'."
                )
            strategy: BaseStrategy = CustomRuleStrategy(custom_rules)
            return strategy, {}

        strategy_obj = self._strategies.get(clean_id)
        if strategy_obj is None:
            raise StrategyNotFoundError(f"Strategy '{strategy_id}' not found.")
        validated_params = strategy_obj.validate_params(params)
        return strategy_obj, validated_params


class StrategyRunnerService:
    """High-level service coordinating market data, indicators, strategies, and backtesters."""

    def __init__(
        self,
        market_data_service: MarketDataService,
        registry: StrategyRegistry,
    ) -> None:
        self.market_data = market_data_service
        self.registry = registry
        self.event_backtester = EventDrivenBacktester()
        self.vector_backtester = VectorizedBacktester()

    def compute_indicators_for_symbol(
        self, req: IndicatorComputeRequest
    ) -> IndicatorComputeResponse:
        """Fetch OHLCV bars and compute requested causal indicators."""
        ohlcv = self.market_data.fetch_ohlcv(
            symbol=req.symbol,
            interval=req.interval,
            start=req.start,
            end=req.end,
            adjusted=req.adjusted,
            warmup_bars=req.warmup_bars,
            refresh=req.refresh,
        )
        computed = (
            compute_indicators(ohlcv.bars, req.indicators)
            if req.indicators
            else []
        )
        return IndicatorComputeResponse(
            symbol=ohlcv.symbol,
            interval=ohlcv.interval,
            start=ohlcv.start,
            end=ohlcv.end,
            warmup_bars=ohlcv.warmup_bars,
            bars=ohlcv.bars,
            indicators=computed,
        )

    def run_backtest(self, req: BacktestRunRequest) -> BacktestRunResponse:
        """Execute a full strategy backtest over the specified symbol and time window."""
        strategy, params = self.registry.resolve(
            req.strategy_id, req.params, req.custom_rules
        )
        needed_warmup = self._compute_needed_warmup(
            strategy=strategy,
            params=params,
            config=req.config,
            auto_warmup=req.auto_warmup,
        )

        ohlcv = self.market_data.fetch_ohlcv(
            symbol=req.symbol,
            interval=req.interval,
            start=req.start,
            end=req.end,
            adjusted=req.adjusted,
            warmup_bars=needed_warmup,
            refresh=req.refresh,
        )
        self._ensure_evaluatable(ohlcv.bar_count, ohlcv.warmup_bars)

        df = bars_to_dataframe(ohlcv.bars)
        strategy_ind_configs = strategy.indicator_configs(params)
        merged_configs = self._merge_indicator_configs(
            df, strategy_ind_configs, req.extra_indicators
        )
        ind_outputs = (
            compute_indicators(ohlcv.bars, merged_configs)
            if merged_configs
            else []
        )
        ind_map = (
            compute_indicators_map(df, strategy_ind_configs)
            if strategy_ind_configs
            else {}
        )

        signals = strategy.generate_signals(
            df=df,
            indicators=ind_map,
            params=params,
            allow_short=req.config.allow_short,
        )

        resolved_cfg = req.config.model_copy(
            update={
                "warmup_bars": ohlcv.warmup_bars,
                "interval": ohlcv.interval,
            }
        )
        backtester = (
            self.vector_backtester
            if req.engine == "vectorized"
            else self.event_backtester
        )
        result = backtester.run(ohlcv.bars, signals, resolved_cfg)

        return BacktestRunResponse(
            symbol=ohlcv.symbol,
            interval=ohlcv.interval,
            start=ohlcv.start,
            end=ohlcv.end,
            strategy_id=strategy.spec.id,
            strategy_name=strategy.spec.name,
            params=params,
            bars=ohlcv.bars,
            indicators=ind_outputs,
            signals=signals,
            result=result,
        )

    def compare_strategies(
        self, req: BacktestCompareRequest
    ) -> BacktestCompareResponse:
        """Evaluate multiple strategies side-by-side on the exact same market window."""
        resolved_runs: list[tuple[str, BaseStrategy, dict[str, Any], str]] = []
        max_warmup = req.config.warmup_bars

        for idx, item in enumerate(req.runs):
            strategy, params = self.registry.resolve(
                item.strategy_id, item.params, item.custom_rules
            )
            needed = self._compute_needed_warmup(
                strategy=strategy,
                params=params,
                config=req.config,
                auto_warmup=req.auto_warmup,
            )
            max_warmup = max(max_warmup, needed)
            label = item.label or f"{strategy.spec.name} #{idx + 1}"
            resolved_runs.append((label, strategy, params, item.engine))

        ohlcv = self.market_data.fetch_ohlcv(
            symbol=req.symbol,
            interval=req.interval,
            start=req.start,
            end=req.end,
            adjusted=req.adjusted,
            warmup_bars=max_warmup,
            refresh=req.refresh,
        )
        self._ensure_evaluatable(ohlcv.bar_count, ohlcv.warmup_bars)

        df = bars_to_dataframe(ohlcv.bars)
        resolved_cfg = req.config.model_copy(
            update={
                "warmup_bars": ohlcv.warmup_bars,
                "interval": ohlcv.interval,
            }
        )

        compared: list[ComparedRunResult] = []
        for label, strategy, params, engine in resolved_runs:
            ind_configs = strategy.indicator_configs(params)
            ind_map = (
                compute_indicators_map(df, ind_configs) if ind_configs else {}
            )
            signals = strategy.generate_signals(
                df=df,
                indicators=ind_map,
                params=params,
                allow_short=resolved_cfg.allow_short,
            )
            backtester = (
                self.vector_backtester
                if engine == "vectorized"
                else self.event_backtester
            )
            result = backtester.run(ohlcv.bars, signals, resolved_cfg)
            compared.append(
                ComparedRunResult(
                    label=label,
                    strategy_id=strategy.spec.id,
                    strategy_name=strategy.spec.name,
                    params=params,
                    result=result,
                )
            )

        return BacktestCompareResponse(
            symbol=ohlcv.symbol,
            interval=ohlcv.interval,
            start=ohlcv.start,
            end=ohlcv.end,
            warmup_bars=ohlcv.warmup_bars,
            runs=compared,
        )

    def run_parameter_sweep(
        self, req: ParameterSweepRequest
    ) -> ParameterSweepResponse:
        """Execute a grid search over strategy parameters and rank results."""
        if req.strategy_id.strip().lower() == CustomRuleStrategy.spec.id:
            raise StrategyValidationError(
                "Parameter sweeps are only supported for parameterized preset/plugin strategies."
            )

        # Verify requested grid keys exist on the strategy before expanding combinations.
        spec = self.registry.get_spec(req.strategy_id)
        allowed_params = {p.name for p in spec.params}
        unknown_keys = set(req.param_grid.keys()) - allowed_params
        if unknown_keys:
            raise StrategyValidationError(
                f"Unknown parameters in param_grid for '{spec.id}': {sorted(unknown_keys)}"
            )

        grid_keys = list(req.param_grid.keys())
        value_lists: list[list[Any]] = []
        total = 1
        for key in grid_keys:
            vals = req.param_grid[key]
            if not vals:
                raise StrategyValidationError(
                    f"param_grid['{key}'] cannot be empty."
                )
            total *= len(vals)
            if total > req.max_combinations:
                raise StrategyValidationError(
                    f"Parameter grid exceeds max_combinations ({req.max_combinations})."
                )
            value_lists.append(vals)

        candidates: list[tuple[BaseStrategy, dict[str, Any]]] = []
        max_warmup = req.config.warmup_bars
        last_err: str | None = None
        for combo in itertools.product(*value_lists):
            merged = dict(req.base_params)
            for k, v in zip(grid_keys, combo):
                merged[k] = v
            try:
                strategy, validated = self.registry.resolve(req.strategy_id, merged)
            except StrategyValidationError as exc:
                last_err = str(exc)
                continue
            candidates.append((strategy, validated))
            needed = self._compute_needed_warmup(
                strategy=strategy,
                params=validated,
                config=req.config,
                auto_warmup=req.auto_warmup,
            )
            max_warmup = max(max_warmup, needed)

        if not candidates:
            raise StrategyValidationError(
                last_err or "No valid parameter combinations found in param_grid."
            )

        # Validate vectorized engine compatibility before fetching data.
        if req.engine == "vectorized":
            if any(
                v is not None
                for v in (
                    req.config.stop_loss_pct,
                    req.config.take_profit_pct,
                    req.config.trailing_stop_pct,
                )
            ):
                raise BacktestValidationError(
                    "Vectorized sweep does not support stop_loss/take_profit/trailing_stop; use engine='event_driven'."
                )
            if req.config.position_sizing != "percent_equity":
                raise BacktestValidationError(
                    "Vectorized sweep only supports 'percent_equity' sizing; use engine='event_driven'."
                )

        ohlcv = self.market_data.fetch_ohlcv(
            symbol=req.symbol,
            interval=req.interval,
            start=req.start,
            end=req.end,
            adjusted=req.adjusted,
            warmup_bars=max_warmup,
            refresh=req.refresh,
        )
        self._ensure_evaluatable(ohlcv.bar_count, ohlcv.warmup_bars)

        df = bars_to_dataframe(ohlcv.bars)
        resolved_cfg = req.config.model_copy(
            update={
                "warmup_bars": ohlcv.warmup_bars,
                "interval": ohlcv.interval,
            }
        )
        backtester = (
            self.vector_backtester
            if req.engine == "vectorized"
            else self.event_backtester
        )

        scored: list[tuple[dict[str, Any], Any]] = []
        for strategy, validated in candidates:
            ind_configs = strategy.indicator_configs(validated)
            ind_map = (
                compute_indicators_map(df, ind_configs) if ind_configs else {}
            )
            signals = strategy.generate_signals(
                df=df,
                indicators=ind_map,
                params=validated,
                allow_short=resolved_cfg.allow_short,
            )
            res = backtester.run(ohlcv.bars, signals, resolved_cfg)
            scored.append((validated, res.metrics))

        def _sort_key(item: tuple[dict[str, Any], Any]) -> tuple[int, float]:
            val = getattr(item[1], req.sort_by)
            if val is None:
                return (0, float("-inf"))
            return (1, float(val))

        scored.sort(key=_sort_key, reverse=True)

        ranked = [
            SweepResultEntry(rank=idx + 1, params=p, metrics=m)
            for idx, (p, m) in enumerate(scored)
        ]

        return ParameterSweepResponse(
            symbol=ohlcv.symbol,
            interval=ohlcv.interval,
            start=ohlcv.start,
            end=ohlcv.end,
            strategy_id=req.strategy_id.strip().lower(),
            engine=req.engine,
            sort_by=req.sort_by,
            total_combinations=len(ranked),
            results=ranked,
        )

    @staticmethod
    def _compute_needed_warmup(
        *,
        strategy: BaseStrategy,
        params: dict[str, Any],
        config: BacktestConfig,
        auto_warmup: bool,
    ) -> int:
        if not auto_warmup:
            return config.warmup_bars
        needed = max(config.warmup_bars, strategy.required_warmup_bars(params))
        if config.position_sizing == "atr_risk":
            needed = max(needed, config.atr_period + 1)
        return min(needed, 1000)

    @staticmethod
    def _ensure_evaluatable(bar_count: int, warmup_bars: int) -> None:
        if bar_count == 0:
            raise BacktestValidationError(
                "No OHLCV bars were returned for the requested symbol and date range."
            )
        if warmup_bars >= bar_count:
            raise BacktestValidationError(
                "No evaluation bars remain in the selected [start, end] range after warmup."
            )

    @staticmethod
    def _merge_indicator_configs(
        df: pd.DataFrame,
        primary: list[IndicatorConfig],
        extras: list[IndicatorConfig],
    ) -> list[IndicatorConfig]:
        merged = list(primary)
        seen_keys: set[str] = set()
        for cfg in primary:
            key, _, _, _ = compute_indicator_series(df, cfg)
            seen_keys.add(key)

        for cfg in extras:
            key, _, _, _ = compute_indicator_series(df, cfg)
            if key not in seen_keys:
                seen_keys.add(key)
                merged.append(cfg)
        return merged
