"""Unit tests for the causal indicator library and incremental tracker."""

import math
from datetime import datetime, timedelta, timezone

import pytest

from backend.models.backtest import IndicatorConfig
from backend.models.market_data import OHLCVBar
from backend.services.indicators import (
    INDICATOR_CATALOG,
    IncrementalIndicatorTracker,
    IndicatorValidationError,
    compute_indicators,
)


def _make_daily_bars(closes: list[float], *, start_day: int = 1) -> list[OHLCVBar]:
    base = datetime(2024, 1, start_day, tzinfo=timezone.utc)
    bars: list[OHLCVBar] = []
    for i, c in enumerate(closes):
        dt = base + timedelta(days=i)
        bars.append(
            OHLCVBar(
                timestamp=int(dt.timestamp()),
                time=dt.strftime("%Y-%m-%d"),
                open=c - 0.5,
                high=c + 1.5,
                low=c - 1.5,
                close=c,
                volume=10_000 + i * 500,
            )
        )
    return bars


def test_all_catalog_indicators_compute_and_are_json_safe() -> None:
    closes = [100.0 + (i % 7) - 3 + i * 0.4 for i in range(60)]
    bars = _make_daily_bars(closes)
    configs = [IndicatorConfig(id=ind_id) for ind_id in INDICATOR_CATALOG]

    outputs = compute_indicators(bars, configs)
    assert len(outputs) == len(INDICATOR_CATALOG)
    for out in outputs:
        for series_vals in out.series.values():
            assert len(series_vals) == len(bars)
            for v in series_vals:
                assert v is None or (isinstance(v, float) and math.isfinite(v))


def test_sma_bollinger_rsi_and_vwap_math() -> None:
    bars = _make_daily_bars([10.0, 20.0, 30.0, 40.0, 50.0])
    outputs = compute_indicators(
        bars,
        [
            IndicatorConfig(id="sma", params={"period": 3}),
            IndicatorConfig(id="bollinger", params={"period": 3, "std_dev": 2.0}),
            IndicatorConfig(id="rsi", params={"period": 3}),
        ],
    )
    sma_vals = outputs[0].series["value"]
    assert sma_vals[:2] == [None, None]
    assert sma_vals[2:] == [pytest.approx(20.0), pytest.approx(30.0), pytest.approx(40.0)]

    bb = outputs[1].series
    # For [10, 20, 30]: mean=20, population std = sqrt((100+0+100)/3) = sqrt(200/3)
    expected_std = math.sqrt(200.0 / 3.0)
    assert bb["middle"][2] == pytest.approx(20.0)
    assert bb["upper"][2] == pytest.approx(20.0 + 2.0 * expected_std)
    assert bb["lower"][2] == pytest.approx(20.0 - 2.0 * expected_std)

    # Strictly rising closes -> RSI approaches / equals 100.0 once active.
    rsi_vals = outputs[2].series["value"]
    assert rsi_vals[-1] == pytest.approx(100.0)


def test_intraday_vwap_resets_per_session() -> None:
    bars = [
        OHLCVBar(timestamp=1_704_119_400, time="2024-01-02T14:30:00Z", open=10, high=10, low=10, close=10, volume=100),
        OHLCVBar(timestamp=1_704_123_000, time="2024-01-02T15:30:00Z", open=20, high=20, low=20, close=20, volume=100),
        OHLCVBar(timestamp=1_704_205_800, time="2024-01-03T14:30:00Z", open=30, high=30, low=30, close=30, volume=100),
    ]
    out = compute_indicators(bars, [IndicatorConfig(id="vwap", params={"anchor": "auto"})])[0]
    assert out.series["value"][0] == pytest.approx(10.0)
    assert out.series["value"][1] == pytest.approx(15.0)
    assert out.series["value"][2] == pytest.approx(30.0)


def test_indicators_are_strictly_causal_and_match_incremental_tracker() -> None:
    closes = [50.0 + math.sin(i * 0.4) * 5.0 + i * 0.25 for i in range(45)]
    bars = _make_daily_bars(closes)
    configs = [
        IndicatorConfig(id="sma", params={"period": 5}),
        IndicatorConfig(id="ema", params={"period": 8}),
        IndicatorConfig(id="rsi", params={"period": 7}),
        IndicatorConfig(id="macd", params={"fast": 5, "slow": 12, "signal": 4}),
        IndicatorConfig(id="bollinger", params={"period": 10, "std_dev": 2.0}),
        IndicatorConfig(id="atr", params={"period": 6}),
        IndicatorConfig(id="supertrend", params={"period": 6, "multiplier": 2.0}),
        IndicatorConfig(id="stochastic", params={"k_period": 7, "smooth_k": 3, "d_period": 3}),
    ]

    full_outputs = compute_indicators(bars, configs)

    # Prefix invariance: truncating future bars never changes historical indicator values.
    prefix_len = 25
    prefix_outputs = compute_indicators(bars[:prefix_len], configs)
    for full_ind, pref_ind in zip(full_outputs, prefix_outputs):
        for name, full_vals in full_ind.series.items():
            pref_vals = pref_ind.series[name]
            for i in range(prefix_len):
                if full_vals[i] is None:
                    assert pref_vals[i] is None
                else:
                    assert pref_vals[i] == pytest.approx(full_vals[i], rel=1e-12, abs=1e-12)

    # Incremental bar-by-bar tracker matches batch computation at every bar.
    tracker = IncrementalIndicatorTracker(configs)
    for idx, bar in enumerate(bars):
        snap = tracker.step(bar)
        for ind in full_outputs:
            for name, series_vals in ind.series.items():
                expected = series_vals[idx]
                actual = snap[ind.key][name]
                if expected is None:
                    assert actual is None
                else:
                    assert actual == pytest.approx(expected, rel=1e-12, abs=1e-12)


def test_indicator_validation_errors() -> None:
    bars = _make_daily_bars([10.0, 11.0, 12.0])
    with pytest.raises(IndicatorValidationError, match="Unsupported indicator"):
        compute_indicators(bars, [IndicatorConfig(id="unknown_ind")])
    with pytest.raises(IndicatorValidationError, match="strictly smaller"):
        compute_indicators(bars, [IndicatorConfig(id="macd", params={"fast": 26, "slow": 12})])
    with pytest.raises(IndicatorValidationError, match="Duplicate indicator key"):
        compute_indicators(
            bars,
            [IndicatorConfig(id="sma", params={"period": 5}), IndicatorConfig(id="sma", params={"period": 5})],
        )


def test_all_tradingview_indicators_are_strictly_causal() -> None:
    closes = [100.0 + math.sin(i * 0.25) * 12.0 + i * 0.2 for i in range(120)]
    bars = _make_daily_bars(closes)
    configs = [IndicatorConfig(id=ind_id) for ind_id in INDICATOR_CATALOG]

    full_outputs = compute_indicators(bars, configs)
    prefix_len = 80
    prefix_outputs = compute_indicators(bars[:prefix_len], configs)

    for full_ind, pref_ind in zip(full_outputs, prefix_outputs):
        for name, full_vals in full_ind.series.items():
            pref_vals = pref_ind.series[name]
            for i in range(prefix_len):
                if full_vals[i] is None:
                    assert pref_vals[i] is None, f"{full_ind.id}.{name}[{i}] leaked future"
                else:
                    assert pref_vals[i] == pytest.approx(
                        full_vals[i], rel=1e-10, abs=1e-10
                    ), f"{full_ind.id}.{name}[{i}] failed strict causality"
