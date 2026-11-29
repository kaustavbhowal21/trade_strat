"""Base strategy contract and shared parameter validation."""

from __future__ import annotations

import math
from abc import ABC, abstractmethod
from typing import Any

import pandas as pd

from backend.models.backtest import IndicatorConfig
from backend.models.strategy import StrategySpec


class StrategyValidationError(ValueError):
    """Raised when strategy parameters or custom rules are invalid."""


class StrategyNotFoundError(LookupError):
    """Raised when a requested strategy_id does not exist."""


class BaseStrategy(ABC):
    """Abstract interface implemented by all built-in and plugin strategies."""

    spec: StrategySpec

    def validate_params(self, raw_params: dict[str, Any] | None = None) -> dict[str, Any]:
        """Validate and coerce parameters against spec defaults and bounds."""
        raw = raw_params or {}
        allowed = {p.name for p in self.spec.params}
        unknown = set(raw.keys()) - allowed
        if unknown:
            raise StrategyValidationError(
                f"Unknown parameters for strategy '{self.spec.id}': {sorted(unknown)}"
            )

        resolved: dict[str, Any] = {}
        for p in self.spec.params:
            val = raw.get(p.name, p.default)
            if p.param_type == "int":
                if isinstance(val, bool):
                    raise StrategyValidationError(
                        f"Parameter '{p.name}' must be an integer."
                    )
                try:
                    num = int(val)
                except (TypeError, ValueError) as exc:
                    raise StrategyValidationError(
                        f"Parameter '{p.name}' must be an integer."
                    ) from exc
                if p.min_value is not None and num < p.min_value:
                    raise StrategyValidationError(
                        f"Parameter '{p.name}' must be >= {int(p.min_value)}."
                    )
                if p.max_value is not None and num > p.max_value:
                    raise StrategyValidationError(
                        f"Parameter '{p.name}' must be <= {int(p.max_value)}."
                    )
                resolved[p.name] = num
            elif p.param_type == "float":
                if isinstance(val, bool):
                    raise StrategyValidationError(
                        f"Parameter '{p.name}' must be a number."
                    )
                try:
                    fnum = float(val)
                except (TypeError, ValueError) as exc:
                    raise StrategyValidationError(
                        f"Parameter '{p.name}' must be a number."
                    ) from exc
                if not math.isfinite(fnum):
                    raise StrategyValidationError(
                        f"Parameter '{p.name}' must be finite."
                    )
                if p.min_value is not None and fnum < p.min_value:
                    raise StrategyValidationError(
                        f"Parameter '{p.name}' must be >= {p.min_value}."
                    )
                if p.max_value is not None and fnum > p.max_value:
                    raise StrategyValidationError(
                        f"Parameter '{p.name}' must be <= {p.max_value}."
                    )
                resolved[p.name] = fnum
            elif p.param_type == "bool":
                if isinstance(val, bool):
                    resolved[p.name] = val
                elif isinstance(val, str) and val.strip().lower() in ("true", "false"):
                    resolved[p.name] = val.strip().lower() == "true"
                else:
                    raise StrategyValidationError(
                        f"Parameter '{p.name}' must be a boolean."
                    )
            else:
                sval = str(val).strip().lower()
                if p.options and sval not in p.options:
                    raise StrategyValidationError(
                        f"Parameter '{p.name}' must be one of {p.options}."
                    )
                resolved[p.name] = sval

        return resolved

    @abstractmethod
    def required_warmup_bars(self, params: dict[str, Any]) -> int:
        """Return number of pre-start bars required for indicators to stabilize."""

    @abstractmethod
    def indicator_configs(self, params: dict[str, Any]) -> list[IndicatorConfig]:
        """Return indicators required and visualized by this strategy."""

    @abstractmethod
    def generate_signals(
        self,
        df: pd.DataFrame,
        indicators: dict[str, dict[str, pd.Series]],
        params: dict[str, Any],
        allow_short: bool,
    ) -> list[int | None]:
        """Return causal target signal per bar (1=long, -1=short, 0=flat, None=hold)."""
