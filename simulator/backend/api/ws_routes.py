"""WebSocket endpoint for real-time bar-by-bar trading simulation replay."""

from __future__ import annotations

import asyncio
import math
from dataclasses import dataclass
from typing import Any

import numpy as np
from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from pydantic import ValidationError

from backend.models.backtest import (
    BacktestConfig,
    EquityPoint,
    IndicatorConfig,
    TradeRecord,
)
from backend.models.market_data import OHLCVBar
from backend.models.replay import (
    ReplayIndicatorMeta,
    ReplayInitMessage,
    ReplayStartPayload,
    ReplayTickMessage,
    ReplayWarmupSnapshot,
)
from backend.services.backtester import (
    BacktestValidationError,
    EventDrivenSimulationSession,
    StepEvent,
)
from backend.services.indicators import (
    IndicatorValidationError,
    bars_to_dataframe,
    compute_atr,
    compute_indicators,
)
from backend.services.market_data import (
    MarketDataUpstreamError,
    MarketDataValidationError,
)
from backend.services.metrics import compute_performance_metrics
from backend.services.strategy_runner import StrategyRunnerService
from strategies.base import StrategyNotFoundError, StrategyValidationError

router = APIRouter(tags=["replay-ws"])


@dataclass
class _PreparedReplay:
    symbol: str
    interval: str
    start: str
    end: str
    strategy_id: str
    strategy_name: str
    params: dict[str, Any]
    bars: list[OHLCVBar]
    warmup_bars: int
    signals: list[int | None]
    indicator_meta: list[ReplayIndicatorMeta]
    indicator_series: dict[str, dict[str, list[float | None]]]
    config: BacktestConfig
    anchor_price: float
    atr_values: np.ndarray | None


def _prepare_replay_data(
    runner: StrategyRunnerService, payload: ReplayStartPayload
) -> _PreparedReplay:
    strategy, params = runner.registry.resolve(
        payload.strategy_id, payload.params, payload.custom_rules
    )
    needed_warmup = runner._compute_needed_warmup(
        strategy=strategy,
        params=params,
        config=payload.config,
        auto_warmup=payload.auto_warmup,
    )

    ohlcv = runner.market_data.fetch_ohlcv(
        symbol=payload.symbol,
        interval=payload.interval,
        start=payload.start,
        end=payload.end,
        adjusted=payload.adjusted,
        warmup_bars=needed_warmup,
        refresh=payload.refresh,
    )
    runner._ensure_evaluatable(ohlcv.bar_count, ohlcv.warmup_bars)

    df = bars_to_dataframe(ohlcv.bars)
    strat_ind_configs = strategy.indicator_configs(params)
    merged_configs = runner._merge_indicator_configs(
        df, strat_ind_configs, payload.extra_indicators
    )
    computed = compute_indicators(ohlcv.bars, merged_configs) if merged_configs else []

    ind_map_for_strategy: dict[str, dict[str, Any]] = {}
    for item in computed:
        ind_map_for_strategy[item.key] = {
            name: df["close"].__class__(vals, index=df.index, dtype=float)
            for name, vals in item.series.items()
        }

    # Ensure strategy generates signals using exact strategy indicator keys.
    signals = strategy.generate_signals(
        df=df,
        indicators=ind_map_for_strategy,
        params=params,
        allow_short=payload.config.allow_short,
    )

    w = ohlcv.warmup_bars
    eval_bars = ohlcv.bars[w:]
    resolved_cfg = payload.config.model_copy(
        update={"warmup_bars": w, "interval": ohlcv.interval}
    )
    anchor_price = (
        eval_bars[0].open
        if resolved_cfg.execution_timing == "next_open" and eval_bars[0].open > 0
        else eval_bars[0].close
    )

    atr_values: np.ndarray | None = None
    if resolved_cfg.position_sizing == "atr_risk":
        atr_values = compute_atr(df, resolved_cfg.atr_period).to_numpy(dtype=float)

    meta = [
        ReplayIndicatorMeta(
            key=item.key,
            id=item.id,
            pane=item.pane,
            outputs=list(item.series.keys()),
        )
        for item in computed
    ]
    series_dict = {item.key: item.series for item in computed}

    return _PreparedReplay(
        symbol=ohlcv.symbol,
        interval=ohlcv.interval,
        start=ohlcv.start,
        end=ohlcv.end,
        strategy_id=strategy.spec.id,
        strategy_name=strategy.spec.name,
        params=params,
        bars=ohlcv.bars,
        warmup_bars=w,
        signals=signals,
        indicator_meta=meta,
        indicator_series=series_dict,
        config=resolved_cfg,
        anchor_price=anchor_price,
        atr_values=atr_values,
    )


def _indicator_snapshot_at(
    prepared: _PreparedReplay, bar_index: int
) -> dict[str, dict[str, float | None]]:
    return {
        key: {
            out_name: values[bar_index]
            for out_name, values in outputs.items()
        }
        for key, outputs in prepared.indicator_series.items()
    }


def _create_session_with_warmup(
    prepared: _PreparedReplay,
) -> EventDrivenSimulationSession:
    session = EventDrivenSimulationSession(
        config=prepared.config,
        benchmark_anchor_price=prepared.anchor_price,
    )
    for idx in range(prepared.warmup_bars):
        session.step(
            bar=prepared.bars[idx],
            signal=prepared.signals[idx],
            is_warmup=True,
            atr_value=None,
        )
    return session


def _step_eval_bar(
    prepared: _PreparedReplay,
    session: EventDrivenSimulationSession,
    eval_index: int,
) -> tuple[StepEvent, int]:
    bar_idx = prepared.warmup_bars + eval_index
    atr_val: float | None = None
    if prepared.atr_values is not None:
        atr_idx = (
            bar_idx - 1
            if prepared.config.execution_timing == "next_open" and bar_idx > 0
            else bar_idx
        )
        candidate = float(prepared.atr_values[atr_idx])
        if math.isfinite(candidate):
            atr_val = candidate

    event = session.step(
        bar=prepared.bars[bar_idx],
        signal=prepared.signals[bar_idx],
        is_warmup=False,
        atr_value=atr_val,
    )
    return event, bar_idx


def _compute_running_metrics(
    prepared: _PreparedReplay,
    session: EventDrivenSimulationSession,
) -> Any:
    extra_comm, extra_slip = session.open_position_costs()
    return compute_performance_metrics(
        initial_capital=prepared.config.initial_capital,
        equity_curve=session.equity_curve,
        trades=session.trades,
        interval=prepared.config.interval,
        annual_periods=prepared.config.annual_periods,
        risk_free_rate=prepared.config.risk_free_rate,
        extra_commissions=extra_comm,
        extra_slippage_cost=extra_slip,
    )


@router.websocket("/ws/simulate")
async def websocket_simulate(websocket: WebSocket) -> None:
    """Interactive WebSocket endpoint streaming bar-by-bar simulation ticks."""
    await websocket.accept()
    runner: StrategyRunnerService = websocket.app.state.strategy_runner

    prepared: _PreparedReplay | None = None
    session: EventDrivenSimulationSession | None = None
    eval_cursor = 0
    playing = False
    speed_ms = 120

    receive_task: asyncio.Task[dict[str, Any]] | None = None

    try:
        while True:
            if receive_task is None:
                receive_task = asyncio.create_task(websocket.receive_json())

            total_eval = (
                len(prepared.bars) - prepared.warmup_bars
                if prepared is not None
                else 0
            )

            if playing and prepared is not None and session is not None and eval_cursor < total_eval:
                sleep_task = asyncio.create_task(asyncio.sleep(speed_ms / 1000.0))
                done, _ = await asyncio.wait(
                    {receive_task, sleep_task},
                    return_when=asyncio.FIRST_COMPLETED,
                )
                if sleep_task in done and receive_task not in done:
                    event, bar_idx = _step_eval_bar(prepared, session, eval_cursor)
                    metrics = _compute_running_metrics(prepared, session)
                    tick = ReplayTickMessage(
                        eval_index=eval_cursor,
                        total_eval_bars=total_eval,
                        bar=prepared.bars[bar_idx],
                        indicators=_indicator_snapshot_at(prepared, bar_idx),
                        signal=prepared.signals[bar_idx],
                        equity_point=event.equity_point,
                        new_trades=event.closed_trades,
                        open_position=event.open_position,
                        metrics=metrics,
                    )
                    await websocket.send_json(tick.model_dump())
                    eval_cursor += 1
                    if eval_cursor >= total_eval:
                        playing = False
                        await websocket.send_json(
                            {
                                "type": "complete",
                                "total_eval_bars": total_eval,
                                "metrics": metrics.model_dump(),
                                "open_position": (
                                    event.open_position.model_dump()
                                    if event.open_position
                                    else None
                                ),
                            }
                        )
                    continue

                # Cancel sleep task if command arrived first.
                if not sleep_task.done():
                    sleep_task.cancel()
                    try:
                        await sleep_task
                    except asyncio.CancelledError:
                        pass

            # Wait for next client message.
            msg = await receive_task
            receive_task = None

            action = str(msg.get("action", "")).strip().lower()

            if action == "start":
                playing = False
                try:
                    payload = ReplayStartPayload.model_validate(msg.get("payload", {}))
                    prepared = await asyncio.to_thread(
                        _prepare_replay_data, runner, payload
                    )
                except (
                    ValidationError,
                    MarketDataValidationError,
                    IndicatorValidationError,
                    StrategyValidationError,
                    BacktestValidationError,
                    StrategyNotFoundError,
                    MarketDataUpstreamError,
                ) as exc:
                    await websocket.send_json({"type": "error", "detail": str(exc)})
                    continue

                session = _create_session_with_warmup(prepared)
                eval_cursor = 0
                speed_ms = payload.speed_ms
                playing = payload.auto_play

                warmup_snapshots = [
                    ReplayWarmupSnapshot(
                        bar=prepared.bars[i],
                        indicators=_indicator_snapshot_at(prepared, i),
                    )
                    for i in range(prepared.warmup_bars)
                ]
                init_msg = ReplayInitMessage(
                    symbol=prepared.symbol,
                    interval=prepared.interval,
                    start=prepared.start,
                    end=prepared.end,
                    strategy_id=prepared.strategy_id,
                    strategy_name=prepared.strategy_name,
                    params=prepared.params,
                    total_eval_bars=len(prepared.bars) - prepared.warmup_bars,
                    indicator_meta=prepared.indicator_meta,
                    warmup=warmup_snapshots,
                )
                await websocket.send_json(init_msg.model_dump())

            elif action == "play":
                if prepared is None or session is None:
                    await websocket.send_json(
                        {"type": "error", "detail": "Send 'start' before 'play'."}
                    )
                    continue
                if eval_cursor < (len(prepared.bars) - prepared.warmup_bars):
                    playing = True

            elif action == "pause":
                playing = False
                await websocket.send_json({"type": "paused", "eval_index": eval_cursor})

            elif action == "speed":
                raw_speed = msg.get("speed_ms", speed_ms)
                try:
                    speed_ms = max(10, min(5000, int(raw_speed)))
                except (TypeError, ValueError):
                    await websocket.send_json(
                        {"type": "error", "detail": "Invalid speed_ms value."}
                    )

            elif action == "step":
                if prepared is None or session is None:
                    await websocket.send_json(
                        {"type": "error", "detail": "Send 'start' before 'step'."}
                    )
                    continue
                playing = False
                count = max(1, min(50, int(msg.get("count", 1))))
                total_eval = len(prepared.bars) - prepared.warmup_bars
                steps_taken = 0
                last_event: StepEvent | None = None
                last_metrics = None

                while steps_taken < count and eval_cursor < total_eval:
                    last_event, bar_idx = _step_eval_bar(prepared, session, eval_cursor)
                    last_metrics = _compute_running_metrics(prepared, session)
                    tick = ReplayTickMessage(
                        eval_index=eval_cursor,
                        total_eval_bars=total_eval,
                        bar=prepared.bars[bar_idx],
                        indicators=_indicator_snapshot_at(prepared, bar_idx),
                        signal=prepared.signals[bar_idx],
                        equity_point=last_event.equity_point,
                        new_trades=last_event.closed_trades,
                        open_position=last_event.open_position,
                        metrics=last_metrics,
                    )
                    await websocket.send_json(tick.model_dump())
                    eval_cursor += 1
                    steps_taken += 1

                if eval_cursor >= total_eval and last_metrics is not None and last_event is not None:
                    await websocket.send_json(
                        {
                            "type": "complete",
                            "total_eval_bars": total_eval,
                            "metrics": last_metrics.model_dump(),
                            "open_position": (
                                last_event.open_position.model_dump()
                                if last_event.open_position
                                else None
                            ),
                        }
                    )

            elif action == "seek":
                if prepared is None:
                    await websocket.send_json(
                        {"type": "error", "detail": "Send 'start' before 'seek'."}
                    )
                    continue
                playing = False
                total_eval = len(prepared.bars) - prepared.warmup_bars
                target = max(0, min(total_eval, int(msg.get("bar_index", 0))))
                session = _create_session_with_warmup(prepared)
                last_event = None
                for i in range(target):
                    last_event, _ = _step_eval_bar(prepared, session, i)
                eval_cursor = target
                metrics = _compute_running_metrics(prepared, session)
                eval_slice = prepared.bars[prepared.warmup_bars : prepared.warmup_bars + target]
                eval_indicators = {
                    key: {
                        out_name: vals[prepared.warmup_bars : prepared.warmup_bars + target]
                        for out_name, vals in outputs.items()
                    }
                    for key, outputs in prepared.indicator_series.items()
                }
                eval_signals = prepared.signals[prepared.warmup_bars : prepared.warmup_bars + target]
                await websocket.send_json(
                    {
                        "type": "snapshot",
                        "eval_index": eval_cursor,
                        "total_eval_bars": total_eval,
                        "bars": [b.model_dump() for b in eval_slice],
                        "indicators": eval_indicators,
                        "signals": eval_signals,
                        "equity_curve": [p.model_dump() for p in session.equity_curve],
                        "trades": [t.model_dump() for t in session.trades],
                        "open_position": (
                            last_event.open_position.model_dump()
                            if last_event and last_event.open_position
                            else None
                        ),
                        "metrics": metrics.model_dump(),
                    }
                )

            elif action == "stop":
                playing = False
                eval_cursor = 0
                if prepared is not None:
                    session = _create_session_with_warmup(prepared)
                await websocket.send_json({"type": "stopped"})

            else:
                await websocket.send_json(
                    {"type": "error", "detail": f"Unknown WebSocket action '{action}'."}
                )

    except WebSocketDisconnect:
        return
    finally:
        if receive_task is not None and not receive_task.done():
            receive_task.cancel()
            try:
                await receive_task
            except (asyncio.CancelledError, WebSocketDisconnect):
                pass
