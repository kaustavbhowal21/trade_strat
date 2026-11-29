"""Built-in classic quantitative trading strategy presets."""

from __future__ import annotations

from typing import Any

import pandas as pd

from backend.models.backtest import IndicatorConfig
from backend.models.strategy import StrategyParamSpec, StrategySpec
from strategies.base import BaseStrategy, StrategyValidationError


class MACrossoverStrategy(BaseStrategy):
    """Dual moving average crossover (trend following)."""

    spec = StrategySpec(
        id="ma_crossover",
        name="Moving Average Crossover",
        category="trend",
        description="Goes long when the fast moving average exceeds the slow moving average, and exits/shorts on the inverse cross.",
        supports_short=True,
        params=[
            StrategyParamSpec(
                name="ma_type",
                label="MA Type",
                param_type="string",
                default="ema",
                options=["sma", "ema", "wma"],
                description="Moving average smoothing algorithm.",
            ),
            StrategyParamSpec(
                name="fast_period",
                label="Fast Period",
                param_type="int",
                default=12,
                min_value=2,
                max_value=300,
                step=1,
            ),
            StrategyParamSpec(
                name="slow_period",
                label="Slow Period",
                param_type="int",
                default=26,
                min_value=3,
                max_value=500,
                step=1,
            ),
        ],
        default_indicators=[
            IndicatorConfig(id="ema", params={"period": 12}, alias="fast_ma"),
            IndicatorConfig(id="ema", params={"period": 26}, alias="slow_ma"),
        ],
    )

    def validate_params(self, raw_params: dict[str, Any] | None = None) -> dict[str, Any]:
        params = super().validate_params(raw_params)
        if params["fast_period"] >= params["slow_period"]:
            raise StrategyValidationError(
                "fast_period must be strictly smaller than slow_period."
            )
        return params

    def required_warmup_bars(self, params: dict[str, Any]) -> int:
        return int(params["slow_period"])

    def indicator_configs(self, params: dict[str, Any]) -> list[IndicatorConfig]:
        return [
            IndicatorConfig(
                id=params["ma_type"],
                params={"period": params["fast_period"]},
                alias="fast_ma",
            ),
            IndicatorConfig(
                id=params["ma_type"],
                params={"period": params["slow_period"]},
                alias="slow_ma",
            ),
        ]

    def generate_signals(
        self,
        df: pd.DataFrame,
        indicators: dict[str, dict[str, pd.Series]],
        params: dict[str, Any],
        allow_short: bool,
    ) -> list[int | None]:
        fast = indicators["fast_ma"]["value"].to_numpy(dtype=float)
        slow = indicators["slow_ma"]["value"].to_numpy(dtype=float)
        signals: list[int | None] = []
        for f, s in zip(fast, slow):
            if pd.isna(f) or pd.isna(s):
                signals.append(None)
            elif f > s:
                signals.append(1)
            elif f < s:
                signals.append(-1 if allow_short else 0)
            else:
                signals.append(None)
        return signals


class RSIMeanReversionStrategy(BaseStrategy):
    """RSI oversold/overbought mean reversion oscillator strategy."""

    spec = StrategySpec(
        id="rsi_mean_reversion",
        name="RSI Mean Reversion",
        category="mean_reversion",
        description="Enters long when RSI drops below oversold and exits or reverses when RSI reaches overbought (or optional midline).",
        supports_short=True,
        params=[
            StrategyParamSpec(
                name="period",
                label="RSI Period",
                param_type="int",
                default=14,
                min_value=2,
                max_value=200,
                step=1,
            ),
            StrategyParamSpec(
                name="oversold",
                label="Oversold Threshold",
                param_type="float",
                default=30.0,
                min_value=5.0,
                max_value=49.0,
                step=1.0,
            ),
            StrategyParamSpec(
                name="overbought",
                label="Overbought Threshold",
                param_type="float",
                default=70.0,
                min_value=51.0,
                max_value=95.0,
                step=1.0,
            ),
            StrategyParamSpec(
                name="use_midline_exit",
                label="Exit at Midline",
                param_type="bool",
                default=False,
            ),
            StrategyParamSpec(
                name="midline",
                label="Midline Level",
                param_type="float",
                default=50.0,
                min_value=20.0,
                max_value=80.0,
                step=1.0,
            ),
        ],
        default_indicators=[
            IndicatorConfig(id="rsi", params={"period": 14}, alias="rsi_main"),
        ],
    )

    def validate_params(self, raw_params: dict[str, Any] | None = None) -> dict[str, Any]:
        params = super().validate_params(raw_params)
        if params["oversold"] >= params["overbought"]:
            raise StrategyValidationError(
                "oversold threshold must be strictly less than overbought threshold."
            )
        return params

    def required_warmup_bars(self, params: dict[str, Any]) -> int:
        return int(params["period"]) + 2

    def indicator_configs(self, params: dict[str, Any]) -> list[IndicatorConfig]:
        return [
            IndicatorConfig(
                id="rsi",
                params={"period": params["period"]},
                alias="rsi_main",
            )
        ]

    def generate_signals(
        self,
        df: pd.DataFrame,
        indicators: dict[str, dict[str, pd.Series]],
        params: dict[str, Any],
        allow_short: bool,
    ) -> list[int | None]:
        rsi = indicators["rsi_main"]["value"].to_numpy(dtype=float)
        oversold = float(params["oversold"])
        overbought = float(params["overbought"])
        use_mid = bool(params["use_midline_exit"])
        midline = float(params["midline"])

        signals: list[int | None] = []
        state = 0
        for val in rsi:
            if pd.isna(val):
                signals.append(None)
            elif val <= oversold:
                state = 1
                signals.append(1)
            elif val >= overbought:
                state = -1 if allow_short else 0
                signals.append(-1 if allow_short else 0)
            elif use_mid and state == 1 and val >= midline:
                state = 0
                signals.append(0)
            elif use_mid and state == -1 and val <= midline:
                state = 0
                signals.append(0)
            else:
                signals.append(None)
        return signals


class BollingerBandsStrategy(BaseStrategy):
    """Bollinger Bands mean-reversion or volatility breakout strategy."""

    spec = StrategySpec(
        id="bollinger_bands",
        name="Bollinger Bands",
        category="volatility",
        description="Trades touches of upper/lower Bollinger Bands either as mean-reversion fades or trend breakouts.",
        supports_short=True,
        params=[
            StrategyParamSpec(
                name="period",
                label="Period",
                param_type="int",
                default=20,
                min_value=2,
                max_value=300,
                step=1,
            ),
            StrategyParamSpec(
                name="std_dev",
                label="Std Dev",
                param_type="float",
                default=2.0,
                min_value=0.5,
                max_value=5.0,
                step=0.1,
            ),
            StrategyParamSpec(
                name="mode",
                label="Mode",
                param_type="string",
                default="mean_reversion",
                options=["mean_reversion", "breakout"],
            ),
            StrategyParamSpec(
                name="exit_at_middle",
                label="Exit at Middle Band",
                param_type="bool",
                default=True,
            ),
        ],
        default_indicators=[
            IndicatorConfig(
                id="bollinger",
                params={"period": 20, "std_dev": 2.0},
                alias="bb_main",
            )
        ],
    )

    def required_warmup_bars(self, params: dict[str, Any]) -> int:
        return int(params["period"])

    def indicator_configs(self, params: dict[str, Any]) -> list[IndicatorConfig]:
        return [
            IndicatorConfig(
                id="bollinger",
                params={"period": params["period"], "std_dev": params["std_dev"]},
                alias="bb_main",
            )
        ]

    def generate_signals(
        self,
        df: pd.DataFrame,
        indicators: dict[str, dict[str, pd.Series]],
        params: dict[str, Any],
        allow_short: bool,
    ) -> list[int | None]:
        close = df["close"].to_numpy(dtype=float)
        bb = indicators["bb_main"]
        upper = bb["upper"].to_numpy(dtype=float)
        middle = bb["middle"].to_numpy(dtype=float)
        lower = bb["lower"].to_numpy(dtype=float)
        mode = params["mode"]
        exit_mid = bool(params["exit_at_middle"])

        signals: list[int | None] = []
        state = 0
        for c, u, m, l in zip(close, upper, middle, lower):
            if pd.isna(u) or pd.isna(m) or pd.isna(l):
                signals.append(None)
                continue

            if mode == "mean_reversion":
                if c < l:
                    state = 1
                    signals.append(1)
                elif c > u:
                    state = -1 if allow_short else 0
                    signals.append(-1 if allow_short else 0)
                elif exit_mid and state == 1 and c >= m:
                    state = 0
                    signals.append(0)
                elif exit_mid and state == -1 and c <= m:
                    state = 0
                    signals.append(0)
                else:
                    signals.append(None)
            else:  # breakout
                if c > u:
                    state = 1
                    signals.append(1)
                elif c < l:
                    state = -1 if allow_short else 0
                    signals.append(-1 if allow_short else 0)
                elif exit_mid and state == 1 and c < m:
                    state = 0
                    signals.append(0)
                elif exit_mid and state == -1 and c > m:
                    state = 0
                    signals.append(0)
                else:
                    signals.append(None)

        return signals


class MACDMomentumStrategy(BaseStrategy):
    """MACD signal-line crossover strategy with optional zero-line filter."""

    spec = StrategySpec(
        id="macd_momentum",
        name="MACD Momentum",
        category="momentum",
        description="Captures momentum shifts when the MACD line crosses above or below its signal EMA.",
        supports_short=True,
        params=[
            StrategyParamSpec(
                name="fast",
                label="Fast EMA",
                param_type="int",
                default=12,
                min_value=2,
                max_value=200,
                step=1,
            ),
            StrategyParamSpec(
                name="slow",
                label="Slow EMA",
                param_type="int",
                default=26,
                min_value=3,
                max_value=300,
                step=1,
            ),
            StrategyParamSpec(
                name="signal",
                label="Signal EMA",
                param_type="int",
                default=9,
                min_value=2,
                max_value=200,
                step=1,
            ),
            StrategyParamSpec(
                name="zero_line_filter",
                label="Require Zero-Line Agreement",
                param_type="bool",
                default=False,
            ),
        ],
        default_indicators=[
            IndicatorConfig(
                id="macd",
                params={"fast": 12, "slow": 26, "signal": 9},
                alias="macd_main",
            )
        ],
    )

    def validate_params(self, raw_params: dict[str, Any] | None = None) -> dict[str, Any]:
        params = super().validate_params(raw_params)
        if params["fast"] >= params["slow"]:
            raise StrategyValidationError(
                "MACD fast period must be strictly smaller than slow period."
            )
        return params

    def required_warmup_bars(self, params: dict[str, Any]) -> int:
        return int(params["slow"]) + int(params["signal"])

    def indicator_configs(self, params: dict[str, Any]) -> list[IndicatorConfig]:
        return [
            IndicatorConfig(
                id="macd",
                params={
                    "fast": params["fast"],
                    "slow": params["slow"],
                    "signal": params["signal"],
                },
                alias="macd_main",
            )
        ]

    def generate_signals(
        self,
        df: pd.DataFrame,
        indicators: dict[str, dict[str, pd.Series]],
        params: dict[str, Any],
        allow_short: bool,
    ) -> list[int | None]:
        macd_line = indicators["macd_main"]["macd"].to_numpy(dtype=float)
        sig_line = indicators["macd_main"]["signal"].to_numpy(dtype=float)
        zero_filter = bool(params["zero_line_filter"])

        signals: list[int | None] = []
        for m, s in zip(macd_line, sig_line):
            if pd.isna(m) or pd.isna(s):
                signals.append(None)
            elif m > s:
                signals.append(1 if (not zero_filter or m > 0.0) else 0)
            elif m < s:
                target = -1 if allow_short else 0
                signals.append(target if (not zero_filter or m < 0.0) else 0)
            else:
                signals.append(None)
        return signals


class SupertrendStrategy(BaseStrategy):
    """ATR-based Supertrend trend-following strategy with optional RSI filter."""

    spec = StrategySpec(
        id="supertrend_trend",
        name="Supertrend Trend-Following",
        category="trend",
        description="Follows ATR-based Supertrend regime flips with an optional RSI momentum confirmation filter.",
        supports_short=True,
        params=[
            StrategyParamSpec(
                name="period",
                label="ATR Period",
                param_type="int",
                default=10,
                min_value=1,
                max_value=200,
                step=1,
            ),
            StrategyParamSpec(
                name="multiplier",
                label="Multiplier",
                param_type="float",
                default=3.0,
                min_value=0.5,
                max_value=10.0,
                step=0.1,
            ),
            StrategyParamSpec(
                name="rsi_filter",
                label="Use RSI 50 Filter",
                param_type="bool",
                default=False,
            ),
            StrategyParamSpec(
                name="rsi_period",
                label="RSI Period",
                param_type="int",
                default=14,
                min_value=2,
                max_value=200,
                step=1,
            ),
        ],
        default_indicators=[
            IndicatorConfig(
                id="supertrend",
                params={"period": 10, "multiplier": 3.0},
                alias="supertrend_main",
            )
        ],
    )

    def required_warmup_bars(self, params: dict[str, Any]) -> int:
        base = int(params["period"]) + 5
        if params["rsi_filter"]:
            return max(base, int(params["rsi_period"]) + 5)
        return base

    def indicator_configs(self, params: dict[str, Any]) -> list[IndicatorConfig]:
        configs = [
            IndicatorConfig(
                id="supertrend",
                params={
                    "period": params["period"],
                    "multiplier": params["multiplier"],
                },
                alias="supertrend_main",
            )
        ]
        if params["rsi_filter"]:
            configs.append(
                IndicatorConfig(
                    id="rsi",
                    params={"period": params["rsi_period"]},
                    alias="rsi_filter",
                )
            )
        return configs

    def generate_signals(
        self,
        df: pd.DataFrame,
        indicators: dict[str, dict[str, pd.Series]],
        params: dict[str, Any],
        allow_short: bool,
    ) -> list[int | None]:
        direction = indicators["supertrend_main"]["direction"].to_numpy(dtype=float)
        use_rsi = bool(params["rsi_filter"])
        rsi_vals = (
            indicators["rsi_filter"]["value"].to_numpy(dtype=float)
            if use_rsi
            else None
        )

        signals: list[int | None] = []
        for idx, d in enumerate(direction):
            if pd.isna(d):
                signals.append(None)
                continue
            r = rsi_vals[idx] if rsi_vals is not None else None
            if use_rsi and (r is None or pd.isna(r)):
                signals.append(None)
                continue

            if d > 0:
                signals.append(1 if (not use_rsi or r > 50.0) else 0)
            elif d < 0:
                target = -1 if allow_short else 0
                signals.append(target if (not use_rsi or r < 50.0) else 0)
            else:
                signals.append(None)
        return signals


BUILTIN_STRATEGIES: dict[str, BaseStrategy] = {
    s.spec.id: s
    for s in (
        MACrossoverStrategy(),
        RSIMeanReversionStrategy(),
        BollingerBandsStrategy(),
        MACDMomentumStrategy(),
        SupertrendStrategy(),
    )
}
