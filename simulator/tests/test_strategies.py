"""Unit tests for preset strategies, custom rule DSL, and plugin discovery."""

import math
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from backend.models.backtest import IndicatorConfig
from backend.models.market_data import OHLCVBar
from backend.models.strategy import (
    CustomRuleDefinition,
    RuleCondition,
    RuleGroup,
    RuleOperand,
)
from backend.services.indicators import bars_to_dataframe, compute_indicators_map
from backend.services.strategy_runner import StrategyRegistry
from strategies.base import StrategyValidationError
from strategies.presets import BUILTIN_STRATEGIES
from strategies.rule_engine import CustomRuleStrategy


def _make_bars(closes: list[float]) -> list[OHLCVBar]:
    base = datetime(2024, 1, 1, tzinfo=timezone.utc)
    bars: list[OHLCVBar] = []
    for i, c in enumerate(closes):
        dt = base + timedelta(days=i)
        prev_c = closes[i - 1] if i > 0 else c
        # Mix gaps, bullish/bearish closes, inside bars (mod 11 == 3), and outside bars (mod 11 == 7).
        if i > 0 and i % 11 == 3:
            o = c - 0.1
            hi = prev_c + 0.4
            lo = prev_c - 0.4
        elif i > 0 and i % 11 == 7:
            o = c - 0.8 if i % 2 == 0 else c + 0.8
            hi = max(o, c) + 3.0
            lo = min(o, c) - 3.0
        else:
            o = prev_c + (0.6 if c > prev_c else -0.6)
            hi = max(o, c) + 1.4
            lo = min(o, c) - 0.8 if c > prev_c else min(o, c) - 1.4
        bars.append(
            OHLCVBar(
                timestamp=int(dt.timestamp()),
                time=dt.strftime("%Y-%m-%d"),
                open=o,
                high=max(hi, o, c),
                low=min(lo, o, c),
                close=c,
                volume=50_000 + (i % 7) * 8_000 + (80_000 if 95 <= i <= 115 else 0),
            )
        )
    return bars


def test_all_builtin_presets_generate_aligned_signals() -> None:
    # Multi-regime series with rallies & selloffs so all 28 TradingView strategies trigger.
    closes = [
        100.0
        + math.sin(i * 0.28) * 18.0
        + (i - 95) * 2.5 if 95 <= i <= 115 else (100.0 + math.sin(i * 0.28) * 18.0)
        for i in range(150)
    ]
    bars = _make_bars(closes)
    df = bars_to_dataframe(bars)

    for strategy in BUILTIN_STRATEGIES.values():
        params = strategy.validate_params({})
        ind_configs = strategy.indicator_configs(params)
        ind_map = compute_indicators_map(df, ind_configs)
        signals = strategy.generate_signals(df, ind_map, params, allow_short=True)
        assert len(signals) == len(bars)
        assert any(s in (-1, 0, 1) for s in signals), f"{strategy.spec.id} produced no signals"


def test_preset_validation_rejects_invalid_cross_params() -> None:
    with pytest.raises(StrategyValidationError, match="fast_period"):
        BUILTIN_STRATEGIES["ma_crossover"].validate_params({"fast_period": 30, "slow_period": 10})
    with pytest.raises(StrategyValidationError, match="oversold"):
        BUILTIN_STRATEGIES["rsi_mean_reversion"].validate_params({"oversold": 80, "overbought": 30})
    with pytest.raises(StrategyValidationError, match="fast period"):
        BUILTIN_STRATEGIES["macd_momentum"].validate_params({"fast": 20, "slow": 10})


def test_custom_rule_strategy_crossover_and_short_toggle() -> None:
    # Downtrend then sharp uptrend so SMA(3) crosses above SMA(6), then drops back.
    closes = [110, 108, 106, 104, 102, 100, 103, 109, 116, 122, 118, 112, 105, 98]
    bars = _make_bars([float(c) for c in closes])
    df = bars_to_dataframe(bars)

    definition = CustomRuleDefinition(
        indicators=[
            IndicatorConfig(id="sma", params={"period": 3}, alias="fast"),
            IndicatorConfig(id="sma", params={"period": 6}, alias="slow"),
        ],
        entry_long=RuleGroup(
            logic="all",
            conditions=[
                RuleCondition(
                    left=RuleOperand(kind="indicator", indicator_key="fast", output="value"),
                    operator="cross_above",
                    right=RuleOperand(kind="indicator", indicator_key="slow", output="value"),
                )
            ],
        ),
        entry_short=RuleGroup(
            logic="all",
            conditions=[
                RuleCondition(
                    left=RuleOperand(kind="indicator", indicator_key="fast", output="value"),
                    operator="cross_below",
                    right=RuleOperand(kind="indicator", indicator_key="slow", output="value"),
                )
            ],
        ),
    )

    strat = CustomRuleStrategy(definition)
    assert strat.required_warmup_bars({}) >= 6
    ind_map = compute_indicators_map(df, strat.indicator_configs({}))

    sig_long_only = strat.generate_signals(df, ind_map, {}, allow_short=False)
    assert 1 in sig_long_only
    assert 0 in sig_long_only
    assert -1 not in sig_long_only

    sig_short = strat.generate_signals(df, ind_map, {}, allow_short=True)
    assert 1 in sig_short
    assert -1 in sig_short


def test_custom_rule_validation_errors() -> None:
    with pytest.raises(StrategyValidationError, match="unknown key"):
        CustomRuleStrategy(
            CustomRuleDefinition(
                indicators=[IndicatorConfig(id="sma", params={"period": 5}, alias="s5")],
                entry_long=RuleGroup(
                    conditions=[
                        RuleCondition(
                            left=RuleOperand(kind="indicator", indicator_key="missing", output="value"),
                            operator="gt",
                            right=RuleOperand(kind="constant", value=10.0),
                        )
                    ]
                ),
            )
        )

    with pytest.raises(StrategyValidationError, match="outputs"):
        CustomRuleStrategy(
            CustomRuleDefinition(
                indicators=[IndicatorConfig(id="macd", alias="m")],
                entry_long=RuleGroup(
                    conditions=[
                        RuleCondition(
                            left=RuleOperand(kind="indicator", indicator_key="m", output="bad_output"),
                            operator="gt",
                            right=RuleOperand(kind="constant", value=0.0),
                        )
                    ]
                ),
            )
        )


def test_strategy_registry_discovers_custom_python_plugin(tmp_path: Path) -> None:
    plugin_file = tmp_path / "always_long_plugin.py"
    plugin_file.write_text(
        """
from strategies.base import BaseStrategy
from backend.models.strategy import StrategySpec

class AlwaysLongPlugin(BaseStrategy):
    spec = StrategySpec(
        id="always_long_plugin",
        name="Always Long Plugin",
        category="custom",
        description="Test plugin",
        params=[],
    )
    def required_warmup_bars(self, params):
        return 0
    def indicator_configs(self, params):
        return []
    def generate_signals(self, df, indicators, params, allow_short):
        return [1] * len(df)
""",
        encoding="utf-8",
    )

    registry = StrategyRegistry(strategies_dir=tmp_path)
    ids = {s.id for s in registry.list_specs()}
    assert "always_long_plugin" in ids
    strat, _ = registry.resolve("always_long_plugin")
    assert strat.spec.name == "Always Long Plugin"
