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


def _pair_cross_signals(
    fast_arr: Any, slow_arr: Any, allow_short: bool
) -> list[int | None]:
    """Generate target trend signals (1 / -1 or 0) whenever fast series exceeds slow."""
    signals: list[int | None] = []
    for f, s in zip(fast_arr, slow_arr):
        if pd.isna(f) or pd.isna(s):
            signals.append(None)
        elif f > s:
            signals.append(1)
        elif f < s:
            signals.append(-1 if allow_short else 0)
        else:
            signals.append(None)
    return signals


def _band_oscillator_signals(
    vals: Any, oversold: float, overbought: float, allow_short: bool
) -> list[int | None]:
    """Generate mean-reversion signals entering long <= oversold and reversing >= overbought."""
    signals: list[int | None] = []
    for v in vals:
        if pd.isna(v):
            signals.append(None)
        elif v <= oversold:
            signals.append(1)
        elif v >= overbought:
            signals.append(-1 if allow_short else 0)
        else:
            signals.append(None)
    return signals


class ADXDIStrategy(BaseStrategy):
    """TradingView ADX / DMI Directional Movement strategy."""

    spec = StrategySpec(
        id="adx_di",
        name="ADX / DMI Strategy",
        category="trend",
        description="Goes long when +DI leads -DI with ADX above threshold, and shorts/exits when -DI leads.",
        supports_short=True,
        params=[
            StrategyParamSpec(name="di_length", label="DI Length", param_type="int", default=14, min_value=2, max_value=200, step=1),
            StrategyParamSpec(name="adx_smoothing", label="ADX Smoothing", param_type="int", default=14, min_value=2, max_value=200, step=1),
            StrategyParamSpec(name="adx_threshold", label="ADX Threshold", param_type="float", default=20.0, min_value=0.0, max_value=80.0, step=1.0),
        ],
        default_indicators=[IndicatorConfig(id="adx", params={"di_length": 14, "adx_smoothing": 14}, alias="adx_main")],
    )

    def required_warmup_bars(self, params: dict[str, Any]) -> int:
        return int(params["di_length"]) + int(params["adx_smoothing"]) + 5

    def indicator_configs(self, params: dict[str, Any]) -> list[IndicatorConfig]:
        return [IndicatorConfig(id="adx", params={"di_length": params["di_length"], "adx_smoothing": params["adx_smoothing"]}, alias="adx_main")]

    def generate_signals(self, df: pd.DataFrame, indicators: dict[str, dict[str, pd.Series]], params: dict[str, Any], allow_short: bool) -> list[int | None]:
        adx = indicators["adx_main"]["adx"].to_numpy(dtype=float)
        pdi = indicators["adx_main"]["plus_di"].to_numpy(dtype=float)
        mdi = indicators["adx_main"]["minus_di"].to_numpy(dtype=float)
        thresh = float(params["adx_threshold"])
        signals: list[int | None] = []
        for a, p, m in zip(adx, pdi, mdi):
            if pd.isna(a) or pd.isna(p) or pd.isna(m):
                signals.append(None)
            elif a >= thresh and p > m:
                signals.append(1)
            elif a >= thresh and m > p:
                signals.append(-1 if allow_short else 0)
            else:
                signals.append(0)
        return signals


class AroonTrendStrategy(BaseStrategy):
    """TradingView Aroon Up/Down crossover trend strategy."""

    spec = StrategySpec(
        id="aroon_trend",
        name="Aroon Trend Strategy",
        category="trend",
        description="Enters long when Aroon Up exceeds Aroon Down and exits/shorts on the inverse.",
        supports_short=True,
        params=[StrategyParamSpec(name="period", label="Aroon Length", param_type="int", default=14, min_value=2, max_value=200, step=1)],
        default_indicators=[IndicatorConfig(id="aroon", params={"period": 14}, alias="aroon_main")],
    )

    def required_warmup_bars(self, params: dict[str, Any]) -> int:
        return int(params["period"]) + 2

    def indicator_configs(self, params: dict[str, Any]) -> list[IndicatorConfig]:
        return [IndicatorConfig(id="aroon", params={"period": params["period"]}, alias="aroon_main")]

    def generate_signals(self, df: pd.DataFrame, indicators: dict[str, dict[str, pd.Series]], params: dict[str, Any], allow_short: bool) -> list[int | None]:
        return _pair_cross_signals(
            indicators["aroon_main"]["up"].to_numpy(dtype=float),
            indicators["aroon_main"]["down"].to_numpy(dtype=float),
            allow_short,
        )


class AwesomeOscillatorStrategy(BaseStrategy):
    """Bill Williams Awesome Oscillator zero-line crossover strategy."""

    spec = StrategySpec(
        id="awesome_oscillator",
        name="Awesome Oscillator",
        category="momentum",
        description="Trades zero-line momentum shifts of Bill Williams HL2 Awesome Oscillator.",
        supports_short=True,
        params=[
            StrategyParamSpec(name="fast", label="Fast SMA", param_type="int", default=5, min_value=1, max_value=100, step=1),
            StrategyParamSpec(name="slow", label="Slow SMA", param_type="int", default=34, min_value=2, max_value=200, step=1),
        ],
        default_indicators=[IndicatorConfig(id="awesome", params={"fast": 5, "slow": 34}, alias="ao_main")],
    )

    def validate_params(self, raw_params: dict[str, Any] | None = None) -> dict[str, Any]:
        params = super().validate_params(raw_params)
        if params["fast"] >= params["slow"]:
            raise StrategyValidationError("fast must be strictly smaller than slow.")
        return params

    def required_warmup_bars(self, params: dict[str, Any]) -> int:
        return int(params["slow"]) + 2

    def indicator_configs(self, params: dict[str, Any]) -> list[IndicatorConfig]:
        return [IndicatorConfig(id="awesome", params={"fast": params["fast"], "slow": params["slow"]}, alias="ao_main")]

    def generate_signals(self, df: pd.DataFrame, indicators: dict[str, dict[str, pd.Series]], params: dict[str, Any], allow_short: bool) -> list[int | None]:
        vals = indicators["ao_main"]["value"].to_numpy(dtype=float)
        return _pair_cross_signals(vals, [0.0] * len(vals), allow_short)


class BarUpDnStrategy(BaseStrategy):
    """TradingView BarUpDn Strategy (bullish/bearish candle gap continuation)."""

    spec = StrategySpec(
        id="bar_up_dn",
        name="BarUpDn Strategy",
        category="momentum",
        description="Enters long on green bars opening above prior close; shorts/exits on red bars opening below prior close.",
        supports_short=True,
        params=[],
        default_indicators=[],
    )

    def required_warmup_bars(self, params: dict[str, Any]) -> int:
        return 2

    def indicator_configs(self, params: dict[str, Any]) -> list[IndicatorConfig]:
        return []

    def generate_signals(self, df: pd.DataFrame, indicators: dict[str, dict[str, pd.Series]], params: dict[str, Any], allow_short: bool) -> list[int | None]:
        opens = df["open"].to_numpy(dtype=float)
        closes = df["close"].to_numpy(dtype=float)
        signals: list[int | None] = []
        for i in range(len(df)):
            if i == 0:
                signals.append(None)
            elif closes[i] > opens[i] and opens[i] > closes[i - 1]:
                signals.append(1)
            elif closes[i] < opens[i] and opens[i] < closes[i - 1]:
                signals.append(-1 if allow_short else 0)
            else:
                signals.append(None)
        return signals


class ChannelBreakoutStrategy(BaseStrategy):
    """TradingView Channel BreakOut / Price Channel (Donchian) strategy."""

    spec = StrategySpec(
        id="channel_breakout",
        name="Channel BreakOut (Donchian)",
        category="volatility",
        description="Buys breakouts above the prior N-bar high and shorts/exits breakdowns below the prior N-bar low.",
        supports_short=True,
        params=[StrategyParamSpec(name="period", label="Channel Length", param_type="int", default=20, min_value=2, max_value=300, step=1)],
        default_indicators=[IndicatorConfig(id="donchian", params={"period": 20}, alias="donchian_main")],
    )

    def required_warmup_bars(self, params: dict[str, Any]) -> int:
        return int(params["period"]) + 2

    def indicator_configs(self, params: dict[str, Any]) -> list[IndicatorConfig]:
        return [IndicatorConfig(id="donchian", params={"period": params["period"]}, alias="donchian_main")]

    def generate_signals(self, df: pd.DataFrame, indicators: dict[str, dict[str, pd.Series]], params: dict[str, Any], allow_short: bool) -> list[int | None]:
        highs = df["high"].to_numpy(dtype=float)
        lows = df["low"].to_numpy(dtype=float)
        upper = indicators["donchian_main"]["upper"].to_numpy(dtype=float)
        lower = indicators["donchian_main"]["lower"].to_numpy(dtype=float)
        signals: list[int | None] = [None]
        for i in range(1, len(df)):
            if pd.isna(upper[i - 1]) or pd.isna(lower[i - 1]):
                signals.append(None)
            elif highs[i] > upper[i - 1]:
                signals.append(1)
            elif lows[i] < lower[i - 1]:
                signals.append(-1 if allow_short else 0)
            else:
                signals.append(None)
        return signals


class CCIStrategy(BaseStrategy):
    """TradingView Commodity Channel Index (CCI) mean-reversion/breakout strategy."""

    spec = StrategySpec(
        id="cci_strategy",
        name="CCI Strategy",
        category="mean_reversion",
        description="Goes long on CCI oversold dips and reverses when CCI hits overbought extremes.",
        supports_short=True,
        params=[
            StrategyParamSpec(name="period", label="CCI Length", param_type="int", default=20, min_value=2, max_value=300, step=1),
            StrategyParamSpec(name="oversold", label="Oversold Level", param_type="float", default=-100.0, min_value=-300.0, max_value=-10.0, step=10.0),
            StrategyParamSpec(name="overbought", label="Overbought Level", param_type="float", default=100.0, min_value=10.0, max_value=300.0, step=10.0),
        ],
        default_indicators=[IndicatorConfig(id="cci", params={"period": 20}, alias="cci_main")],
    )

    def validate_params(self, raw_params: dict[str, Any] | None = None) -> dict[str, Any]:
        params = super().validate_params(raw_params)
        if params["oversold"] >= params["overbought"]:
            raise StrategyValidationError("oversold must be strictly less than overbought.")
        return params

    def required_warmup_bars(self, params: dict[str, Any]) -> int:
        return int(params["period"]) + 2

    def indicator_configs(self, params: dict[str, Any]) -> list[IndicatorConfig]:
        return [IndicatorConfig(id="cci", params={"period": params["period"]}, alias="cci_main")]

    def generate_signals(self, df: pd.DataFrame, indicators: dict[str, dict[str, pd.Series]], params: dict[str, Any], allow_short: bool) -> list[int | None]:
        return _band_oscillator_signals(
            indicators["cci_main"]["value"].to_numpy(dtype=float),
            float(params["oversold"]),
            float(params["overbought"]),
            allow_short,
        )


class CMFStrategy(BaseStrategy):
    """Chaikin Money Flow volume-pressure trend strategy."""

    spec = StrategySpec(
        id="cmf_strategy",
        name="Chaikin Money Flow (CMF)",
        category="momentum",
        description="Follows positive/negative Chaikin Money Flow accumulation thresholds.",
        supports_short=True,
        params=[
            StrategyParamSpec(name="period", label="CMF Length", param_type="int", default=20, min_value=2, max_value=200, step=1),
            StrategyParamSpec(name="threshold", label="Threshold (+/-)", param_type="float", default=0.05, min_value=0.0, max_value=0.5, step=0.01),
        ],
        default_indicators=[IndicatorConfig(id="cmf", params={"period": 20}, alias="cmf_main")],
    )

    def required_warmup_bars(self, params: dict[str, Any]) -> int:
        return int(params["period"]) + 2

    def indicator_configs(self, params: dict[str, Any]) -> list[IndicatorConfig]:
        return [IndicatorConfig(id="cmf", params={"period": params["period"]}, alias="cmf_main")]

    def generate_signals(self, df: pd.DataFrame, indicators: dict[str, dict[str, pd.Series]], params: dict[str, Any], allow_short: bool) -> list[int | None]:
        vals = indicators["cmf_main"]["value"].to_numpy(dtype=float)
        thresh = float(params["threshold"])
        signals: list[int | None] = []
        for v in vals:
            if pd.isna(v):
                signals.append(None)
            elif v > thresh:
                signals.append(1)
            elif v < -thresh:
                signals.append(-1 if allow_short else 0)
            else:
                signals.append(None)
        return signals


class ConsecutiveUpDownStrategy(BaseStrategy):
    """TradingView Consecutive Up/Down Strategy."""

    spec = StrategySpec(
        id="consecutive_up_down",
        name="Consecutive Up/Down",
        category="momentum",
        description="Enters long after N consecutive higher closes and shorts/exits after M consecutive lower closes.",
        supports_short=True,
        params=[
            StrategyParamSpec(name="consecutive_up", label="Consecutive Up Bars", param_type="int", default=3, min_value=1, max_value=20, step=1),
            StrategyParamSpec(name="consecutive_down", label="Consecutive Down Bars", param_type="int", default=3, min_value=1, max_value=20, step=1),
        ],
        default_indicators=[],
    )

    def required_warmup_bars(self, params: dict[str, Any]) -> int:
        return max(int(params["consecutive_up"]), int(params["consecutive_down"])) + 2

    def indicator_configs(self, params: dict[str, Any]) -> list[IndicatorConfig]:
        return []

    def generate_signals(self, df: pd.DataFrame, indicators: dict[str, dict[str, pd.Series]], params: dict[str, Any], allow_short: bool) -> list[int | None]:
        closes = df["close"].to_numpy(dtype=float)
        up_req = int(params["consecutive_up"])
        dn_req = int(params["consecutive_down"])
        ups = 0
        dns = 0
        signals: list[int | None] = [None]
        for i in range(1, len(closes)):
            if closes[i] > closes[i - 1]:
                ups += 1
                dns = 0
            elif closes[i] < closes[i - 1]:
                dns += 1
                ups = 0
            else:
                ups = 0
                dns = 0

            if ups >= up_req:
                signals.append(1)
            elif dns >= dn_req:
                signals.append(-1 if allow_short else 0)
            else:
                signals.append(None)
        return signals


class IchimokuCloudStrategy(BaseStrategy):
    """Ichimoku Cloud Tenkan/Kijun cross with optional Kumo cloud filter."""

    spec = StrategySpec(
        id="ichimoku_cloud",
        name="Ichimoku Cloud Strategy",
        category="trend",
        description="Follows Tenkan-Kijun alignment optionally confirmed by price position above/below the Ichimoku Cloud.",
        supports_short=True,
        params=[
            StrategyParamSpec(name="tenkan_period", label="Tenkan Period", param_type="int", default=9, min_value=2, max_value=100, step=1),
            StrategyParamSpec(name="kijun_period", label="Kijun Period", param_type="int", default=26, min_value=3, max_value=200, step=1),
            StrategyParamSpec(name="senkou_b_period", label="Senkou B Period", param_type="int", default=52, min_value=4, max_value=300, step=1),
            StrategyParamSpec(name="displacement", label="Displacement", param_type="int", default=26, min_value=0, max_value=100, step=1),
            StrategyParamSpec(name="cloud_filter", label="Require Cloud Confirmation", param_type="bool", default=True),
        ],
        default_indicators=[
            IndicatorConfig(id="ichimoku", params={"tenkan_period": 9, "kijun_period": 26, "senkou_b_period": 52, "displacement": 26}, alias="ichimoku_main")
        ],
    )

    def required_warmup_bars(self, params: dict[str, Any]) -> int:
        return int(params["senkou_b_period"]) + int(params["displacement"]) + 2

    def indicator_configs(self, params: dict[str, Any]) -> list[IndicatorConfig]:
        return [
            IndicatorConfig(
                id="ichimoku",
                params={
                    "tenkan_period": params["tenkan_period"],
                    "kijun_period": params["kijun_period"],
                    "senkou_b_period": params["senkou_b_period"],
                    "displacement": params["displacement"],
                },
                alias="ichimoku_main",
            )
        ]

    def generate_signals(self, df: pd.DataFrame, indicators: dict[str, dict[str, pd.Series]], params: dict[str, Any], allow_short: bool) -> list[int | None]:
        close = df["close"].to_numpy(dtype=float)
        tenkan = indicators["ichimoku_main"]["tenkan"].to_numpy(dtype=float)
        kijun = indicators["ichimoku_main"]["kijun"].to_numpy(dtype=float)
        span_a = indicators["ichimoku_main"]["senkou_a"].to_numpy(dtype=float)
        span_b = indicators["ichimoku_main"]["senkou_b"].to_numpy(dtype=float)
        use_cloud = bool(params["cloud_filter"])

        signals: list[int | None] = []
        for c, t, k, a, b in zip(close, tenkan, kijun, span_a, span_b):
            if pd.isna(t) or pd.isna(k) or (use_cloud and (pd.isna(a) or pd.isna(b))):
                signals.append(None)
                continue
            cloud_top = max(a, b) if use_cloud else c
            cloud_bot = min(a, b) if use_cloud else c
            if t > k and (not use_cloud or c > cloud_top):
                signals.append(1)
            elif t < k and (not use_cloud or c < cloud_bot):
                signals.append(-1 if allow_short else 0)
            else:
                signals.append(0)
        return signals


class InsideBarStrategy(BaseStrategy):
    """TradingView InSide Bar Strategy."""

    spec = StrategySpec(
        id="in_bar_breakout",
        name="InSide Bar Strategy",
        category="volatility",
        description="Trades directional breakouts immediately following a compressed inside bar (high < prev high and low > prev low).",
        supports_short=True,
        params=[],
        default_indicators=[],
    )

    def required_warmup_bars(self, params: dict[str, Any]) -> int:
        return 3

    def indicator_configs(self, params: dict[str, Any]) -> list[IndicatorConfig]:
        return []

    def generate_signals(self, df: pd.DataFrame, indicators: dict[str, dict[str, pd.Series]], params: dict[str, Any], allow_short: bool) -> list[int | None]:
        highs = df["high"].to_numpy(dtype=float)
        lows = df["low"].to_numpy(dtype=float)
        opens = df["open"].to_numpy(dtype=float)
        closes = df["close"].to_numpy(dtype=float)
        signals: list[int | None] = []
        for i in range(len(df)):
            if i == 0:
                signals.append(None)
            elif highs[i] < highs[i - 1] and lows[i] > lows[i - 1]:
                if closes[i] > opens[i]:
                    signals.append(1)
                elif closes[i] < opens[i]:
                    signals.append(-1 if allow_short else 0)
                else:
                    signals.append(None)
            else:
                signals.append(None)
        return signals


class KeltnerChannelsStrategy(BaseStrategy):
    """TradingView Keltner Channels breakout or mean-reversion strategy."""

    spec = StrategySpec(
        id="keltner_channels",
        name="Keltner Channels Strategy",
        category="volatility",
        description="Trades breakouts above/below ATR Keltner Channels or mean-reversion touches.",
        supports_short=True,
        params=[
            StrategyParamSpec(name="ema_period", label="EMA Length", param_type="int", default=20, min_value=2, max_value=300, step=1),
            StrategyParamSpec(name="atr_period", label="ATR Length", param_type="int", default=10, min_value=1, max_value=200, step=1),
            StrategyParamSpec(name="multiplier", label="Multiplier", param_type="float", default=2.0, min_value=0.5, max_value=6.0, step=0.1),
            StrategyParamSpec(name="mode", label="Mode", param_type="string", default="breakout", options=["breakout", "mean_reversion"]),
        ],
        default_indicators=[IndicatorConfig(id="keltner", params={"ema_period": 20, "atr_period": 10, "multiplier": 2.0}, alias="keltner_main")],
    )

    def required_warmup_bars(self, params: dict[str, Any]) -> int:
        return max(int(params["ema_period"]), int(params["atr_period"])) + 2

    def indicator_configs(self, params: dict[str, Any]) -> list[IndicatorConfig]:
        return [
            IndicatorConfig(
                id="keltner",
                params={"ema_period": params["ema_period"], "atr_period": params["atr_period"], "multiplier": params["multiplier"]},
                alias="keltner_main",
            )
        ]

    def generate_signals(self, df: pd.DataFrame, indicators: dict[str, dict[str, pd.Series]], params: dict[str, Any], allow_short: bool) -> list[int | None]:
        close = df["close"].to_numpy(dtype=float)
        upper = indicators["keltner_main"]["upper"].to_numpy(dtype=float)
        middle = indicators["keltner_main"]["middle"].to_numpy(dtype=float)
        lower = indicators["keltner_main"]["lower"].to_numpy(dtype=float)
        is_breakout = params["mode"] == "breakout"

        signals: list[int | None] = []
        state = 0
        for c, u, m, l in zip(close, upper, middle, lower):
            if pd.isna(u) or pd.isna(m) or pd.isna(l):
                signals.append(None)
            elif is_breakout:
                if c > u:
                    state = 1
                    signals.append(1)
                elif c < l:
                    state = -1 if allow_short else 0
                    signals.append(state)
                elif (state == 1 and c < m) or (state == -1 and c > m):
                    state = 0
                    signals.append(0)
                else:
                    signals.append(None)
            else:
                if c < l:
                    state = 1
                    signals.append(1)
                elif c > u:
                    state = -1 if allow_short else 0
                    signals.append(state)
                elif (state == 1 and c >= m) or (state == -1 and c <= m):
                    state = 0
                    signals.append(0)
                else:
                    signals.append(None)
        return signals


class MomentumStrategy(BaseStrategy):
    """TradingView Momentum Strategy (positive/negative accelerating momentum)."""

    spec = StrategySpec(
        id="momentum_strategy",
        name="Momentum Strategy",
        category="momentum",
        description="Enters long when both N-bar momentum and its 1-bar change are positive; shorts/exits when both are negative.",
        supports_short=True,
        params=[StrategyParamSpec(name="period", label="Momentum Length", param_type="int", default=12, min_value=1, max_value=300, step=1)],
        default_indicators=[IndicatorConfig(id="momentum", params={"period": 12}, alias="mom_main")],
    )

    def required_warmup_bars(self, params: dict[str, Any]) -> int:
        return int(params["period"]) + 2

    def indicator_configs(self, params: dict[str, Any]) -> list[IndicatorConfig]:
        return [IndicatorConfig(id="momentum", params={"period": params["period"]}, alias="mom_main")]

    def generate_signals(self, df: pd.DataFrame, indicators: dict[str, dict[str, pd.Series]], params: dict[str, Any], allow_short: bool) -> list[int | None]:
        mom = indicators["mom_main"]["value"].to_numpy(dtype=float)
        signals: list[int | None] = [None]
        for i in range(1, len(mom)):
            m0, m_prev = mom[i], mom[i - 1]
            if pd.isna(m0) or pd.isna(m_prev):
                signals.append(None)
            else:
                m1 = m0 - m_prev
                if m0 > 0 and m1 > 0:
                    signals.append(1)
                elif m0 < 0 and m1 < 0:
                    signals.append(-1 if allow_short else 0)
                else:
                    signals.append(None)
        return signals


class MFIStrategy(BaseStrategy):
    """Money Flow Index (MFI) volume-weighted oscillator strategy."""

    spec = StrategySpec(
        id="mfi_strategy",
        name="Money Flow Index (MFI)",
        category="mean_reversion",
        description="Buys oversold Money Flow Index extremes and exits/shorts on overbought levels.",
        supports_short=True,
        params=[
            StrategyParamSpec(name="period", label="MFI Length", param_type="int", default=14, min_value=2, max_value=200, step=1),
            StrategyParamSpec(name="oversold", label="Oversold", param_type="float", default=20.0, min_value=5.0, max_value=49.0, step=1.0),
            StrategyParamSpec(name="overbought", label="Overbought", param_type="float", default=80.0, min_value=51.0, max_value=95.0, step=1.0),
        ],
        default_indicators=[IndicatorConfig(id="mfi", params={"period": 14}, alias="mfi_main")],
    )

    def validate_params(self, raw_params: dict[str, Any] | None = None) -> dict[str, Any]:
        params = super().validate_params(raw_params)
        if params["oversold"] >= params["overbought"]:
            raise StrategyValidationError("oversold must be strictly less than overbought.")
        return params

    def required_warmup_bars(self, params: dict[str, Any]) -> int:
        return int(params["period"]) + 2

    def indicator_configs(self, params: dict[str, Any]) -> list[IndicatorConfig]:
        return [IndicatorConfig(id="mfi", params={"period": params["period"]}, alias="mfi_main")]

    def generate_signals(self, df: pd.DataFrame, indicators: dict[str, dict[str, pd.Series]], params: dict[str, Any], allow_short: bool) -> list[int | None]:
        return _band_oscillator_signals(
            indicators["mfi_main"]["value"].to_numpy(dtype=float),
            float(params["oversold"]),
            float(params["overbought"]),
            allow_short,
        )


class OutsideBarStrategy(BaseStrategy):
    """TradingView OutSide Bar Strategy."""

    spec = StrategySpec(
        id="outside_bar",
        name="OutSide Bar Strategy",
        category="momentum",
        description="Enters long on bullish engulfing outside bars and shorts/exits on bearish outside bars.",
        supports_short=True,
        params=[],
        default_indicators=[],
    )

    def required_warmup_bars(self, params: dict[str, Any]) -> int:
        return 2

    def indicator_configs(self, params: dict[str, Any]) -> list[IndicatorConfig]:
        return []

    def generate_signals(self, df: pd.DataFrame, indicators: dict[str, dict[str, pd.Series]], params: dict[str, Any], allow_short: bool) -> list[int | None]:
        highs = df["high"].to_numpy(dtype=float)
        lows = df["low"].to_numpy(dtype=float)
        opens = df["open"].to_numpy(dtype=float)
        closes = df["close"].to_numpy(dtype=float)
        signals: list[int | None] = []
        for i in range(len(df)):
            if i == 0:
                signals.append(None)
            elif highs[i] > highs[i - 1] and lows[i] < lows[i - 1]:
                if closes[i] > opens[i]:
                    signals.append(1)
                elif closes[i] < opens[i]:
                    signals.append(-1 if allow_short else 0)
                else:
                    signals.append(None)
            else:
                signals.append(None)
        return signals


class ParabolicSARStrategy(BaseStrategy):
    """TradingView Parabolic SAR trend-reversal strategy."""

    spec = StrategySpec(
        id="parabolic_sar",
        name="Parabolic SAR Strategy",
        category="trend",
        description="Always-in trend-following strategy flipping long/short whenever Parabolic SAR reverses.",
        supports_short=True,
        params=[
            StrategyParamSpec(name="start", label="Start AF", param_type="float", default=0.02, min_value=0.005, max_value=0.5, step=0.005),
            StrategyParamSpec(name="increment", label="Step AF", param_type="float", default=0.02, min_value=0.005, max_value=0.5, step=0.005),
            StrategyParamSpec(name="maximum", label="Max AF", param_type="float", default=0.2, min_value=0.02, max_value=1.0, step=0.02),
        ],
        default_indicators=[IndicatorConfig(id="sar", params={"start": 0.02, "increment": 0.02, "maximum": 0.2}, alias="sar_main")],
    )

    def required_warmup_bars(self, params: dict[str, Any]) -> int:
        return 5

    def indicator_configs(self, params: dict[str, Any]) -> list[IndicatorConfig]:
        return [
            IndicatorConfig(
                id="sar",
                params={"start": params["start"], "increment": params["increment"], "maximum": params["maximum"]},
                alias="sar_main",
            )
        ]

    def generate_signals(self, df: pd.DataFrame, indicators: dict[str, dict[str, pd.Series]], params: dict[str, Any], allow_short: bool) -> list[int | None]:
        dirs = indicators["sar_main"]["direction"].to_numpy(dtype=float)
        signals: list[int | None] = []
        for d in dirs:
            if pd.isna(d):
                signals.append(None)
            elif d > 0:
                signals.append(1)
            elif d < 0:
                signals.append(-1 if allow_short else 0)
            else:
                signals.append(None)
        return signals


class PivotExtensionStrategy(BaseStrategy):
    """Causal TradingView Pivot Extension / Reversal strategy."""

    spec = StrategySpec(
        id="pivot_extension",
        name="Pivot Reversal / Extension",
        category="mean_reversion",
        description="Reacts causally once a swing pivot low (long) or pivot high (short) is confirmed after right_bars.",
        supports_short=True,
        params=[
            StrategyParamSpec(name="left_bars", label="Left Bars", param_type="int", default=4, min_value=1, max_value=50, step=1),
            StrategyParamSpec(name="right_bars", label="Right Confirm Bars", param_type="int", default=2, min_value=1, max_value=20, step=1),
        ],
        default_indicators=[],
    )

    def required_warmup_bars(self, params: dict[str, Any]) -> int:
        return int(params["left_bars"]) + int(params["right_bars"]) + 2

    def indicator_configs(self, params: dict[str, Any]) -> list[IndicatorConfig]:
        return []

    def generate_signals(self, df: pd.DataFrame, indicators: dict[str, dict[str, pd.Series]], params: dict[str, Any], allow_short: bool) -> list[int | None]:
        highs = df["high"].to_numpy(dtype=float)
        lows = df["low"].to_numpy(dtype=float)
        left = int(params["left_bars"])
        right = int(params["right_bars"])
        signals: list[int | None] = []
        for t in range(len(df)):
            p = t - right
            if p - left < 0:
                signals.append(None)
                continue
            win_hi = highs[p - left : t + 1]
            win_lo = lows[p - left : t + 1]
            is_ph = highs[p] == win_hi.max()
            is_pl = lows[p] == win_lo.min()
            if is_pl and not is_ph:
                signals.append(1)
            elif is_ph and not is_pl:
                signals.append(-1 if allow_short else 0)
            else:
                signals.append(None)
        return signals


class ROCStrategy(BaseStrategy):
    """TradingView Rate of Change (ROC) zero-line momentum strategy."""

    spec = StrategySpec(
        id="roc_strategy",
        name="Rate of Change (ROC)",
        category="momentum",
        description="Follows positive vs. negative N-bar percentage Rate of Change momentum.",
        supports_short=True,
        params=[
            StrategyParamSpec(name="period", label="ROC Length", param_type="int", default=12, min_value=1, max_value=300, step=1),
            StrategyParamSpec(name="threshold", label="Threshold (%)", param_type="float", default=0.0, min_value=0.0, max_value=50.0, step=0.5),
        ],
        default_indicators=[IndicatorConfig(id="roc", params={"period": 12}, alias="roc_main")],
    )

    def required_warmup_bars(self, params: dict[str, Any]) -> int:
        return int(params["period"]) + 2

    def indicator_configs(self, params: dict[str, Any]) -> list[IndicatorConfig]:
        return [IndicatorConfig(id="roc", params={"period": params["period"]}, alias="roc_main")]

    def generate_signals(self, df: pd.DataFrame, indicators: dict[str, dict[str, pd.Series]], params: dict[str, Any], allow_short: bool) -> list[int | None]:
        vals = indicators["roc_main"]["value"].to_numpy(dtype=float)
        thresh = float(params["threshold"])
        signals: list[int | None] = []
        for v in vals:
            if pd.isna(v):
                signals.append(None)
            elif v > thresh:
                signals.append(1)
            elif v < -thresh:
                signals.append(-1 if allow_short else 0)
            else:
                signals.append(None)
        return signals


class StochasticSlowStrategy(BaseStrategy):
    """TradingView Stochastic Slow %K/%D oversold/overbought strategy."""

    spec = StrategySpec(
        id="stochastic_slow",
        name="Stochastic Slow Strategy",
        category="mean_reversion",
        description="Buys when %K crosses above %D in oversold territory and reverses when %K crosses below %D in overbought.",
        supports_short=True,
        params=[
            StrategyParamSpec(name="k_period", label="%K Period", param_type="int", default=14, min_value=2, max_value=200, step=1),
            StrategyParamSpec(name="smooth_k", label="Smooth %K", param_type="int", default=3, min_value=1, max_value=50, step=1),
            StrategyParamSpec(name="d_period", label="%D Period", param_type="int", default=3, min_value=1, max_value=50, step=1),
            StrategyParamSpec(name="oversold", label="Oversold", param_type="float", default=20.0, min_value=5.0, max_value=49.0, step=1.0),
            StrategyParamSpec(name="overbought", label="Overbought", param_type="float", default=80.0, min_value=51.0, max_value=95.0, step=1.0),
        ],
        default_indicators=[IndicatorConfig(id="stochastic", params={"k_period": 14, "smooth_k": 3, "d_period": 3}, alias="stoch_main")],
    )

    def validate_params(self, raw_params: dict[str, Any] | None = None) -> dict[str, Any]:
        params = super().validate_params(raw_params)
        if params["oversold"] >= params["overbought"]:
            raise StrategyValidationError("oversold must be strictly less than overbought.")
        return params

    def required_warmup_bars(self, params: dict[str, Any]) -> int:
        return int(params["k_period"]) + int(params["smooth_k"]) + int(params["d_period"]) + 2

    def indicator_configs(self, params: dict[str, Any]) -> list[IndicatorConfig]:
        return [
            IndicatorConfig(
                id="stochastic",
                params={"k_period": params["k_period"], "smooth_k": params["smooth_k"], "d_period": params["d_period"]},
                alias="stoch_main",
            )
        ]

    def generate_signals(self, df: pd.DataFrame, indicators: dict[str, dict[str, pd.Series]], params: dict[str, Any], allow_short: bool) -> list[int | None]:
        k = indicators["stoch_main"]["k"].to_numpy(dtype=float)
        d = indicators["stoch_main"]["d"].to_numpy(dtype=float)
        os_lvl = float(params["oversold"])
        ob_lvl = float(params["overbought"])
        signals: list[int | None] = [None]
        for i in range(1, len(k)):
            if pd.isna(k[i]) or pd.isna(d[i]) or pd.isna(k[i - 1]) or pd.isna(d[i - 1]):
                signals.append(None)
            elif k[i - 1] <= d[i - 1] and k[i] > d[i] and k[i] <= os_lvl:
                signals.append(1)
            elif k[i - 1] >= d[i - 1] and k[i] < d[i] and k[i] >= ob_lvl:
                signals.append(-1 if allow_short else 0)
            else:
                signals.append(None)
        return signals


class StochRSIStrategy(BaseStrategy):
    """Stochastic RSI %K/%D extreme crossover strategy."""

    spec = StrategySpec(
        id="stoch_rsi_strategy",
        name="Stochastic RSI Strategy",
        category="mean_reversion",
        description="Captures momentum reversals on Stochastic RSI %K/%D crossovers in oversold/overbought zones.",
        supports_short=True,
        params=[
            StrategyParamSpec(name="rsi_period", label="RSI Length", param_type="int", default=14, min_value=2, max_value=200, step=1),
            StrategyParamSpec(name="stoch_period", label="Stoch Length", param_type="int", default=14, min_value=2, max_value=200, step=1),
            StrategyParamSpec(name="oversold", label="Oversold", param_type="float", default=20.0, min_value=5.0, max_value=49.0, step=1.0),
            StrategyParamSpec(name="overbought", label="Overbought", param_type="float", default=80.0, min_value=51.0, max_value=95.0, step=1.0),
        ],
        default_indicators=[IndicatorConfig(id="stoch_rsi", params={"rsi_period": 14, "stoch_period": 14, "smooth_k": 3, "smooth_d": 3}, alias="srsi_main")],
    )

    def validate_params(self, raw_params: dict[str, Any] | None = None) -> dict[str, Any]:
        params = super().validate_params(raw_params)
        if params["oversold"] >= params["overbought"]:
            raise StrategyValidationError("oversold must be strictly less than overbought.")
        return params

    def required_warmup_bars(self, params: dict[str, Any]) -> int:
        return int(params["rsi_period"]) + int(params["stoch_period"]) + 8

    def indicator_configs(self, params: dict[str, Any]) -> list[IndicatorConfig]:
        return [
            IndicatorConfig(
                id="stoch_rsi",
                params={"rsi_period": params["rsi_period"], "stoch_period": params["stoch_period"], "smooth_k": 3, "smooth_d": 3},
                alias="srsi_main",
            )
        ]

    def generate_signals(self, df: pd.DataFrame, indicators: dict[str, dict[str, pd.Series]], params: dict[str, Any], allow_short: bool) -> list[int | None]:
        k = indicators["srsi_main"]["k"].to_numpy(dtype=float)
        d = indicators["srsi_main"]["d"].to_numpy(dtype=float)
        os_lvl = float(params["oversold"])
        ob_lvl = float(params["overbought"])
        signals: list[int | None] = [None]
        for i in range(1, len(k)):
            if pd.isna(k[i]) or pd.isna(d[i]) or pd.isna(k[i - 1]) or pd.isna(d[i - 1]):
                signals.append(None)
            elif k[i - 1] <= d[i - 1] and k[i] > d[i] and k[i] <= os_lvl:
                signals.append(1)
            elif k[i - 1] >= d[i - 1] and k[i] < d[i] and k[i] >= ob_lvl:
                signals.append(-1 if allow_short else 0)
            else:
                signals.append(None)
        return signals


class TechnicalRatingsStrategy(BaseStrategy):
    """TradingView Technical Ratings composite Moving Average + Oscillator consensus."""

    spec = StrategySpec(
        id="technical_ratings",
        name="TradingView Technical Ratings",
        category="momentum",
        description="Aggregates multiple Moving Average and Oscillator votes into a composite Buy/Sell consensus score.",
        supports_short=True,
        params=[
            StrategyParamSpec(name="buy_threshold", label="Buy Score (>=)", param_type="float", default=0.2, min_value=0.0, max_value=0.9, step=0.05),
            StrategyParamSpec(name="sell_threshold", label="Sell Score (<=)", param_type="float", default=-0.2, min_value=-0.9, max_value=0.0, step=0.05),
        ],
        default_indicators=[
            IndicatorConfig(id="ema", params={"period": 20}, alias="tr_ema20"),
            IndicatorConfig(id="sma", params={"period": 50}, alias="tr_sma50"),
            IndicatorConfig(id="rsi", params={"period": 14}, alias="tr_rsi14"),
        ],
    )

    def required_warmup_bars(self, params: dict[str, Any]) -> int:
        return 55

    def indicator_configs(self, params: dict[str, Any]) -> list[IndicatorConfig]:
        return [
            IndicatorConfig(id="ema", params={"period": 20}, alias="tr_ema20"),
            IndicatorConfig(id="sma", params={"period": 50}, alias="tr_sma50"),
            IndicatorConfig(id="rsi", params={"period": 14}, alias="tr_rsi14"),
            IndicatorConfig(id="macd", params={"fast": 12, "slow": 26, "signal": 9}, alias="tr_macd"),
            IndicatorConfig(id="cci", params={"period": 20}, alias="tr_cci"),
            IndicatorConfig(id="adx", params={"di_length": 14, "adx_smoothing": 14}, alias="tr_adx"),
        ]

    def generate_signals(self, df: pd.DataFrame, indicators: dict[str, dict[str, pd.Series]], params: dict[str, Any], allow_short: bool) -> list[int | None]:
        close = df["close"].to_numpy(dtype=float)
        ema20 = indicators["tr_ema20"]["value"].to_numpy(dtype=float)
        sma50 = indicators["tr_sma50"]["value"].to_numpy(dtype=float)
        rsi = indicators["tr_rsi14"]["value"].to_numpy(dtype=float)
        macd_l = indicators["tr_macd"]["macd"].to_numpy(dtype=float)
        macd_s = indicators["tr_macd"]["signal"].to_numpy(dtype=float)
        cci = indicators["tr_cci"]["value"].to_numpy(dtype=float)
        pdi = indicators["tr_adx"]["plus_di"].to_numpy(dtype=float)
        mdi = indicators["tr_adx"]["minus_di"].to_numpy(dtype=float)

        buy_t = float(params["buy_threshold"])
        sell_t = float(params["sell_threshold"])
        signals: list[int | None] = []
        for i, c in enumerate(close):
            if pd.isna(sma50[i]) or pd.isna(rsi[i]) or pd.isna(macd_s[i]) or pd.isna(cci[i]) or pd.isna(mdi[i]):
                signals.append(None)
                continue
            votes: list[float] = [
                1.0 if c > ema20[i] else -1.0,
                1.0 if c > sma50[i] else -1.0,
                1.0 if rsi[i] < 35 else (-1.0 if rsi[i] > 65 else 0.0),
                1.0 if macd_l[i] > macd_s[i] else -1.0,
                1.0 if cci[i] < -100 else (-1.0 if cci[i] > 100 else 0.0),
                1.0 if pdi[i] > mdi[i] else -1.0,
            ]
            score = sum(votes) / len(votes)
            if score >= buy_t:
                signals.append(1)
            elif score <= sell_t:
                signals.append(-1 if allow_short else 0)
            else:
                signals.append(0)
        return signals


class VortexStrategy(BaseStrategy):
    """TradingView Vortex Indicator (VI+ / VI-) crossover strategy."""

    spec = StrategySpec(
        id="vortex_strategy",
        name="Vortex Indicator Strategy",
        category="trend",
        description="Follows directional trend transitions when VI+ crosses above/below VI-.",
        supports_short=True,
        params=[StrategyParamSpec(name="period", label="Vortex Length", param_type="int", default=14, min_value=2, max_value=200, step=1)],
        default_indicators=[IndicatorConfig(id="vortex", params={"period": 14}, alias="vortex_main")],
    )

    def required_warmup_bars(self, params: dict[str, Any]) -> int:
        return int(params["period"]) + 2

    def indicator_configs(self, params: dict[str, Any]) -> list[IndicatorConfig]:
        return [IndicatorConfig(id="vortex", params={"period": params["period"]}, alias="vortex_main")]

    def generate_signals(self, df: pd.DataFrame, indicators: dict[str, dict[str, pd.Series]], params: dict[str, Any], allow_short: bool) -> list[int | None]:
        return _pair_cross_signals(
            indicators["vortex_main"]["vi_plus"].to_numpy(dtype=float),
            indicators["vortex_main"]["vi_minus"].to_numpy(dtype=float),
            allow_short,
        )


class WilliamsRStrategy(BaseStrategy):
    """TradingView Williams %R extreme reversal strategy."""

    spec = StrategySpec(
        id="williams_r_strategy",
        name="Williams %R Strategy",
        category="mean_reversion",
        description="Buys oversold Williams %R extremes (-80) and reverses at overbought levels (-20).",
        supports_short=True,
        params=[
            StrategyParamSpec(name="period", label="Length", param_type="int", default=14, min_value=2, max_value=200, step=1),
            StrategyParamSpec(name="oversold", label="Oversold", param_type="float", default=-80.0, min_value=-99.0, max_value=-51.0, step=1.0),
            StrategyParamSpec(name="overbought", label="Overbought", param_type="float", default=-20.0, min_value=-49.0, max_value=-1.0, step=1.0),
        ],
        default_indicators=[IndicatorConfig(id="williams_r", params={"period": 14}, alias="wr_main")],
    )

    def validate_params(self, raw_params: dict[str, Any] | None = None) -> dict[str, Any]:
        params = super().validate_params(raw_params)
        if params["oversold"] >= params["overbought"]:
            raise StrategyValidationError("oversold must be strictly less than overbought.")
        return params

    def required_warmup_bars(self, params: dict[str, Any]) -> int:
        return int(params["period"]) + 2

    def indicator_configs(self, params: dict[str, Any]) -> list[IndicatorConfig]:
        return [IndicatorConfig(id="williams_r", params={"period": params["period"]}, alias="wr_main")]

    def generate_signals(self, df: pd.DataFrame, indicators: dict[str, dict[str, pd.Series]], params: dict[str, Any], allow_short: bool) -> list[int | None]:
        return _band_oscillator_signals(
            indicators["wr_main"]["value"].to_numpy(dtype=float),
            float(params["oversold"]),
            float(params["overbought"]),
            allow_short,
        )


class VWAPStrategy(BaseStrategy):
    """VWAP trend-following or mean-reversion crossover strategy."""

    spec = StrategySpec(
        id="vwap_reversion",
        name="VWAP Strategy",
        category="trend",
        description="Trades price crosses above/below Volume Weighted Average Price as trend or mean-reversion.",
        supports_short=True,
        params=[
            StrategyParamSpec(name="anchor", label="Anchor", param_type="string", default="auto", options=["auto", "session", "cumulative"]),
            StrategyParamSpec(name="mode", label="Mode", param_type="string", default="trend", options=["trend", "mean_reversion"]),
        ],
        default_indicators=[IndicatorConfig(id="vwap", params={"anchor": "auto"}, alias="vwap_main")],
    )

    def required_warmup_bars(self, params: dict[str, Any]) -> int:
        return 5

    def indicator_configs(self, params: dict[str, Any]) -> list[IndicatorConfig]:
        return [IndicatorConfig(id="vwap", params={"anchor": params["anchor"]}, alias="vwap_main")]

    def generate_signals(self, df: pd.DataFrame, indicators: dict[str, dict[str, pd.Series]], params: dict[str, Any], allow_short: bool) -> list[int | None]:
        close = df["close"].to_numpy(dtype=float)
        vwap = indicators["vwap_main"]["value"].to_numpy(dtype=float)
        if params["mode"] == "trend":
            return _pair_cross_signals(close, vwap, allow_short)
        return _pair_cross_signals(vwap, close, allow_short)


BUILTIN_STRATEGIES: dict[str, BaseStrategy] = {
    s.spec.id: s
    for s in (
        MACrossoverStrategy(),
        RSIMeanReversionStrategy(),
        BollingerBandsStrategy(),
        MACDMomentumStrategy(),
        SupertrendStrategy(),
        ADXDIStrategy(),
        AroonTrendStrategy(),
        AwesomeOscillatorStrategy(),
        BarUpDnStrategy(),
        ChannelBreakoutStrategy(),
        CCIStrategy(),
        CMFStrategy(),
        ConsecutiveUpDownStrategy(),
        IchimokuCloudStrategy(),
        InsideBarStrategy(),
        KeltnerChannelsStrategy(),
        MomentumStrategy(),
        MFIStrategy(),
        OutsideBarStrategy(),
        ParabolicSARStrategy(),
        PivotExtensionStrategy(),
        ROCStrategy(),
        StochasticSlowStrategy(),
        StochRSIStrategy(),
        TechnicalRatingsStrategy(),
        VortexStrategy(),
        WilliamsRStrategy(),
        VWAPStrategy(),
    )
}
