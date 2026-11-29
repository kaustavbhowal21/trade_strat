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

    if spec.id == "macd" and resolved["fast"] >= resolved["slow"]:
        raise IndicatorValidationError(
            "MACD 'fast' period must be strictly smaller than 'slow' period."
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
    high = df["high"]
    low = df["low"]
    prev_close = df["close"].shift(1)
    tr = pd.concat(
        [
            high - low,
            (high - prev_close).abs(),
            (low - prev_close).abs(),
        ],
        axis=1,
    ).max(axis=1)
    return tr.ewm(alpha=1.0 / period, adjust=False, min_periods=period).mean()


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


_INDICATOR_COMPUTERS: dict[str, Callable[[pd.DataFrame, dict[str, Any]], dict[str, pd.Series]]] = {
    "sma": lambda df, p: {"value": compute_sma(df[p["source"]], p["period"])},
    "ema": lambda df, p: {"value": compute_ema(df[p["source"]], p["period"])},
    "wma": lambda df, p: {"value": compute_wma(df[p["source"]], p["period"])},
    "bollinger": lambda df, p: compute_bollinger(df[p["source"]], p["period"], p["std_dev"]),
    "vwap": lambda df, p: {"value": compute_vwap(df, p["anchor"])},
    "supertrend": lambda df, p: compute_supertrend(df, p["period"], p["multiplier"]),
    "rsi": lambda df, p: {"value": compute_rsi(df[p["source"]], p["period"])},
    "macd": lambda df, p: compute_macd(df[p["source"]], p["fast"], p["slow"], p["signal"]),
    "atr": lambda df, p: {"value": compute_atr(df, p["period"])},
    "stochastic": lambda df, p: compute_stochastic(df, p["k_period"], p["smooth_k"], p["d_period"]),
    "roc": lambda df, p: {"value": compute_roc(df[p["source"]], p["period"])},
    "volume_sma": lambda df, p: {"value": compute_sma(df["volume"], p["period"])},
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
