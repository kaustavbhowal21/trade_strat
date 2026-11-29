"""Strictly causal technical indicator library and catalog."""

from __future__ import annotations

from typing import Any, Callable, Sequence

import numpy as np
import pandas as pd

from backend.models.backtest import (
    IndicatorConfig,
    IndicatorParamSpec,
    IndicatorSeriesOutput,
    IndicatorSpec,
)
from backend.models.market_data import OHLCVBar


class IndicatorValidationError(ValueError):
    """Raised when an indicator id or parameter configuration is invalid."""


INDICATOR_CATALOG: dict[str, IndicatorSpec] = {
    "sma": IndicatorSpec(
        id="sma",
        name="Simple Moving Average (SMA)",
        category="trend",
        pane="overlay",
        outputs=["value"],
        params=[
            IndicatorParamSpec(
                name="period", label="Period", param_type="int", default=20, min_value=1, max_value=500, step=1
            ),
            IndicatorParamSpec(
                name="source", label="Source", param_type="string", default="close", options=["open", "high", "low", "close"]
            ),
        ],
        description="Arithmetic rolling mean of price over N bars.",
    ),
    "ema": IndicatorSpec(
        id="ema",
        name="Exponential Moving Average (EMA)",
        category="trend",
        pane="overlay",
        outputs=["value"],
        params=[
            IndicatorParamSpec(
                name="period", label="Period", param_type="int", default=20, min_value=1, max_value=500, step=1
            ),
            IndicatorParamSpec(
                name="source", label="Source", param_type="string", default="close", options=["open", "high", "low", "close"]
            ),
        ],
        description="Exponentially weighted moving average giving higher weight to recent bars.",
    ),
    "wma": IndicatorSpec(
        id="wma",
        name="Weighted Moving Average (WMA)",
        category="trend",
        pane="overlay",
        outputs=["value"],
        params=[
            IndicatorParamSpec(
                name="period", label="Period", param_type="int", default=20, min_value=1, max_value=500, step=1
            ),
            IndicatorParamSpec(
                name="source", label="Source", param_type="string", default="close", options=["open", "high", "low", "close"]
            ),
        ],
        description="Linearly weighted moving average emphasizing recent closes.",
    ),
    "bollinger": IndicatorSpec(
        id="bollinger",
        name="Bollinger Bands",
        category="volatility",
        pane="overlay",
        outputs=["upper", "middle", "lower"],
        params=[
            IndicatorParamSpec(
                name="period", label="Period", param_type="int", default=20, min_value=2, max_value=500, step=1
            ),
            IndicatorParamSpec(
                name="std_dev", label="Std Dev", param_type="float", default=2.0, min_value=0.5, max_value=5.0, step=0.1
            ),
            IndicatorParamSpec(
                name="source", label="Source", param_type="string", default="close", options=["open", "high", "low", "close"]
            ),
        ],
        description="SMA center band with upper/lower population standard deviation envelopes.",
    ),
    "vwap": IndicatorSpec(
        id="vwap",
        name="Volume Weighted Average Price (VWAP)",
        category="volume",
        pane="overlay",
        outputs=["value"],
        params=[
            IndicatorParamSpec(
                name="anchor", label="Anchor", param_type="string", default="auto", options=["auto", "session", "cumulative"]
            ),
        ],
        description="Typical-price VWAP resetting per session on intraday bars or cumulative on daily+ bars.",
    ),
    "supertrend": IndicatorSpec(
        id="supertrend",
        name="Supertrend",
        category="trend",
        pane="overlay",
        outputs=["value", "direction"],
        params=[
            IndicatorParamSpec(
                name="period", label="ATR Period", param_type="int", default=10, min_value=1, max_value=200, step=1
            ),
            IndicatorParamSpec(
                name="multiplier", label="Multiplier", param_type="float", default=3.0, min_value=0.5, max_value=10.0, step=0.1
            ),
        ],
        description="ATR-based trailing trend band outputting trend level and direction (1 or -1).",
    ),
    "rsi": IndicatorSpec(
        id="rsi",
        name="Relative Strength Index (RSI)",
        category="momentum",
        pane="subpane",
        outputs=["value"],
        params=[
            IndicatorParamSpec(
                name="period", label="Period", param_type="int", default=14, min_value=2, max_value=200, step=1
            ),
            IndicatorParamSpec(
                name="source", label="Source", param_type="string", default="close", options=["open", "high", "low", "close"]
            ),
        ],
        description="Wilder-smoothed momentum oscillator scaled 0 to 100.",
    ),
    "macd": IndicatorSpec(
        id="macd",
        name="MACD",
        category="momentum",
        pane="subpane",
        outputs=["macd", "signal", "histogram"],
        params=[
            IndicatorParamSpec(
                name="fast", label="Fast EMA", param_type="int", default=12, min_value=2, max_value=200, step=1
            ),
            IndicatorParamSpec(
                name="slow", label="Slow EMA", param_type="int", default=26, min_value=3, max_value=300, step=1
            ),
            IndicatorParamSpec(
                name="signal", label="Signal EMA", param_type="int", default=9, min_value=2, max_value=200, step=1
            ),
            IndicatorParamSpec(
                name="source", label="Source", param_type="string", default="close", options=["open", "high", "low", "close"]
            ),
        ],
        description="Moving Average Convergence Divergence line, signal line, and histogram.",
    ),
    "atr": IndicatorSpec(
        id="atr",
        name="Average True Range (ATR)",
        category="volatility",
        pane="subpane",
        outputs=["value"],
        params=[
            IndicatorParamSpec(
                name="period", label="Period", param_type="int", default=14, min_value=1, max_value=200, step=1
            ),
        ],
        description="Wilder-smoothed true range measuring realized bar-to-bar volatility.",
    ),
    "stochastic": IndicatorSpec(
        id="stochastic",
        name="Stochastic Oscillator",
        category="momentum",
        pane="subpane",
        outputs=["k", "d"],
        params=[
            IndicatorParamSpec(
                name="k_period", label="%K Period", param_type="int", default=14, min_value=1, max_value=200, step=1
            ),
            IndicatorParamSpec(
                name="smooth_k", label="Smooth %K", param_type="int", default=3, min_value=1, max_value=50, step=1
            ),
            IndicatorParamSpec(
                name="d_period", label="%D Period", param_type="int", default=3, min_value=1, max_value=50, step=1
            ),
        ],
        description="Slow Stochastic %K and %D lines scaled 0 to 100.",
    ),
    "roc": IndicatorSpec(
        id="roc",
        name="Rate of Change (ROC %)",
        category="momentum",
        pane="subpane",
        outputs=["value"],
        params=[
            IndicatorParamSpec(
                name="period", label="Period", param_type="int", default=12, min_value=1, max_value=500, step=1
            ),
            IndicatorParamSpec(
                name="source", label="Source", param_type="string", default="close", options=["open", "high", "low", "close"]
            ),
        ],
        description="Percentage price change over the last N bars.",
    ),
    "volume_sma": IndicatorSpec(
        id="volume_sma",
        name="Volume SMA",
        category="volume",
        pane="subpane",
        outputs=["value"],
        params=[
            IndicatorParamSpec(
                name="period", label="Period", param_type="int", default=20, min_value=1, max_value=500, step=1
            ),
        ],
        description="Simple moving average of traded volume.",
    ),
    # --- Additional TradingView Trend Overlays ---
    "dema": IndicatorSpec(
        id="dema",
        name="Double EMA (DEMA)",
        category="trend",
        pane="overlay",
        outputs=["value"],
        params=[
            IndicatorParamSpec(name="period", label="Period", param_type="int", default=20, min_value=1, max_value=500, step=1),
            IndicatorParamSpec(name="source", label="Source", param_type="string", default="close", options=["open", "high", "low", "close"]),
        ],
        description="Double Exponential Moving Average reducing lag compared to standard EMA.",
    ),
    "tema": IndicatorSpec(
        id="tema",
        name="Triple EMA (TEMA)",
        category="trend",
        pane="overlay",
        outputs=["value"],
        params=[
            IndicatorParamSpec(name="period", label="Period", param_type="int", default=20, min_value=1, max_value=500, step=1),
            IndicatorParamSpec(name="source", label="Source", param_type="string", default="close", options=["open", "high", "low", "close"]),
        ],
        description="Triple Exponential Moving Average for ultra-low-lag trend tracking.",
    ),
    "hma": IndicatorSpec(
        id="hma",
        name="Hull Moving Average (HMA)",
        category="trend",
        pane="overlay",
        outputs=["value"],
        params=[
            IndicatorParamSpec(name="period", label="Period", param_type="int", default=16, min_value=2, max_value=500, step=1),
            IndicatorParamSpec(name="source", label="Source", param_type="string", default="close", options=["open", "high", "low", "close"]),
        ],
        description="Fast, smooth weighted moving average minimizing lag via sqrt(N) smoothing.",
    ),
    "rma": IndicatorSpec(
        id="rma",
        name="Smoothed Moving Average (RMA / SMMA)",
        category="trend",
        pane="overlay",
        outputs=["value"],
        params=[
            IndicatorParamSpec(name="period", label="Period", param_type="int", default=20, min_value=1, max_value=500, step=1),
            IndicatorParamSpec(name="source", label="Source", param_type="string", default="close", options=["open", "high", "low", "close"]),
        ],
        description="Wilder's smoothed moving average (alpha = 1/N) used inside RSI and ATR.",
    ),
    "vwma": IndicatorSpec(
        id="vwma",
        name="Volume Weighted Moving Average (VWMA)",
        category="trend",
        pane="overlay",
        outputs=["value"],
        params=[
            IndicatorParamSpec(name="period", label="Period", param_type="int", default=20, min_value=1, max_value=500, step=1),
        ],
        description="Moving average weighting each bar's close by traded volume.",
    ),
    "alma": IndicatorSpec(
        id="alma",
        name="Arnaud Legoux Moving Average (ALMA)",
        category="trend",
        pane="overlay",
        outputs=["value"],
        params=[
            IndicatorParamSpec(name="period", label="Window", param_type="int", default=20, min_value=2, max_value=500, step=1),
            IndicatorParamSpec(name="offset", label="Offset", param_type="float", default=0.85, min_value=0.0, max_value=1.0, step=0.05),
            IndicatorParamSpec(name="sigma", label="Sigma", param_type="float", default=6.0, min_value=0.5, max_value=20.0, step=0.5),
            IndicatorParamSpec(name="source", label="Source", param_type="string", default="close", options=["open", "high", "low", "close"]),
        ],
        description="Gaussian-weighted moving average balancing smoothness and responsiveness.",
    ),
    "kama": IndicatorSpec(
        id="kama",
        name="Kaufman Adaptive Moving Average (KAMA)",
        category="trend",
        pane="overlay",
        outputs=["value"],
        params=[
            IndicatorParamSpec(name="period", label="ER Period", param_type="int", default=10, min_value=2, max_value=200, step=1),
            IndicatorParamSpec(name="fast", label="Fast EMA", param_type="int", default=2, min_value=1, max_value=50, step=1),
            IndicatorParamSpec(name="slow", label="Slow EMA", param_type="int", default=30, min_value=2, max_value=200, step=1),
            IndicatorParamSpec(name="source", label="Source", param_type="string", default="close", options=["open", "high", "low", "close"]),
        ],
        description="Adaptive moving average adjusting smoothing speed via Efficiency Ratio.",
    ),
    "mcginley": IndicatorSpec(
        id="mcginley",
        name="McGinley Dynamic",
        category="trend",
        pane="overlay",
        outputs=["value"],
        params=[
            IndicatorParamSpec(name="period", label="Period", param_type="int", default=14, min_value=2, max_value=200, step=1),
            IndicatorParamSpec(name="k", label="Damping (k)", param_type="float", default=0.6, min_value=0.1, max_value=2.0, step=0.1),
            IndicatorParamSpec(name="source", label="Source", param_type="string", default="close", options=["open", "high", "low", "close"]),
        ],
        description="Self-adjusting moving average tracking market speed automatically.",
    ),
    "linreg": IndicatorSpec(
        id="linreg",
        name="Linear Regression Curve (LSMA)",
        category="trend",
        pane="overlay",
        outputs=["value"],
        params=[
            IndicatorParamSpec(name="period", label="Period", param_type="int", default=20, min_value=2, max_value=500, step=1),
            IndicatorParamSpec(name="source", label="Source", param_type="string", default="close", options=["open", "high", "low", "close"]),
        ],
        description="Least-squares linear regression endpoint value over a rolling window.",
    ),
    "ma_ribbon": IndicatorSpec(
        id="ma_ribbon",
        name="Moving Average Ribbon (4-MA)",
        category="trend",
        pane="overlay",
        outputs=["ma1", "ma2", "ma3", "ma4"],
        params=[
            IndicatorParamSpec(name="ma_type", label="MA Type", param_type="string", default="ema", options=["sma", "ema", "wma"]),
            IndicatorParamSpec(name="p1", label="Length 1", param_type="int", default=20, min_value=2, max_value=300, step=1),
            IndicatorParamSpec(name="p2", label="Length 2", param_type="int", default=50, min_value=3, max_value=400, step=1),
            IndicatorParamSpec(name="p3", label="Length 3", param_type="int", default=100, min_value=4, max_value=500, step=1),
            IndicatorParamSpec(name="p4", label="Length 4", param_type="int", default=200, min_value=5, max_value=500, step=1),
        ],
        description="Four-line moving average ribbon visualizing multi-timeframe trend alignment.",
    ),
    "sar": IndicatorSpec(
        id="sar",
        name="Parabolic SAR",
        category="trend",
        pane="overlay",
        outputs=["value", "direction"],
        params=[
            IndicatorParamSpec(name="start", label="Start AF", param_type="float", default=0.02, min_value=0.005, max_value=0.5, step=0.005),
            IndicatorParamSpec(name="increment", label="Step AF", param_type="float", default=0.02, min_value=0.005, max_value=0.5, step=0.005),
            IndicatorParamSpec(name="maximum", label="Max AF", param_type="float", default=0.2, min_value=0.02, max_value=1.0, step=0.02),
        ],
        description="Wilder's Parabolic Stop and Reverse plotted as price trailing dots.",
    ),
    "ichimoku": IndicatorSpec(
        id="ichimoku",
        name="Ichimoku Cloud",
        category="trend",
        pane="overlay",
        outputs=["tenkan", "kijun", "senkou_a", "senkou_b"],
        params=[
            IndicatorParamSpec(name="tenkan_period", label="Conversion (Tenkan)", param_type="int", default=9, min_value=2, max_value=100, step=1),
            IndicatorParamSpec(name="kijun_period", label="Base (Kijun)", param_type="int", default=26, min_value=3, max_value=200, step=1),
            IndicatorParamSpec(name="senkou_b_period", label="Leading Span B", param_type="int", default=52, min_value=4, max_value=300, step=1),
            IndicatorParamSpec(name="displacement", label="Displacement", param_type="int", default=26, min_value=0, max_value=100, step=1),
        ],
        description="Causal Ichimoku Kinko Hyo lines with forward-displaced Senkou Span A/B cloud bounds.",
    ),
    "alligator": IndicatorSpec(
        id="alligator",
        name="Williams Alligator",
        category="trend",
        pane="overlay",
        outputs=["jaw", "teeth", "lips"],
        params=[
            IndicatorParamSpec(name="jaw", label="Jaw Period", param_type="int", default=13, min_value=2, max_value=100, step=1),
            IndicatorParamSpec(name="teeth", label="Teeth Period", param_type="int", default=8, min_value=2, max_value=100, step=1),
            IndicatorParamSpec(name="lips", label="Lips Period", param_type="int", default=5, min_value=2, max_value=100, step=1),
        ],
        description="Bill Williams three displaced SMMA lines (Jaw, Teeth, Lips) on HL2.",
    ),
    "pivot_points": IndicatorSpec(
        id="pivot_points",
        name="Pivot Points Standard",
        category="trend",
        pane="overlay",
        outputs=["pivot", "r1", "s1", "r2", "s2"],
        params=[
            IndicatorParamSpec(name="timeframe", label="Anchor", param_type="string", default="auto", options=["auto", "daily", "weekly", "monthly"]),
        ],
        description="Traditional floor trader pivot support and resistance levels from prior completed sessions.",
    ),
    # --- Additional TradingView Volatility Overlays & Subpanes ---
    "donchian": IndicatorSpec(
        id="donchian",
        name="Donchian Channels",
        category="volatility",
        pane="overlay",
        outputs=["upper", "middle", "lower"],
        params=[
            IndicatorParamSpec(name="period", label="Length", param_type="int", default=20, min_value=2, max_value=500, step=1),
        ],
        description="Rolling N-bar highest high, lowest low, and channel midline.",
    ),
    "keltner": IndicatorSpec(
        id="keltner",
        name="Keltner Channels",
        category="volatility",
        pane="overlay",
        outputs=["upper", "middle", "lower"],
        params=[
            IndicatorParamSpec(name="ema_period", label="EMA Length", param_type="int", default=20, min_value=2, max_value=500, step=1),
            IndicatorParamSpec(name="atr_period", label="ATR Length", param_type="int", default=10, min_value=1, max_value=200, step=1),
            IndicatorParamSpec(name="multiplier", label="Multiplier", param_type="float", default=2.0, min_value=0.5, max_value=8.0, step=0.1),
        ],
        description="EMA center line with ATR-scaled upper and lower volatility envelopes.",
    ),
    "envelopes": IndicatorSpec(
        id="envelopes",
        name="Moving Average Envelopes",
        category="volatility",
        pane="overlay",
        outputs=["upper", "middle", "lower"],
        params=[
            IndicatorParamSpec(name="period", label="Length", param_type="int", default=20, min_value=2, max_value=500, step=1),
            IndicatorParamSpec(name="percent", label="Percent (%)", param_type="float", default=2.5, min_value=0.1, max_value=50.0, step=0.25),
            IndicatorParamSpec(name="source", label="Source", param_type="string", default="close", options=["open", "high", "low", "close"]),
        ],
        description="SMA center line flanked by fixed percentage upper and lower bands.",
    ),
    "bb_pct_b": IndicatorSpec(
        id="bb_pct_b",
        name="Bollinger Bands %B",
        category="volatility",
        pane="subpane",
        outputs=["value"],
        params=[
            IndicatorParamSpec(name="period", label="Period", param_type="int", default=20, min_value=2, max_value=500, step=1),
            IndicatorParamSpec(name="std_dev", label="Std Dev", param_type="float", default=2.0, min_value=0.5, max_value=5.0, step=0.1),
        ],
        description="Normalized position of price relative to Bollinger Bands (0 = lower, 1 = upper).",
    ),
    "bb_width": IndicatorSpec(
        id="bb_width",
        name="Bollinger Bands Width (BBW)",
        category="volatility",
        pane="subpane",
        outputs=["value"],
        params=[
            IndicatorParamSpec(name="period", label="Period", param_type="int", default=20, min_value=2, max_value=500, step=1),
            IndicatorParamSpec(name="std_dev", label="Std Dev", param_type="float", default=2.0, min_value=0.5, max_value=5.0, step=0.1),
        ],
        description="Percentage spread between upper and lower Bollinger Bands for squeeze detection.",
    ),
    "natr": IndicatorSpec(
        id="natr",
        name="Normalized ATR (NATR %)",
        category="volatility",
        pane="subpane",
        outputs=["value"],
        params=[
            IndicatorParamSpec(name="period", label="Period", param_type="int", default=14, min_value=1, max_value=200, step=1),
        ],
        description="ATR expressed as a percentage of closing price for cross-asset comparison.",
    ),
    "hv": IndicatorSpec(
        id="hv",
        name="Historical Volatility (HV %)",
        category="volatility",
        pane="subpane",
        outputs=["value"],
        params=[
            IndicatorParamSpec(name="period", label="Period", param_type="int", default=20, min_value=2, max_value=252, step=1),
        ],
        description="Annualized standard deviation of log returns in percent.",
    ),
    "choppiness": IndicatorSpec(
        id="choppiness",
        name="Choppiness Index (CHOP)",
        category="volatility",
        pane="subpane",
        outputs=["value"],
        params=[
            IndicatorParamSpec(name="period", label="Period", param_type="int", default=14, min_value=2, max_value=200, step=1),
        ],
        description="Measures market choppiness vs. directional trending on a 0 to 100 scale.",
    ),
    "mass_index": IndicatorSpec(
        id="mass_index",
        name="Mass Index",
        category="volatility",
        pane="subpane",
        outputs=["value"],
        params=[
            IndicatorParamSpec(name="ema_period", label="EMA Length", param_type="int", default=9, min_value=2, max_value=100, step=1),
            IndicatorParamSpec(name="sum_period", label="Sum Length", param_type="int", default=25, min_value=2, max_value=200, step=1),
        ],
        description="Range-expansion reversal detector based on smoothed high-low ratio.",
    ),
    # --- Additional TradingView Momentum & Trend Strength Oscillators ---
    "adx": IndicatorSpec(
        id="adx",
        name="Directional Movement / ADX",
        category="momentum",
        pane="subpane",
        outputs=["adx", "plus_di", "minus_di"],
        params=[
            IndicatorParamSpec(name="di_length", label="DI Length", param_type="int", default=14, min_value=2, max_value=200, step=1),
            IndicatorParamSpec(name="adx_smoothing", label="ADX Smoothing", param_type="int", default=14, min_value=2, max_value=200, step=1),
        ],
        description="Average Directional Index (ADX) paired with +DI and -DI trend strength lines.",
    ),
    "aroon": IndicatorSpec(
        id="aroon",
        name="Aroon",
        category="momentum",
        pane="subpane",
        outputs=["up", "down", "osc"],
        params=[
            IndicatorParamSpec(name="period", label="Length", param_type="int", default=14, min_value=2, max_value=200, step=1),
        ],
        description="Aroon Up, Aroon Down, and Aroon Oscillator tracking time since N-bar highs/lows.",
    ),
    "awesome": IndicatorSpec(
        id="awesome",
        name="Awesome Oscillator (AO)",
        category="momentum",
        pane="subpane",
        outputs=["value"],
        params=[
            IndicatorParamSpec(name="fast", label="Fast SMA", param_type="int", default=5, min_value=1, max_value=100, step=1),
            IndicatorParamSpec(name="slow", label="Slow SMA", param_type="int", default=34, min_value=2, max_value=200, step=1),
        ],
        description="Bill Williams HL2 midpoint momentum histogram (Fast SMA - Slow SMA).",
    ),
    "cci": IndicatorSpec(
        id="cci",
        name="Commodity Channel Index (CCI)",
        category="momentum",
        pane="subpane",
        outputs=["value"],
        params=[
            IndicatorParamSpec(name="period", label="Length", param_type="int", default=20, min_value=2, max_value=500, step=1),
        ],
        description="Measures typical price deviation from its rolling statistical mean.",
    ),
    "cmo": IndicatorSpec(
        id="cmo",
        name="Chande Momentum Oscillator (CMO)",
        category="momentum",
        pane="subpane",
        outputs=["value"],
        params=[
            IndicatorParamSpec(name="period", label="Length", param_type="int", default=9, min_value=1, max_value=200, step=1),
            IndicatorParamSpec(name="source", label="Source", param_type="string", default="close", options=["open", "high", "low", "close"]),
        ],
        description="Net momentum oscillator scaled between -100 and +100.",
    ),
    "coppock": IndicatorSpec(
        id="coppock",
        name="Coppock Curve",
        category="momentum",
        pane="subpane",
        outputs=["value"],
        params=[
            IndicatorParamSpec(name="wma_period", label="WMA Length", param_type="int", default=10, min_value=2, max_value=100, step=1),
            IndicatorParamSpec(name="long_roc", label="Long ROC", param_type="int", default=14, min_value=2, max_value=200, step=1),
            IndicatorParamSpec(name="short_roc", label="Short ROC", param_type="int", default=11, min_value=1, max_value=200, step=1),
        ],
        description="Long-term momentum oscillator smoothing the sum of two ROC lengths with WMA.",
    ),
    "dpo": IndicatorSpec(
        id="dpo",
        name="Detrended Price Oscillator (DPO)",
        category="momentum",
        pane="subpane",
        outputs=["value"],
        params=[
            IndicatorParamSpec(name="period", label="Period", param_type="int", default=21, min_value=2, max_value=300, step=1),
        ],
        description="Causal cycle oscillator comparing close against shifted rolling SMA.",
    ),
    "fisher": IndicatorSpec(
        id="fisher",
        name="Fisher Transform",
        category="momentum",
        pane="subpane",
        outputs=["fisher", "signal"],
        params=[
            IndicatorParamSpec(name="period", label="Length", param_type="int", default=9, min_value=2, max_value=200, step=1),
        ],
        description="Ehlers Gaussian-like inverse hyperbolic transform highlighting sharp turning points.",
    ),
    "kst": IndicatorSpec(
        id="kst",
        name="Know Sure Thing (KST)",
        category="momentum",
        pane="subpane",
        outputs=["kst", "signal"],
        params=[
            IndicatorParamSpec(name="signal_period", label="Signal Length", param_type="int", default=9, min_value=2, max_value=100, step=1),
        ],
        description="Pring's four-cycle weighted Rate-of-Change oscillator and SMA signal line.",
    ),
    "momentum": IndicatorSpec(
        id="momentum",
        name="Momentum (MOM)",
        category="momentum",
        pane="subpane",
        outputs=["value"],
        params=[
            IndicatorParamSpec(name="period", label="Length", param_type="int", default=10, min_value=1, max_value=500, step=1),
            IndicatorParamSpec(name="source", label="Source", param_type="string", default="close", options=["open", "high", "low", "close"]),
        ],
        description="Raw N-bar price change (price[t] - price[t-N]).",
    ),
    "ppo": IndicatorSpec(
        id="ppo",
        name="Price Oscillator (PPO)",
        category="momentum",
        pane="subpane",
        outputs=["ppo", "signal", "histogram"],
        params=[
            IndicatorParamSpec(name="fast", label="Fast EMA", param_type="int", default=12, min_value=2, max_value=200, step=1),
            IndicatorParamSpec(name="slow", label="Slow EMA", param_type="int", default=26, min_value=3, max_value=300, step=1),
            IndicatorParamSpec(name="signal", label="Signal EMA", param_type="int", default=9, min_value=2, max_value=200, step=1),
            IndicatorParamSpec(name="source", label="Source", param_type="string", default="close", options=["open", "high", "low", "close"]),
        ],
        description="Percentage Price Oscillator normalizing MACD difference by slow EMA.",
    ),
    "stoch_rsi": IndicatorSpec(
        id="stoch_rsi",
        name="Stochastic RSI",
        category="momentum",
        pane="subpane",
        outputs=["k", "d"],
        params=[
            IndicatorParamSpec(name="rsi_period", label="RSI Length", param_type="int", default=14, min_value=2, max_value=200, step=1),
            IndicatorParamSpec(name="stoch_period", label="Stoch Length", param_type="int", default=14, min_value=2, max_value=200, step=1),
            IndicatorParamSpec(name="smooth_k", label="Smooth K", param_type="int", default=3, min_value=1, max_value=50, step=1),
            IndicatorParamSpec(name="smooth_d", label="Smooth D", param_type="int", default=3, min_value=1, max_value=50, step=1),
        ],
        description="Stochastic oscillator computed over RSI values on a 0 to 100 scale.",
    ),
    "trix": IndicatorSpec(
        id="trix",
        name="TRIX",
        category="momentum",
        pane="subpane",
        outputs=["trix", "signal"],
        params=[
            IndicatorParamSpec(name="period", label="Length", param_type="int", default=18, min_value=2, max_value=200, step=1),
            IndicatorParamSpec(name="signal_period", label="Signal Length", param_type="int", default=9, min_value=2, max_value=100, step=1),
        ],
        description="1-bar percent rate of change of a triple-smoothed EMA.",
    ),
    "tsi": IndicatorSpec(
        id="tsi",
        name="True Strength Index (TSI)",
        category="momentum",
        pane="subpane",
        outputs=["tsi", "signal"],
        params=[
            IndicatorParamSpec(name="long_period", label="Long EMA", param_type="int", default=25, min_value=2, max_value=200, step=1),
            IndicatorParamSpec(name="short_period", label="Short EMA", param_type="int", default=13, min_value=1, max_value=100, step=1),
            IndicatorParamSpec(name="signal_period", label="Signal EMA", param_type="int", default=13, min_value=1, max_value=100, step=1),
        ],
        description="Double-smoothed momentum ratio oscillating between -100 and +100.",
    ),
    "ultimate": IndicatorSpec(
        id="ultimate",
        name="Ultimate Oscillator (UO)",
        category="momentum",
        pane="subpane",
        outputs=["value"],
        params=[
            IndicatorParamSpec(name="fast", label="Fast Length", param_type="int", default=7, min_value=2, max_value=100, step=1),
            IndicatorParamSpec(name="mid", label="Mid Length", param_type="int", default=14, min_value=3, max_value=200, step=1),
            IndicatorParamSpec(name="slow", label="Slow Length", param_type="int", default=28, min_value=4, max_value=300, step=1),
        ],
        description="Larry Williams weighted buying-pressure oscillator across three timeframes.",
    ),
    "vortex": IndicatorSpec(
        id="vortex",
        name="Vortex Indicator (VI)",
        category="momentum",
        pane="subpane",
        outputs=["vi_plus", "vi_minus"],
        params=[
            IndicatorParamSpec(name="period", label="Length", param_type="int", default=14, min_value=2, max_value=200, step=1),
        ],
        description="Positive and negative vortex trend-reversal oscillators (VI+ and VI-).",
    ),
    "williams_r": IndicatorSpec(
        id="williams_r",
        name="Williams %R",
        category="momentum",
        pane="subpane",
        outputs=["value"],
        params=[
            IndicatorParamSpec(name="period", label="Length", param_type="int", default=14, min_value=2, max_value=200, step=1),
        ],
        description="Fast close location momentum oscillator scaled from -100 (oversold) to 0.",
    ),
    "rvi": IndicatorSpec(
        id="rvi",
        name="Relative Vigor Index (RVI)",
        category="momentum",
        pane="subpane",
        outputs=["rvi", "signal"],
        params=[
            IndicatorParamSpec(name="period", label="Length", param_type="int", default=10, min_value=2, max_value=200, step=1),
        ],
        description="Compares bar close-open conviction against full high-low trading range.",
    ),
    "bop": IndicatorSpec(
        id="bop",
        name="Balance of Power (BOP)",
        category="momentum",
        pane="subpane",
        outputs=["value"],
        params=[
            IndicatorParamSpec(name="smooth", label="Smoothing SMA", param_type="int", default=14, min_value=1, max_value=200, step=1),
        ],
        description="Measures buyer vs. seller strength via smoothed (Close - Open) / (High - Low).",
    ),
    # --- Additional TradingView Volume Indicators ---
    "obv": IndicatorSpec(
        id="obv",
        name="On Balance Volume (OBV)",
        category="volume",
        pane="subpane",
        outputs=["value"],
        params=[],
        description="Cumulative signed volume tracking institutional accumulation/distribution.",
    ),
    "adl": IndicatorSpec(
        id="adl",
        name="Accumulation / Distribution (A/D)",
        category="volume",
        pane="subpane",
        outputs=["value"],
        params=[],
        description="Cumulative Close Location Value (CLV) weighted by bar volume.",
    ),
    "cmf": IndicatorSpec(
        id="cmf",
        name="Chaikin Money Flow (CMF)",
        category="volume",
        pane="subpane",
        outputs=["value"],
        params=[
            IndicatorParamSpec(name="period", label="Length", param_type="int", default=20, min_value=2, max_value=200, step=1),
        ],
        description="Volume-weighted buying/selling pressure oscillating between -1 and +1.",
    ),
    "mfi": IndicatorSpec(
        id="mfi",
        name="Money Flow Index (MFI)",
        category="volume",
        pane="subpane",
        outputs=["value"],
        params=[
            IndicatorParamSpec(name="period", label="Length", param_type="int", default=14, min_value=2, max_value=200, step=1),
        ],
        description="Volume-weighted RSI measuring money flow overbought/oversold extremes.",
    ),
    "chaikin_osc": IndicatorSpec(
        id="chaikin_osc",
        name="Chaikin Oscillator",
        category="volume",
        pane="subpane",
        outputs=["value"],
        params=[
            IndicatorParamSpec(name="fast", label="Fast EMA", param_type="int", default=3, min_value=1, max_value=100, step=1),
            IndicatorParamSpec(name="slow", label="Slow EMA", param_type="int", default=10, min_value=2, max_value=200, step=1),
        ],
        description="Momentum of the Accumulation/Distribution line (Fast EMA - Slow EMA).",
    ),
    "elder_force": IndicatorSpec(
        id="elder_force",
        name="Elder's Force Index (EFI)",
        category="volume",
        pane="subpane",
        outputs=["value"],
        params=[
            IndicatorParamSpec(name="period", label="EMA Length", param_type="int", default=13, min_value=1, max_value=200, step=1),
        ],
        description="Combines price change magnitude and volume via EMA smoothing.",
    ),
    "eom": IndicatorSpec(
        id="eom",
        name="Ease of Movement (EOM)",
        category="volume",
        pane="subpane",
        outputs=["value"],
        params=[
            IndicatorParamSpec(name="period", label="Length", param_type="int", default=14, min_value=1, max_value=200, step=1),
            IndicatorParamSpec(name="divisor", label="Volume Divisor", param_type="int", default=10000, min_value=1, max_value=10000000, step=1000),
        ],
        description="Relates price advance to volume required to move the midpoint.",
    ),
    "klinger": IndicatorSpec(
        id="klinger",
        name="Klinger Oscillator (KVO)",
        category="volume",
        pane="subpane",
        outputs=["kvo", "signal"],
        params=[
            IndicatorParamSpec(name="fast", label="Fast EMA", param_type="int", default=34, min_value=2, max_value=200, step=1),
            IndicatorParamSpec(name="slow", label="Slow EMA", param_type="int", default=55, min_value=3, max_value=300, step=1),
            IndicatorParamSpec(name="signal", label="Signal EMA", param_type="int", default=13, min_value=2, max_value=100, step=1),
        ],
        description="Long-range volume-force trend oscillator with EMA signal line.",
    ),
    "pvt": IndicatorSpec(
        id="pvt",
        name="Price Volume Trend (PVT)",
        category="volume",
        pane="subpane",
        outputs=["value"],
        params=[],
        description="Cumulative percentage-price-change weighted volume trend.",
    ),
    "vwmacd": IndicatorSpec(
        id="vwmacd",
        name="Volume Weighted MACD",
        category="volume",
        pane="subpane",
        outputs=["macd", "signal", "histogram"],
        params=[
            IndicatorParamSpec(name="fast", label="Fast VWMA", param_type="int", default=12, min_value=2, max_value=200, step=1),
            IndicatorParamSpec(name="slow", label="Slow VWMA", param_type="int", default=26, min_value=3, max_value=300, step=1),
            IndicatorParamSpec(name="signal", label="Signal EMA", param_type="int", default=9, min_value=2, max_value=200, step=1),
        ],
        description="MACD constructed from Volume Weighted Moving Averages instead of EMAs.",
    ),
    "nvi_pvi": IndicatorSpec(
        id="nvi_pvi",
        name="Negative & Positive Volume Index",
        category="volume",
        pane="subpane",
        outputs=["nvi", "pvi"],
        params=[],
        description="Tracks cumulative returns on volume contraction (NVI) vs. volume expansion (PVT/PVI).",
    ),
}


def list_indicator_specs() -> list[IndicatorSpec]:
    """Return catalog metadata for all supported technical indicators."""
    return list(INDICATOR_CATALOG.values())


def bars_to_dataframe(bars: Sequence[OHLCVBar]) -> pd.DataFrame:
    """Convert OHLCVBar objects into a canonical float DataFrame preserving bar order."""
    if not bars:
        return pd.DataFrame(
            columns=["timestamp", "time", "open", "high", "low", "close", "volume"]
        )

    return pd.DataFrame(
        {
            "timestamp": [b.timestamp for b in bars],
            "time": [b.time for b in bars],
            "open": [float(b.open) for b in bars],
            "high": [float(b.high) for b in bars],
            "low": [float(b.low) for b in bars],
            "close": [float(b.close) for b in bars],
            "volume": [float(b.volume) for b in bars],
        }
    )


def _resolve_params(spec: IndicatorSpec, raw_params: dict[str, Any]) -> dict[str, Any]:
    resolved: dict[str, Any] = {}
    allowed_names = {p.name for p in spec.params}
    unknown = set(raw_params.keys()) - allowed_names
    if unknown:
        raise IndicatorValidationError(
            f"Unknown parameters for '{spec.id}': {sorted(unknown)}"
        )

    for p in spec.params:
        val = raw_params.get(p.name, p.default)
        if p.param_type == "int":
            if isinstance(val, bool):
                raise IndicatorValidationError(
                    f"Parameter '{p.name}' for '{spec.id}' must be an integer."
                )
            try:
                num = int(val)
            except (TypeError, ValueError) as exc:
                raise IndicatorValidationError(
                    f"Parameter '{p.name}' for '{spec.id}' must be an integer."
                ) from exc
            if p.min_value is not None and num < p.min_value:
                raise IndicatorValidationError(
                    f"Parameter '{p.name}' for '{spec.id}' must be >= {int(p.min_value)}."
                )
            if p.max_value is not None and num > p.max_value:
                raise IndicatorValidationError(
                    f"Parameter '{p.name}' for '{spec.id}' must be <= {int(p.max_value)}."
                )
            resolved[p.name] = num
        elif p.param_type == "float":
            if isinstance(val, bool):
                raise IndicatorValidationError(
                    f"Parameter '{p.name}' for '{spec.id}' must be a number."
                )
            try:
                fnum = float(val)
            except (TypeError, ValueError) as exc:
                raise IndicatorValidationError(
                    f"Parameter '{p.name}' for '{spec.id}' must be a number."
                ) from exc
            if not np.isfinite(fnum):
                raise IndicatorValidationError(
                    f"Parameter '{p.name}' for '{spec.id}' must be finite."
                )
            if p.min_value is not None and fnum < p.min_value:
                raise IndicatorValidationError(
                    f"Parameter '{p.name}' for '{spec.id}' must be >= {p.min_value}."
                )
            if p.max_value is not None and fnum > p.max_value:
                raise IndicatorValidationError(
                    f"Parameter '{p.name}' for '{spec.id}' must be <= {p.max_value}."
                )
            resolved[p.name] = fnum
        else:
            sval = str(val).strip().lower()
            if p.options and sval not in p.options:
                raise IndicatorValidationError(
                    f"Parameter '{p.name}' for '{spec.id}' must be one of {p.options}."
                )
            resolved[p.name] = sval

    if "fast" in resolved and "slow" in resolved and resolved["fast"] >= resolved["slow"]:
        raise IndicatorValidationError(
            f"'{spec.id}' 'fast' period must be strictly smaller than 'slow' period."
        )

    return resolved


def default_indicator_key(ind_id: str, params: dict[str, Any]) -> str:
    """Build a deterministic identifier for an indicator instance."""
    parts = [ind_id]
    for key in params:
        if key == "source" and params[key] == "close":
            continue
        if key == "anchor" and params[key] == "auto":
            continue
        parts.append(str(params[key]))
    return "_".join(parts)


def _to_json_list(series: pd.Series) -> list[float | None]:
    result: list[float | None] = []
    for val in series.to_numpy(dtype=float):
        if np.isfinite(val):
            result.append(float(val))
        else:
            result.append(None)
    return result


def compute_sma(series: pd.Series, period: int) -> pd.Series:
    return series.rolling(window=period, min_periods=period).mean()


def compute_ema(series: pd.Series, period: int) -> pd.Series:
    return series.ewm(span=period, adjust=False, min_periods=period).mean()


def compute_wma(series: pd.Series, period: int) -> pd.Series:
    weights = np.arange(1, period + 1, dtype=float)
    denom = weights.sum()
    return series.rolling(window=period, min_periods=period).apply(
        lambda vals: float(np.dot(vals, weights) / denom),
        raw=True,
    )


def compute_bollinger(
    series: pd.Series, period: int, std_dev: float
) -> dict[str, pd.Series]:
    middle = compute_sma(series, period)
    std = series.rolling(window=period, min_periods=period).std(ddof=0)
    upper = middle + std_dev * std
    lower = middle - std_dev * std
    return {"upper": upper, "middle": middle, "lower": lower}


def compute_atr(df: pd.DataFrame, period: int) -> pd.Series:
    return compute_rma(_true_range(df), period)


def compute_vwap(df: pd.DataFrame, anchor: str = "auto") -> pd.Series:
    if df.empty:
        return pd.Series(dtype=float, index=df.index)

    typical = (df["high"] + df["low"] + df["close"]) / 3.0
    volume = df["volume"].clip(lower=0.0)
    pv = typical * volume

    use_session = anchor == "session" or (
        anchor == "auto" and "T" in str(df["time"].iloc[0])
    )
    if use_session:
        sessions = df["time"].astype(str).str.slice(0, 10)
        cum_pv = pv.groupby(sessions, sort=False).cumsum()
        cum_vol = volume.groupby(sessions, sort=False).cumsum()
    else:
        cum_pv = pv.cumsum()
        cum_vol = volume.cumsum()

    return pd.Series(
        np.where(cum_vol > 0, cum_pv / cum_vol, np.nan),
        index=df.index,
        dtype=float,
    )


def compute_supertrend(
    df: pd.DataFrame, period: int, multiplier: float
) -> dict[str, pd.Series]:
    n = len(df)
    if n == 0:
        empty = pd.Series(dtype=float, index=df.index)
        return {"value": empty, "direction": empty}

    atr = compute_atr(df, period).to_numpy(dtype=float)
    high = df["high"].to_numpy(dtype=float)
    low = df["low"].to_numpy(dtype=float)
    close = df["close"].to_numpy(dtype=float)
    hl2 = (high + low) / 2.0

    basic_upper = hl2 + multiplier * atr
    basic_lower = hl2 - multiplier * atr

    final_upper = np.full(n, np.nan, dtype=float)
    final_lower = np.full(n, np.nan, dtype=float)
    supertrend = np.full(n, np.nan, dtype=float)
    direction = np.full(n, np.nan, dtype=float)

    first_valid = next((i for i in range(n) if np.isfinite(atr[i])), None)
    if first_valid is None:
        return {
            "value": pd.Series(supertrend, index=df.index),
            "direction": pd.Series(direction, index=df.index),
        }

    final_upper[first_valid] = basic_upper[first_valid]
    final_lower[first_valid] = basic_lower[first_valid]
    direction[first_valid] = (
        1.0 if close[first_valid] >= final_lower[first_valid] else -1.0
    )
    supertrend[first_valid] = (
        final_lower[first_valid]
        if direction[first_valid] > 0
        else final_upper[first_valid]
    )

    for i in range(first_valid + 1, n):
        if basic_upper[i] < final_upper[i - 1] or close[i - 1] > final_upper[i - 1]:
            final_upper[i] = basic_upper[i]
        else:
            final_upper[i] = final_upper[i - 1]

        if basic_lower[i] > final_lower[i - 1] or close[i - 1] < final_lower[i - 1]:
            final_lower[i] = basic_lower[i]
        else:
            final_lower[i] = final_lower[i - 1]

        prev_dir = direction[i - 1]
        if prev_dir > 0:
            curr_dir = -1.0 if close[i] < final_lower[i] else 1.0
        else:
            curr_dir = 1.0 if close[i] > final_upper[i] else -1.0

        direction[i] = curr_dir
        supertrend[i] = final_lower[i] if curr_dir > 0 else final_upper[i]

    return {
        "value": pd.Series(supertrend, index=df.index),
        "direction": pd.Series(direction, index=df.index),
    }


def compute_rsi(series: pd.Series, period: int) -> pd.Series:
    if len(series) == 0:
        return pd.Series(dtype=float, index=series.index)

    delta = series.diff()
    gain = delta.clip(lower=0.0)
    loss = (-delta).clip(lower=0.0)

    avg_gain = gain.ewm(alpha=1.0 / period, adjust=False, min_periods=period).mean()
    avg_loss = loss.ewm(alpha=1.0 / period, adjust=False, min_periods=period).mean()

    rsi = np.full(len(series), np.nan, dtype=float)
    ag = avg_gain.to_numpy(dtype=float)
    al = avg_loss.to_numpy(dtype=float)

    for i in range(len(series)):
        if not (np.isfinite(ag[i]) and np.isfinite(al[i])):
            continue
        if al[i] == 0.0 and ag[i] == 0.0:
            rsi[i] = 50.0
        elif al[i] == 0.0:
            rsi[i] = 100.0
        else:
            rs = ag[i] / al[i]
            rsi[i] = 100.0 - (100.0 / (1.0 + rs))

    return pd.Series(rsi, index=series.index, dtype=float)


def compute_macd(
    series: pd.Series, fast: int, slow: int, signal: int
) -> dict[str, pd.Series]:
    ema_fast = compute_ema(series, fast)
    ema_slow = compute_ema(series, slow)
    macd_line = ema_fast - ema_slow
    signal_line = macd_line.ewm(span=signal, adjust=False, min_periods=signal).mean()
    histogram = macd_line - signal_line
    return {"macd": macd_line, "signal": signal_line, "histogram": histogram}


def compute_stochastic(
    df: pd.DataFrame, k_period: int, smooth_k: int, d_period: int
) -> dict[str, pd.Series]:
    lowest = df["low"].rolling(window=k_period, min_periods=k_period).min()
    highest = df["high"].rolling(window=k_period, min_periods=k_period).max()
    span = highest - lowest

    raw_k = pd.Series(
        np.where(
            lowest.notna() & highest.notna(),
            np.where(span > 0, 100.0 * (df["close"] - lowest) / span, 50.0),
            np.nan,
        ),
        index=df.index,
        dtype=float,
    )
    k = raw_k.rolling(window=smooth_k, min_periods=smooth_k).mean()
    d = k.rolling(window=d_period, min_periods=d_period).mean()
    return {"k": k, "d": d}


def compute_roc(series: pd.Series, period: int) -> pd.Series:
    prev = series.shift(period)
    return pd.Series(
        np.where(prev > 0, ((series / prev) - 1.0) * 100.0, np.nan),
        index=series.index,
        dtype=float,
    )


def _true_range(df: pd.DataFrame) -> pd.Series:
    high = df["high"]
    low = df["low"]
    prev_close = df["close"].shift(1)
    return pd.concat(
        [
            high - low,
            (high - prev_close).abs(),
            (low - prev_close).abs(),
        ],
        axis=1,
    ).max(axis=1)


def compute_rma(series: pd.Series, period: int) -> pd.Series:
    return series.ewm(alpha=1.0 / period, adjust=False, min_periods=period).mean()


def compute_dema(series: pd.Series, period: int) -> pd.Series:
    e1 = compute_ema(series, period)
    e2 = compute_ema(e1, period)
    return 2.0 * e1 - e2


def compute_tema(series: pd.Series, period: int) -> pd.Series:
    e1 = compute_ema(series, period)
    e2 = compute_ema(e1, period)
    e3 = compute_ema(e2, period)
    return 3.0 * e1 - 3.0 * e2 + e3


def compute_hma(series: pd.Series, period: int) -> pd.Series:
    half = max(1, period // 2)
    sqrt_len = max(1, int(round(np.sqrt(period))))
    wma_half = compute_wma(series, half)
    wma_full = compute_wma(series, period)
    return compute_wma(2.0 * wma_half - wma_full, sqrt_len)


def compute_vwma(df: pd.DataFrame, period: int) -> pd.Series:
    vol = df["volume"].clip(lower=0.0)
    pv = compute_sma(df["close"] * vol, period)
    v = compute_sma(vol, period)
    return pd.Series(
        np.where(v > 0, pv / v, np.nan),
        index=df.index,
        dtype=float,
    )


def compute_alma(
    series: pd.Series, period: int, offset: float = 0.85, sigma: float = 6.0
) -> pd.Series:
    m = offset * (period - 1)
    s = max(period / sigma, 1e-9)
    idx = np.arange(period, dtype=float)
    weights = np.exp(-((idx - m) ** 2) / (2.0 * s * s))
    weights /= weights.sum()
    return series.rolling(window=period, min_periods=period).apply(
        lambda vals: float(np.dot(vals, weights)),
        raw=True,
    )


def compute_kama(
    series: pd.Series, period: int = 10, fast: int = 2, slow: int = 30
) -> pd.Series:
    arr = series.to_numpy(dtype=float)
    n = len(arr)
    out = np.full(n, np.nan, dtype=float)
    if n < period + 1:
        return pd.Series(out, index=series.index, dtype=float)

    fast_sc = 2.0 / (fast + 1.0)
    slow_sc = 2.0 / (slow + 1.0)
    out[period - 1] = arr[period - 1]
    for i in range(period, n):
        change = abs(arr[i] - arr[i - period])
        volatility = float(np.sum(np.abs(np.diff(arr[i - period : i + 1]))))
        er = (change / volatility) if volatility > 0.0 else 0.0
        sc = (er * (fast_sc - slow_sc) + slow_sc) ** 2
        prev = out[i - 1] if np.isfinite(out[i - 1]) else arr[i - 1]
        out[i] = prev + sc * (arr[i] - prev)
    return pd.Series(out, index=series.index, dtype=float)


def compute_mcginley(series: pd.Series, period: int = 14, k: float = 0.6) -> pd.Series:
    arr = series.to_numpy(dtype=float)
    n = len(arr)
    out = np.full(n, np.nan, dtype=float)
    if n == 0:
        return pd.Series(out, index=series.index, dtype=float)
    out[0] = arr[0]
    for i in range(1, n):
        prev = out[i - 1]
        if prev > 0.0 and arr[i] > 0.0:
            ratio = arr[i] / prev
            denom = k * period * (ratio ** 4)
            out[i] = prev + (arr[i] - prev) / denom if denom > 0.0 else arr[i]
        else:
            out[i] = arr[i]
    return pd.Series(out, index=series.index, dtype=float)


def compute_linreg(series: pd.Series, period: int) -> pd.Series:
    x = np.arange(period, dtype=float)
    x_mean = x.mean()
    x_diff = x - x_mean
    denom = float(np.dot(x_diff, x_diff))

    def _endpoint(vals: np.ndarray) -> float:
        y_mean = float(vals.mean())
        if denom == 0.0:
            return y_mean
        slope = float(np.dot(x_diff, vals - y_mean) / denom)
        return y_mean + slope * (period - 1 - x_mean)

    return series.rolling(window=period, min_periods=period).apply(
        _endpoint,
        raw=True,
    )


def _ma_by_type(series: pd.Series, ma_type: str, period: int) -> pd.Series:
    if ma_type == "sma":
        return compute_sma(series, period)
    if ma_type == "wma":
        return compute_wma(series, period)
    return compute_ema(series, period)


def compute_ma_ribbon(
    series: pd.Series, ma_type: str, p1: int, p2: int, p3: int, p4: int
) -> dict[str, pd.Series]:
    return {
        "ma1": _ma_by_type(series, ma_type, p1),
        "ma2": _ma_by_type(series, ma_type, p2),
        "ma3": _ma_by_type(series, ma_type, p3),
        "ma4": _ma_by_type(series, ma_type, p4),
    }


def compute_sar(
    df: pd.DataFrame, start: float = 0.02, increment: float = 0.02, maximum: float = 0.2
) -> dict[str, pd.Series]:
    n = len(df)
    if n == 0:
        empty = pd.Series(dtype=float, index=df.index)
        return {"value": empty, "direction": empty}

    high = df["high"].to_numpy(dtype=float)
    low = df["low"].to_numpy(dtype=float)
    close = df["close"].to_numpy(dtype=float)

    sar = np.full(n, np.nan, dtype=float)
    direction = np.full(n, np.nan, dtype=float)
    if n < 2:
        direction[:] = 1.0
        sar[:] = low[0]
        return {
            "value": pd.Series(sar, index=df.index),
            "direction": pd.Series(direction, index=df.index),
        }

    is_long = close[1] >= close[0]
    ep = high[1] if is_long else low[1]
    sar_val = low[0] if is_long else high[0]
    af = start

    sar[0] = sar_val
    direction[0] = 1.0 if is_long else -1.0

    for i in range(1, n):
        sar[i] = sar_val
        direction[i] = 1.0 if is_long else -1.0

        if is_long:
            if low[i] < sar_val:
                is_long = False
                sar[i] = ep
                direction[i] = -1.0
                sar_val = ep
                ep = low[i]
                af = start
            else:
                if high[i] > ep:
                    ep = high[i]
                    af = min(maximum, af + increment)
                sar_val = sar_val + af * (ep - sar_val)
                sar_val = min(sar_val, low[i], low[i - 1])
        else:
            if high[i] > sar_val:
                is_long = True
                sar[i] = ep
                direction[i] = 1.0
                sar_val = ep
                ep = high[i]
                af = start
            else:
                if low[i] < ep:
                    ep = low[i]
                    af = min(maximum, af + increment)
                sar_val = sar_val + af * (ep - sar_val)
                sar_val = max(sar_val, high[i], high[i - 1])

    return {
        "value": pd.Series(sar, index=df.index, dtype=float),
        "direction": pd.Series(direction, index=df.index, dtype=float),
    }


def compute_ichimoku(
    df: pd.DataFrame,
    tenkan_period: int = 9,
    kijun_period: int = 26,
    senkou_b_period: int = 52,
    displacement: int = 26,
) -> dict[str, pd.Series]:
    def _midpoint(period: int) -> pd.Series:
        hh = df["high"].rolling(window=period, min_periods=period).max()
        ll = df["low"].rolling(window=period, min_periods=period).min()
        return (hh + ll) / 2.0

    tenkan = _midpoint(tenkan_period)
    kijun = _midpoint(kijun_period)
    senkou_a = ((tenkan + kijun) / 2.0).shift(displacement)
    senkou_b = _midpoint(senkou_b_period).shift(displacement)
    return {
        "tenkan": tenkan,
        "kijun": kijun,
        "senkou_a": senkou_a,
        "senkou_b": senkou_b,
    }


def compute_alligator(
    df: pd.DataFrame, jaw: int = 13, teeth: int = 8, lips: int = 5
) -> dict[str, pd.Series]:
    hl2 = (df["high"] + df["low"]) / 2.0
    return {
        "jaw": compute_rma(hl2, jaw).shift(8),
        "teeth": compute_rma(hl2, teeth).shift(5),
        "lips": compute_rma(hl2, lips).shift(3),
    }


def compute_pivot_points(
    df: pd.DataFrame, timeframe: str = "auto"
) -> dict[str, pd.Series]:
    n = len(df)
    if n == 0:
        empty = pd.Series(dtype=float, index=df.index)
        return {k: empty for k in ("pivot", "r1", "s1", "r2", "s2")}

    times = df["time"].astype(str).tolist()
    is_intraday = "T" in times[0]
    mode = timeframe
    if mode == "auto":
        mode = "daily" if is_intraday else "monthly"

    high = df["high"].to_numpy(dtype=float)
    low = df["low"].to_numpy(dtype=float)
    close = df["close"].to_numpy(dtype=float)

    def _bucket_key(t_str: str) -> str:
        date_part = t_str[:10]
        if mode == "monthly":
            return date_part[:7]
        if mode == "weekly":
            year, week, _ = pd.Timestamp(date_part).isocalendar()
            return f"{year}-W{week:02d}"
        return date_part

    pivot_arr = np.full(n, np.nan, dtype=float)
    r1_arr = np.full(n, np.nan, dtype=float)
    s1_arr = np.full(n, np.nan, dtype=float)
    r2_arr = np.full(n, np.nan, dtype=float)
    s2_arr = np.full(n, np.nan, dtype=float)

    cur_bucket = _bucket_key(times[0])
    cur_h, cur_l, cur_c = high[0], low[0], close[0]
    prev_levels: tuple[float, float, float, float, float] | None = None

    for i in range(n):
        bucket = _bucket_key(times[i])
        if bucket != cur_bucket:
            pp = (cur_h + cur_l + cur_c) / 3.0
            r1 = 2.0 * pp - cur_l
            s1 = 2.0 * pp - cur_h
            r2 = pp + (cur_h - cur_l)
            s2 = pp - (cur_h - cur_l)
            prev_levels = (pp, r1, s1, r2, s2)
            cur_bucket = bucket
            cur_h, cur_l, cur_c = high[i], low[i], close[i]
        else:
            cur_h = max(cur_h, high[i])
            cur_l = min(cur_l, low[i])
            cur_c = close[i]

        if prev_levels is not None:
            pivot_arr[i], r1_arr[i], s1_arr[i], r2_arr[i], s2_arr[i] = prev_levels

    return {
        "pivot": pd.Series(pivot_arr, index=df.index, dtype=float),
        "r1": pd.Series(r1_arr, index=df.index, dtype=float),
        "s1": pd.Series(s1_arr, index=df.index, dtype=float),
        "r2": pd.Series(r2_arr, index=df.index, dtype=float),
        "s2": pd.Series(s2_arr, index=df.index, dtype=float),
    }


def compute_donchian(df: pd.DataFrame, period: int) -> dict[str, pd.Series]:
    upper = df["high"].rolling(window=period, min_periods=period).max()
    lower = df["low"].rolling(window=period, min_periods=period).min()
    return {"upper": upper, "middle": (upper + lower) / 2.0, "lower": lower}


def compute_keltner(
    df: pd.DataFrame, ema_period: int, atr_period: int, multiplier: float
) -> dict[str, pd.Series]:
    middle = compute_ema(df["close"], ema_period)
    atr = compute_atr(df, atr_period)
    return {
        "upper": middle + multiplier * atr,
        "middle": middle,
        "lower": middle - multiplier * atr,
    }


def compute_envelopes(
    series: pd.Series, period: int, percent: float
) -> dict[str, pd.Series]:
    middle = compute_sma(series, period)
    ratio = percent / 100.0
    return {
        "upper": middle * (1.0 + ratio),
        "middle": middle,
        "lower": middle * (1.0 - ratio),
    }


def compute_bb_pct_b(df: pd.DataFrame, period: int, std_dev: float) -> pd.Series:
    bb = compute_bollinger(df["close"], period, std_dev)
    span = bb["upper"] - bb["lower"]
    return pd.Series(
        np.where(span > 0, (df["close"] - bb["lower"]) / span, np.nan),
        index=df.index,
        dtype=float,
    )


def compute_bb_width(df: pd.DataFrame, period: int, std_dev: float) -> pd.Series:
    bb = compute_bollinger(df["close"], period, std_dev)
    return pd.Series(
        np.where(bb["middle"] != 0, ((bb["upper"] - bb["lower"]) / bb["middle"]) * 100.0, np.nan),
        index=df.index,
        dtype=float,
    )


def compute_natr(df: pd.DataFrame, period: int) -> pd.Series:
    atr = compute_atr(df, period)
    return pd.Series(
        np.where(df["close"] > 0, (atr / df["close"]) * 100.0, np.nan),
        index=df.index,
        dtype=float,
    )


def compute_hv(df: pd.DataFrame, period: int) -> pd.Series:
    log_ret = np.log(df["close"] / df["close"].shift(1))
    return log_ret.rolling(window=period, min_periods=period).std(ddof=1) * np.sqrt(252.0) * 100.0


def compute_choppiness(df: pd.DataFrame, period: int) -> pd.Series:
    tr_sum = _true_range(df).rolling(window=period, min_periods=period).sum()
    hh = df["high"].rolling(window=period, min_periods=period).max()
    ll = df["low"].rolling(window=period, min_periods=period).min()
    span = hh - ll
    denom = np.log10(period)
    ratio = np.where((span > 0) & (tr_sum > 0) & (denom > 0), tr_sum / span, np.nan)
    return pd.Series(
        np.where(ratio > 0, 100.0 * np.log10(ratio) / denom, np.nan),
        index=df.index,
        dtype=float,
    )


def compute_mass_index(df: pd.DataFrame, ema_period: int, sum_period: int) -> pd.Series:
    hl = df["high"] - df["low"]
    e1 = compute_ema(hl, ema_period)
    e2 = compute_ema(e1, ema_period)
    ratio = pd.Series(np.where(e2 > 0, e1 / e2, np.nan), index=df.index, dtype=float)
    return ratio.rolling(window=sum_period, min_periods=sum_period).sum()


def compute_adx(
    df: pd.DataFrame, di_length: int = 14, adx_smoothing: int = 14
) -> dict[str, pd.Series]:
    up_move = df["high"].diff()
    down_move = -df["low"].diff()
    plus_dm = pd.Series(
        np.where((up_move > down_move) & (up_move > 0), up_move, 0.0),
        index=df.index,
        dtype=float,
    )
    minus_dm = pd.Series(
        np.where((down_move > up_move) & (down_move > 0), down_move, 0.0),
        index=df.index,
        dtype=float,
    )
    tr_smooth = compute_rma(_true_range(df), di_length)
    plus_di = pd.Series(
        np.where(tr_smooth > 0, 100.0 * compute_rma(plus_dm, di_length) / tr_smooth, np.nan),
        index=df.index,
        dtype=float,
    )
    minus_di = pd.Series(
        np.where(tr_smooth > 0, 100.0 * compute_rma(minus_dm, di_length) / tr_smooth, np.nan),
        index=df.index,
        dtype=float,
    )
    di_sum = plus_di + minus_di
    dx = pd.Series(
        np.where(di_sum > 0, 100.0 * (plus_di - minus_di).abs() / di_sum, np.nan),
        index=df.index,
        dtype=float,
    )
    adx = compute_rma(dx, adx_smoothing)
    return {"adx": adx, "plus_di": plus_di, "minus_di": minus_di}


def compute_aroon(df: pd.DataFrame, period: int = 14) -> dict[str, pd.Series]:
    win = period + 1
    up = df["high"].rolling(window=win, min_periods=win).apply(
        lambda vals: float(100.0 * (period - int(np.argmax(vals[::-1]))) / period),
        raw=True,
    )
    down = df["low"].rolling(window=win, min_periods=win).apply(
        lambda vals: float(100.0 * (period - int(np.argmin(vals[::-1]))) / period),
        raw=True,
    )
    return {"up": up, "down": down, "osc": up - down}


def compute_awesome(df: pd.DataFrame, fast: int = 5, slow: int = 34) -> pd.Series:
    hl2 = (df["high"] + df["low"]) / 2.0
    return compute_sma(hl2, fast) - compute_sma(hl2, slow)


def compute_cci(df: pd.DataFrame, period: int = 20) -> pd.Series:
    tp = (df["high"] + df["low"] + df["close"]) / 3.0
    ma = compute_sma(tp, period)
    mad = tp.rolling(window=period, min_periods=period).apply(
        lambda vals: float(np.mean(np.abs(vals - vals.mean()))),
        raw=True,
    )
    return pd.Series(
        np.where(mad > 0, (tp - ma) / (0.015 * mad), np.nan),
        index=df.index,
        dtype=float,
    )


def compute_cmo(series: pd.Series, period: int = 9) -> pd.Series:
    diff = series.diff()
    up = diff.clip(lower=0.0).rolling(window=period, min_periods=period).sum()
    dn = (-diff).clip(lower=0.0).rolling(window=period, min_periods=period).sum()
    tot = up + dn
    return pd.Series(
        np.where(tot > 0, 100.0 * (up - dn) / tot, 0.0),
        index=series.index,
        dtype=float,
    ).where(tot.notna())


def compute_coppock(
    series: pd.Series, wma_period: int = 10, long_roc: int = 14, short_roc: int = 11
) -> pd.Series:
    roc_sum = compute_roc(series, long_roc) + compute_roc(series, short_roc)
    return compute_wma(roc_sum, wma_period)


def compute_dpo(series: pd.Series, period: int = 21) -> pd.Series:
    shift_bars = period // 2 + 1
    return series - compute_sma(series, period).shift(shift_bars)


def compute_fisher(df: pd.DataFrame, period: int = 9) -> dict[str, pd.Series]:
    hl2 = ((df["high"] + df["low"]) / 2.0).to_numpy(dtype=float)
    hh = pd.Series(hl2).rolling(window=period, min_periods=period).max().to_numpy(dtype=float)
    ll = pd.Series(hl2).rolling(window=period, min_periods=period).min().to_numpy(dtype=float)
    n = len(hl2)
    fish = np.full(n, np.nan, dtype=float)
    val = 0.0
    prev_fish = 0.0
    for i in range(n):
        if not (np.isfinite(hh[i]) and np.isfinite(ll[i])):
            continue
        span = hh[i] - ll[i]
        norm = 2.0 * ((hl2[i] - ll[i]) / span - 0.5) if span > 0 else 0.0
        val = 0.66 * norm + 0.34 * val
        val = max(-0.999, min(0.999, val))
        cur_fish = 0.5 * float(np.log((1.0 + val) / (1.0 - val))) + 0.5 * prev_fish
        fish[i] = cur_fish
        prev_fish = cur_fish
    fish_s = pd.Series(fish, index=df.index, dtype=float)
    return {"fisher": fish_s, "signal": fish_s.shift(1)}


def compute_kst(series: pd.Series, signal_period: int = 9) -> dict[str, pd.Series]:
    rcma1 = compute_sma(compute_roc(series, 10), 10)
    rcma2 = compute_sma(compute_roc(series, 15), 10)
    rcma3 = compute_sma(compute_roc(series, 20), 10)
    rcma4 = compute_sma(compute_roc(series, 30), 15)
    kst = rcma1 * 1.0 + rcma2 * 2.0 + rcma3 * 3.0 + rcma4 * 4.0
    return {"kst": kst, "signal": compute_sma(kst, signal_period)}


def compute_ppo(
    series: pd.Series, fast: int = 12, slow: int = 26, signal: int = 9
) -> dict[str, pd.Series]:
    ema_fast = compute_ema(series, fast)
    ema_slow = compute_ema(series, slow)
    ppo = pd.Series(
        np.where(ema_slow != 0, ((ema_fast - ema_slow) / ema_slow) * 100.0, np.nan),
        index=series.index,
        dtype=float,
    )
    sig = ppo.ewm(span=signal, adjust=False, min_periods=signal).mean()
    return {"ppo": ppo, "signal": sig, "histogram": ppo - sig}


def compute_stoch_rsi(
    series: pd.Series,
    rsi_period: int = 14,
    stoch_period: int = 14,
    smooth_k: int = 3,
    smooth_d: int = 3,
) -> dict[str, pd.Series]:
    rsi = compute_rsi(series, rsi_period)
    lo = rsi.rolling(window=stoch_period, min_periods=stoch_period).min()
    hi = rsi.rolling(window=stoch_period, min_periods=stoch_period).max()
    span = hi - lo
    raw_k = pd.Series(
        np.where(lo.notna() & hi.notna(), np.where(span > 0, 100.0 * (rsi - lo) / span, 50.0), np.nan),
        index=series.index,
        dtype=float,
    )
    k = compute_sma(raw_k, smooth_k)
    d = compute_sma(k, smooth_d)
    return {"k": k, "d": d}


def compute_trix(
    series: pd.Series, period: int = 18, signal_period: int = 9
) -> dict[str, pd.Series]:
    e1 = compute_ema(series, period)
    e2 = compute_ema(e1, period)
    e3 = compute_ema(e2, period)
    prev = e3.shift(1)
    trix = pd.Series(
        np.where(prev > 0, ((e3 / prev) - 1.0) * 100.0, np.nan),
        index=series.index,
        dtype=float,
    )
    sig = compute_ema(trix, signal_period)
    return {"trix": trix, "signal": sig}


def compute_tsi(
    series: pd.Series,
    long_period: int = 25,
    short_period: int = 13,
    signal_period: int = 13,
) -> dict[str, pd.Series]:
    diff = series.diff()
    double_smooth = compute_ema(compute_ema(diff, long_period), short_period)
    double_abs = compute_ema(compute_ema(diff.abs(), long_period), short_period)
    tsi = pd.Series(
        np.where(double_abs > 0, 100.0 * double_smooth / double_abs, np.nan),
        index=series.index,
        dtype=float,
    )
    return {"tsi": tsi, "signal": compute_ema(tsi, signal_period)}


def compute_ultimate(
    df: pd.DataFrame, fast: int = 7, mid: int = 14, slow: int = 28
) -> pd.Series:
    prev_close = df["close"].shift(1)
    true_low = pd.concat([df["low"], prev_close], axis=1).min(axis=1)
    bp = df["close"] - true_low
    tr = _true_range(df)
    avg1 = bp.rolling(fast, min_periods=fast).sum() / tr.rolling(fast, min_periods=fast).sum()
    avg2 = bp.rolling(mid, min_periods=mid).sum() / tr.rolling(mid, min_periods=mid).sum()
    avg3 = bp.rolling(slow, min_periods=slow).sum() / tr.rolling(slow, min_periods=slow).sum()
    return 100.0 * (4.0 * avg1 + 2.0 * avg2 + avg3) / 7.0


def compute_vortex(df: pd.DataFrame, period: int = 14) -> dict[str, pd.Series]:
    vm_plus = (df["high"] - df["low"].shift(1)).abs()
    vm_minus = (df["low"] - df["high"].shift(1)).abs()
    tr_sum = _true_range(df).rolling(window=period, min_periods=period).sum()
    return {
        "vi_plus": pd.Series(
            np.where(tr_sum > 0, vm_plus.rolling(period, min_periods=period).sum() / tr_sum, np.nan),
            index=df.index,
            dtype=float,
        ),
        "vi_minus": pd.Series(
            np.where(tr_sum > 0, vm_minus.rolling(period, min_periods=period).sum() / tr_sum, np.nan),
            index=df.index,
            dtype=float,
        ),
    }


def compute_williams_r(df: pd.DataFrame, period: int = 14) -> pd.Series:
    hh = df["high"].rolling(window=period, min_periods=period).max()
    ll = df["low"].rolling(window=period, min_periods=period).min()
    span = hh - ll
    return pd.Series(
        np.where(hh.notna() & ll.notna(), np.where(span > 0, -100.0 * (hh - df["close"]) / span, -50.0), np.nan),
        index=df.index,
        dtype=float,
    )


def compute_rvi(df: pd.DataFrame, period: int = 10) -> dict[str, pd.Series]:
    co = df["close"] - df["open"]
    hl = df["high"] - df["low"]
    num = (co + 2.0 * co.shift(1) + 2.0 * co.shift(2) + co.shift(3)) / 6.0
    den = (hl + 2.0 * hl.shift(1) + 2.0 * hl.shift(2) + hl.shift(3)) / 6.0
    num_sum = num.rolling(window=period, min_periods=period).sum()
    den_sum = den.rolling(window=period, min_periods=period).sum()
    rvi = pd.Series(
        np.where(den_sum != 0, num_sum / den_sum, np.nan),
        index=df.index,
        dtype=float,
    )
    sig = (rvi + 2.0 * rvi.shift(1) + 2.0 * rvi.shift(2) + rvi.shift(3)) / 6.0
    return {"rvi": rvi, "signal": sig}


def compute_bop(df: pd.DataFrame, smooth: int = 14) -> pd.Series:
    hl = df["high"] - df["low"]
    raw = pd.Series(
        np.where(hl > 0, (df["close"] - df["open"]) / hl, 0.0),
        index=df.index,
        dtype=float,
    )
    return compute_sma(raw, smooth)


def compute_obv(df: pd.DataFrame) -> pd.Series:
    if df.empty:
        return pd.Series(dtype=float, index=df.index)
    delta = df["close"].diff().fillna(0.0)
    signed_vol = np.where(delta > 0, df["volume"], np.where(delta < 0, -df["volume"], 0.0))
    return pd.Series(signed_vol, index=df.index, dtype=float).cumsum()


def compute_adl(df: pd.DataFrame) -> pd.Series:
    if df.empty:
        return pd.Series(dtype=float, index=df.index)
    hl = df["high"] - df["low"]
    mfm = np.where(hl > 0, ((df["close"] - df["low"]) - (df["high"] - df["close"])) / hl, 0.0)
    mfv = mfm * df["volume"].clip(lower=0.0)
    return pd.Series(mfv, index=df.index, dtype=float).cumsum()


def compute_cmf(df: pd.DataFrame, period: int = 20) -> pd.Series:
    hl = df["high"] - df["low"]
    vol = df["volume"].clip(lower=0.0)
    mfm = np.where(hl > 0, ((df["close"] - df["low"]) - (df["high"] - df["close"])) / hl, 0.0)
    mfv = pd.Series(mfm * vol, index=df.index, dtype=float)
    v_sum = vol.rolling(window=period, min_periods=period).sum()
    return pd.Series(
        np.where(v_sum > 0, mfv.rolling(window=period, min_periods=period).sum() / v_sum, np.nan),
        index=df.index,
        dtype=float,
    )


def compute_mfi(df: pd.DataFrame, period: int = 14) -> pd.Series:
    tp = (df["high"] + df["low"] + df["close"]) / 3.0
    rmf = tp * df["volume"].clip(lower=0.0)
    tp_diff = tp.diff()
    pos = pd.Series(np.where(tp_diff > 0, rmf, 0.0), index=df.index, dtype=float)
    neg = pd.Series(np.where(tp_diff < 0, rmf, 0.0), index=df.index, dtype=float)
    pos_sum = pos.rolling(window=period, min_periods=period).sum()
    neg_sum = neg.rolling(window=period, min_periods=period).sum()
    tot = pos_sum + neg_sum
    return pd.Series(
        np.where(
            pos_sum.notna() & neg_sum.notna(),
            np.where(neg_sum == 0, np.where(tot == 0, 50.0, 100.0), 100.0 - (100.0 / (1.0 + pos_sum / neg_sum))),
            np.nan,
        ),
        index=df.index,
        dtype=float,
    )


def compute_chaikin_osc(df: pd.DataFrame, fast: int = 3, slow: int = 10) -> pd.Series:
    adl = compute_adl(df)
    return compute_ema(adl, fast) - compute_ema(adl, slow)


def compute_elder_force(df: pd.DataFrame, period: int = 13) -> pd.Series:
    raw = df["close"].diff() * df["volume"].clip(lower=0.0)
    return compute_ema(raw, period)


def compute_eom(df: pd.DataFrame, period: int = 14, divisor: int = 10000) -> pd.Series:
    mid = (df["high"] + df["low"]) / 2.0
    dm = mid.diff()
    hl = df["high"] - df["low"]
    vol = df["volume"].clip(lower=0.0)
    box_ratio = np.where(hl > 0, (vol / float(divisor)) / hl, np.nan)
    raw = pd.Series(
        np.where(box_ratio > 0, dm / box_ratio, np.nan),
        index=df.index,
        dtype=float,
    )
    return compute_sma(raw, period)


def compute_klinger(
    df: pd.DataFrame, fast: int = 34, slow: int = 55, signal: int = 13
) -> dict[str, pd.Series]:
    hlc = df["high"] + df["low"] + df["close"]
    trend = np.where(hlc > hlc.shift(1), 1.0, -1.0)
    vf = pd.Series(trend * df["volume"].clip(lower=0.0) * 100.0, index=df.index, dtype=float)
    kvo = compute_ema(vf, fast) - compute_ema(vf, slow)
    return {"kvo": kvo, "signal": compute_ema(kvo, signal)}


def compute_pvt(df: pd.DataFrame) -> pd.Series:
    if df.empty:
        return pd.Series(dtype=float, index=df.index)
    pct = df["close"].pct_change().fillna(0.0)
    return (pct * df["volume"].clip(lower=0.0)).cumsum()


def compute_vwmacd(
    df: pd.DataFrame, fast: int = 12, slow: int = 26, signal: int = 9
) -> dict[str, pd.Series]:
    macd_line = compute_vwma(df, fast) - compute_vwma(df, slow)
    sig = compute_ema(macd_line, signal)
    return {"macd": macd_line, "signal": sig, "histogram": macd_line - sig}


def compute_nvi_pvi(df: pd.DataFrame) -> dict[str, pd.Series]:
    n = len(df)
    if n == 0:
        empty = pd.Series(dtype=float, index=df.index)
        return {"nvi": empty, "pvi": empty}
    close = df["close"].to_numpy(dtype=float)
    vol = df["volume"].to_numpy(dtype=float)
    nvi = np.full(n, 1000.0, dtype=float)
    pvi = np.full(n, 1000.0, dtype=float)
    for i in range(1, n):
        ret = ((close[i] - close[i - 1]) / close[i - 1]) if close[i - 1] > 0 else 0.0
        nvi[i] = nvi[i - 1] * (1.0 + ret) if vol[i] < vol[i - 1] else nvi[i - 1]
        pvi[i] = pvi[i - 1] * (1.0 + ret) if vol[i] > vol[i - 1] else pvi[i - 1]
    return {
        "nvi": pd.Series(nvi, index=df.index, dtype=float),
        "pvi": pd.Series(pvi, index=df.index, dtype=float),
    }


_INDICATOR_COMPUTERS: dict[str, Callable[[pd.DataFrame, dict[str, Any]], dict[str, pd.Series]]] = {
    "sma": lambda df, p: {"value": compute_sma(df[p["source"]], p["period"])},
    "ema": lambda df, p: {"value": compute_ema(df[p["source"]], p["period"])},
    "wma": lambda df, p: {"value": compute_wma(df[p["source"]], p["period"])},
    "dema": lambda df, p: {"value": compute_dema(df[p["source"]], p["period"])},
    "tema": lambda df, p: {"value": compute_tema(df[p["source"]], p["period"])},
    "hma": lambda df, p: {"value": compute_hma(df[p["source"]], p["period"])},
    "rma": lambda df, p: {"value": compute_rma(df[p["source"]], p["period"])},
    "vwma": lambda df, p: {"value": compute_vwma(df, p["period"])},
    "alma": lambda df, p: {"value": compute_alma(df[p["source"]], p["period"], p["offset"], p["sigma"])},
    "kama": lambda df, p: {"value": compute_kama(df[p["source"]], p["period"], p["fast"], p["slow"])},
    "mcginley": lambda df, p: {"value": compute_mcginley(df[p["source"]], p["period"], p["k"])},
    "linreg": lambda df, p: {"value": compute_linreg(df[p["source"]], p["period"])},
    "ma_ribbon": lambda df, p: compute_ma_ribbon(df["close"], p["ma_type"], p["p1"], p["p2"], p["p3"], p["p4"]),
    "bollinger": lambda df, p: compute_bollinger(df[p["source"]], p["period"], p["std_dev"]),
    "donchian": lambda df, p: compute_donchian(df, p["period"]),
    "keltner": lambda df, p: compute_keltner(df, p["ema_period"], p["atr_period"], p["multiplier"]),
    "envelopes": lambda df, p: compute_envelopes(df[p["source"]], p["period"], p["percent"]),
    "vwap": lambda df, p: {"value": compute_vwap(df, p["anchor"])},
    "supertrend": lambda df, p: compute_supertrend(df, p["period"], p["multiplier"]),
    "sar": lambda df, p: compute_sar(df, p["start"], p["increment"], p["maximum"]),
    "ichimoku": lambda df, p: compute_ichimoku(df, p["tenkan_period"], p["kijun_period"], p["senkou_b_period"], p["displacement"]),
    "alligator": lambda df, p: compute_alligator(df, p["jaw"], p["teeth"], p["lips"]),
    "pivot_points": lambda df, p: compute_pivot_points(df, p["timeframe"]),
    "rsi": lambda df, p: {"value": compute_rsi(df[p["source"]], p["period"])},
    "macd": lambda df, p: compute_macd(df[p["source"]], p["fast"], p["slow"], p["signal"]),
    "atr": lambda df, p: {"value": compute_atr(df, p["period"])},
    "natr": lambda df, p: {"value": compute_natr(df, p["period"])},
    "bb_pct_b": lambda df, p: {"value": compute_bb_pct_b(df, p["period"], p["std_dev"])},
    "bb_width": lambda df, p: {"value": compute_bb_width(df, p["period"], p["std_dev"])},
    "hv": lambda df, p: {"value": compute_hv(df, p["period"])},
    "choppiness": lambda df, p: {"value": compute_choppiness(df, p["period"])},
    "mass_index": lambda df, p: {"value": compute_mass_index(df, p["ema_period"], p["sum_period"])},
    "stochastic": lambda df, p: compute_stochastic(df, p["k_period"], p["smooth_k"], p["d_period"]),
    "roc": lambda df, p: {"value": compute_roc(df[p["source"]], p["period"])},
    "adx": lambda df, p: compute_adx(df, p["di_length"], p["adx_smoothing"]),
    "aroon": lambda df, p: compute_aroon(df, p["period"]),
    "awesome": lambda df, p: {"value": compute_awesome(df, p["fast"], p["slow"])},
    "cci": lambda df, p: {"value": compute_cci(df, p["period"])},
    "cmo": lambda df, p: {"value": compute_cmo(df[p["source"]], p["period"])},
    "coppock": lambda df, p: {"value": compute_coppock(df["close"], p["wma_period"], p["long_roc"], p["short_roc"])},
    "dpo": lambda df, p: {"value": compute_dpo(df["close"], p["period"])},
    "fisher": lambda df, p: compute_fisher(df, p["period"]),
    "kst": lambda df, p: compute_kst(df["close"], p["signal_period"]),
    "momentum": lambda df, p: {"value": df[p["source"]] - df[p["source"]].shift(p["period"])},
    "ppo": lambda df, p: compute_ppo(df[p["source"]], p["fast"], p["slow"], p["signal"]),
    "stoch_rsi": lambda df, p: compute_stoch_rsi(df["close"], p["rsi_period"], p["stoch_period"], p["smooth_k"], p["smooth_d"]),
    "trix": lambda df, p: compute_trix(df["close"], p["period"], p["signal_period"]),
    "tsi": lambda df, p: compute_tsi(df["close"], p["long_period"], p["short_period"], p["signal_period"]),
    "ultimate": lambda df, p: {"value": compute_ultimate(df, p["fast"], p["mid"], p["slow"])},
    "vortex": lambda df, p: compute_vortex(df, p["period"]),
    "williams_r": lambda df, p: {"value": compute_williams_r(df, p["period"])},
    "rvi": lambda df, p: compute_rvi(df, p["period"]),
    "bop": lambda df, p: {"value": compute_bop(df, p["smooth"])},
    "volume_sma": lambda df, p: {"value": compute_sma(df["volume"], p["period"])},
    "obv": lambda df, p: {"value": compute_obv(df)},
    "adl": lambda df, p: {"value": compute_adl(df)},
    "cmf": lambda df, p: {"value": compute_cmf(df, p["period"])},
    "mfi": lambda df, p: {"value": compute_mfi(df, p["period"])},
    "chaikin_osc": lambda df, p: {"value": compute_chaikin_osc(df, p["fast"], p["slow"])},
    "elder_force": lambda df, p: {"value": compute_elder_force(df, p["period"])},
    "eom": lambda df, p: {"value": compute_eom(df, p["period"], p["divisor"])},
    "klinger": lambda df, p: compute_klinger(df, p["fast"], p["slow"], p["signal"]),
    "pvt": lambda df, p: {"value": compute_pvt(df)},
    "vwmacd": lambda df, p: compute_vwmacd(df, p["fast"], p["slow"], p["signal"]),
    "nvi_pvi": lambda df, p: compute_nvi_pvi(df),
}


def compute_indicator_series(
    df: pd.DataFrame, config: IndicatorConfig
) -> tuple[str, IndicatorSpec, dict[str, Any], dict[str, pd.Series]]:
    """Validate config and compute causal Series outputs for a single indicator."""
    ind_id = config.id.strip().lower()
    spec = INDICATOR_CATALOG.get(ind_id)
    if spec is None:
        raise IndicatorValidationError(
            f"Unsupported indicator '{config.id}'. Available: {sorted(INDICATOR_CATALOG.keys())}"
        )

    params = _resolve_params(spec, config.params)
    key = config.alias.strip() if config.alias and config.alias.strip() else default_indicator_key(ind_id, params)
    raw_series = _INDICATOR_COMPUTERS[ind_id](df, params)
    return key, spec, params, raw_series


def compute_indicators(
    bars: Sequence[OHLCVBar], configs: Sequence[IndicatorConfig]
) -> list[IndicatorSeriesOutput]:
    """Compute JSON-safe indicator outputs for a list of OHLCV bars."""
    df = bars_to_dataframe(bars)
    outputs: list[IndicatorSeriesOutput] = []
    seen_keys: set[str] = set()

    for cfg in configs:
        key, spec, params, raw_series = compute_indicator_series(df, cfg)
        if key in seen_keys:
            raise IndicatorValidationError(
                f"Duplicate indicator key '{key}'. Provide distinct aliases."
            )
        seen_keys.add(key)
        outputs.append(
            IndicatorSeriesOutput(
                key=key,
                id=spec.id,
                pane=spec.pane,
                params=params,
                series={name: _to_json_list(ser) for name, ser in raw_series.items()},
            )
        )

    return outputs


def compute_indicators_map(
    df: pd.DataFrame, configs: Sequence[IndicatorConfig]
) -> dict[str, dict[str, pd.Series]]:
    """Compute raw pandas Series outputs keyed by indicator key."""
    results: dict[str, dict[str, pd.Series]] = {}
    for cfg in configs:
        key, _, _, raw_series = compute_indicator_series(df, cfg)
        if key in results:
            raise IndicatorValidationError(
                f"Duplicate indicator key '{key}'. Provide distinct aliases."
            )
        results[key] = raw_series
    return results


class IncrementalIndicatorTracker:
    """Bar-by-bar causal indicator tracker for live simulation replay."""

    def __init__(self, configs: Sequence[IndicatorConfig]) -> None:
        self.configs = list(configs)
        self._bars: list[OHLCVBar] = []

    def step(self, bar: OHLCVBar) -> dict[str, dict[str, float | None]]:
        """Append one bar and return the latest causal indicator values."""
        self._bars.append(bar)
        computed = compute_indicators(self._bars, self.configs)
        return {
            item.key: {
                out_name: values[-1] for out_name, values in item.series.items()
            }
            for item in computed
        }

    def reset(self) -> None:
        """Clear accumulated bar history."""
        self._bars.clear()
