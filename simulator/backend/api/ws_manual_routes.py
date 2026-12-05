"""WebSocket endpoint for interactive manual paper trading simulation."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import Any, Literal

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from pydantic import ValidationError

from backend.models.backtest import EquityPoint, IndicatorConfig, TradeRecord
from backend.models.manual_trade import (
    ManualEndedMessage,
    ManualIndicatorsUpdatedMessage,
    ManualInitMessage,
    ManualOrderAckMessage,
    ManualOrderRejectedMessage,
    ManualStartPayload,
    ManualTickMessage,
)
from backend.models.market_data import OHLCVBar
from backend.models.replay import ReplayIndicatorMeta, ReplayWarmupSnapshot
from backend.services.indicators import (
    IndicatorValidationError,
    compute_indicators,
)
from backend.services.manual_trader import (
    ManualOrderValidationError,
    ManualTradingSession,
)
from backend.services.market_data import (
    MarketDataUpstreamError,
    MarketDataValidationError,
    validate_interval,
)
from backend.services.strategy_runner import StrategyRunnerService

router = APIRouter(tags=["manual-trade-ws"])


@dataclass
class _PreparedManualMarket:
    symbol: str
    interval: str
    seconds_per_bar: int
    start: str
    end: str
    bars: list[OHLCVBar]
    warmup_bars: int
    indicator_configs: list[IndicatorConfig]
    indicator_meta: list[ReplayIndicatorMeta]
    indicator_series: dict[str, dict[str, list[float | None]]]
    payload: ManualStartPayload


def _compute_warmup_bars(
    configs: list[IndicatorConfig], auto_warmup: bool
) -> int:
    if not auto_warmup:
        return 0
    max_p = 60
    for cfg in configs:
        for val in cfg.params.values():
            if isinstance(val, (int, float)) and val > max_p:
                max_p = int(val)
    return min(250, max(60, max_p))


def _dedupe_indicator_configs(
    configs: list[IndicatorConfig],
) -> list[IndicatorConfig]:
    seen_keys: set[str] = set()
    unique: list[IndicatorConfig] = []
    for cfg in configs:
        key = cfg.alias.strip() if cfg.alias and cfg.alias.strip() else cfg.id
        if key in seen_keys:
            idx = 2
            while f"{key}_{idx}" in seen_keys:
                idx += 1
            key = f"{key}_{idx}"
            cfg = cfg.model_copy(update={"alias": key})
        seen_keys.add(key)
        unique.append(cfg)
    return unique


def _prepare_manual_market(
    runner: StrategyRunnerService, payload: ManualStartPayload
) -> _PreparedManualMarket:
    interval_spec = validate_interval(payload.interval)
    deduped_inds = _dedupe_indicator_configs(payload.extra_indicators)
    warmup = _compute_warmup_bars(deduped_inds, payload.auto_warmup)

    ohlcv = runner.market_data.fetch_ohlcv(
        symbol=payload.symbol,
        interval=payload.interval,
        start=payload.start,
        end=payload.end,
        adjusted=payload.adjusted,
        warmup_bars=warmup,
        refresh=payload.refresh,
    )
    eval_count = ohlcv.bar_count - ohlcv.warmup_bars
    if eval_count <= 0:
        raise MarketDataValidationError(
            f"No evaluation bars returned for {ohlcv.symbol} ({ohlcv.interval}) "
            f"between {ohlcv.start} and {ohlcv.end}. Adjust start/end or interval."
        )

    computed = compute_indicators(ohlcv.bars, deduped_inds) if deduped_inds else []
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

    resolved_cfg = payload.config.model_copy(update={"interval": ohlcv.interval})
    resolved_payload = payload.model_copy(update={"config": resolved_cfg})

    return _PreparedManualMarket(
        symbol=ohlcv.symbol,
        interval=ohlcv.interval,
        seconds_per_bar=interval_spec.seconds_per_bar,
        start=ohlcv.start,
        end=ohlcv.end,
        bars=ohlcv.bars,
        warmup_bars=ohlcv.warmup_bars,
        indicator_configs=deduped_inds,
        indicator_meta=meta,
        indicator_series=series_dict,
        payload=resolved_payload,
    )


def _indicator_point_at(
    prepared: _PreparedManualMarket, bar_index: int
) -> dict[str, dict[str, float | None]]:
    return {
        key: {out_name: values[bar_index] for out_name, values in outputs.items()}
        for key, outputs in prepared.indicator_series.items()
    }


def _indicator_slice(
    prepared: _PreparedManualMarket, start_idx: int, end_idx: int
) -> dict[str, dict[str, list[float | None]]]:
    return {
        key: {
            out_name: values[start_idx:end_idx]
            for out_name, values in outputs.items()
        }
        for key, outputs in prepared.indicator_series.items()
    }


def _build_ended_message(
    prepared: _PreparedManualMarket,
    session: ManualTradingSession,
    eval_cursor: int,
    reason: Literal["stopped", "completed"],
    close_open_position: bool,
) -> ManualEndedMessage:
    closing_exec = session.finalize(close_open_position=close_open_position)
    eval_bars = prepared.bars[prepared.warmup_bars : prepared.warmup_bars + eval_cursor]
    eval_start = eval_bars[0].time if eval_bars else prepared.start
    eval_end = eval_bars[-1].time if eval_bars else prepared.end

    return ManualEndedMessage(
        reason=reason,
        eval_index=eval_cursor,
        total_eval_bars=len(prepared.bars) - prepared.warmup_bars,
        evaluation_start=eval_start,
        evaluation_end=eval_end,
        closed_on_stop=close_open_position and closing_exec is not None,
        forced_closing_execution=closing_exec,
        portfolio=session.get_portfolio_state(),
        metrics=session.compute_metrics(),
        equity_curve=session.equity_curve,
        trades=session.trades,
        executions=session.executions,
        open_position=session.get_open_position_summary(),
    )


@router.websocket("/ws/manual-trade")
async def websocket_manual_trade(websocket: WebSocket) -> None:
    """Interactive WebSocket endpoint for manual paper trading at variable market speeds."""
    await websocket.accept()
    runner: StrategyRunnerService = websocket.app.state.strategy_runner

    prepared: _PreparedManualMarket | None = None
    session: ManualTradingSession | None = None
    eval_cursor = 0
    playing = False
    market_speed_sec = 3600
    skip_market_gaps = True
    close_on_stop = False
    sim_clock_ts = 0.0
    virtual_bar_debt = 0.0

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

            if (
                playing
                and prepared is not None
                and session is not None
                and not session.ended
                and eval_cursor < total_eval
            ):
                loop = asyncio.get_running_loop()
                if skip_market_gaps:
                    bars_per_sec = max(
                        1e-6, market_speed_sec / max(1, prepared.seconds_per_bar)
                    )
                    sleep_sec = (
                        0.1
                        if bars_per_sec > 10.0
                        else min(60.0, max(0.05, 1.0 / bars_per_sec))
                    )
                else:
                    next_bar_ts = prepared.bars[prepared.warmup_bars + eval_cursor].timestamp
                    market_gap = max(0.0, float(next_bar_ts) - sim_clock_ts)
                    real_wait = market_gap / max(1, market_speed_sec)
                    sleep_sec = min(60.0, max(0.05, real_wait))

                t0 = loop.time()
                sleep_task = asyncio.create_task(asyncio.sleep(sleep_sec))
                done, _ = await asyncio.wait(
                    {receive_task, sleep_task},
                    return_when=asyncio.FIRST_COMPLETED,
                )

                if sleep_task in done and receive_task not in done:
                    dt = max(0.01, loop.time() - t0)
                    batch_bars: list[OHLCVBar] = []
                    batch_eq: list[EquityPoint] = []
                    start_bar_abs = prepared.warmup_bars + eval_cursor

                    if skip_market_gaps:
                        bars_per_sec = max(
                            1e-6, market_speed_sec / max(1, prepared.seconds_per_bar)
                        )
                        if bars_per_sec <= 10.0:
                            step_count = 1
                            virtual_bar_debt = 0.0
                        else:
                            virtual_bar_debt += bars_per_sec * dt
                            step_count = min(50, max(1, int(virtual_bar_debt)))
                            virtual_bar_debt = max(0.0, virtual_bar_debt - step_count)

                        while step_count > 0 and eval_cursor < total_eval:
                            bar_idx = prepared.warmup_bars + eval_cursor
                            bar = prepared.bars[bar_idx]
                            eq_pt = session.step_bar(bar, is_warmup=False)
                            assert eq_pt is not None
                            batch_bars.append(bar)
                            batch_eq.append(eq_pt)
                            sim_clock_ts = float(bar.timestamp)
                            eval_cursor += 1
                            step_count -= 1
                    else:
                        sim_clock_ts += market_speed_sec * dt
                        while eval_cursor < total_eval and len(batch_bars) < 50:
                            bar_idx = prepared.warmup_bars + eval_cursor
                            bar = prepared.bars[bar_idx]
                            if bar.timestamp <= sim_clock_ts or not batch_bars:
                                eq_pt = session.step_bar(bar, is_warmup=False)
                                assert eq_pt is not None
                                batch_bars.append(bar)
                                batch_eq.append(eq_pt)
                                sim_clock_ts = max(sim_clock_ts, float(bar.timestamp))
                                eval_cursor += 1
                            else:
                                break

                    if batch_bars:
                        end_bar_abs = prepared.warmup_bars + eval_cursor
                        tick_msg = ManualTickMessage(
                            eval_index=eval_cursor,
                            total_eval_bars=total_eval,
                            bars=batch_bars,
                            indicators=_indicator_slice(
                                prepared, start_bar_abs, end_bar_abs
                            ),
                            equity_points=batch_eq,
                            portfolio=session.get_portfolio_state(),
                            open_position=session.get_open_position_summary(),
                            metrics=session.compute_metrics(),
                        )
                        await websocket.send_json(tick_msg.model_dump())

                    if eval_cursor >= total_eval:
                        playing = False
                        ended_msg = _build_ended_message(
                            prepared=prepared,
                            session=session,
                            eval_cursor=eval_cursor,
                            reason="completed",
                            close_open_position=close_on_stop,
                        )
                        await websocket.send_json(ended_msg.model_dump())
                    continue

                if not sleep_task.done():
                    sleep_task.cancel()
                    try:
                        await sleep_task
                    except asyncio.CancelledError:
                        pass

            msg = await receive_task
            receive_task = None
            action = str(msg.get("action", "")).strip().lower()

            if action == "start":
                playing = False
                try:
                    payload = ManualStartPayload.model_validate(msg.get("payload", {}))
                    prepared = await asyncio.to_thread(
                        _prepare_manual_market, runner, payload
                    )
                except (
                    ValidationError,
                    MarketDataValidationError,
                    IndicatorValidationError,
                    MarketDataUpstreamError,
                ) as exc:
                    await websocket.send_json({"type": "error", "detail": str(exc)})
                    continue

                w = prepared.warmup_bars
                eval_bars = prepared.bars[w:]
                anchor_price = eval_bars[0].close

                session = ManualTradingSession(
                    symbol=prepared.symbol,
                    config=prepared.payload.config,
                    benchmark_anchor_price=anchor_price,
                )
                for i in range(w):
                    session.step_bar(prepared.bars[i], is_warmup=True)

                # Reveal bar 0 immediately so user sees the start candle & live quote right away.
                first_eq = session.step_bar(eval_bars[0], is_warmup=False)
                assert first_eq is not None
                eval_cursor = 1
                sim_clock_ts = float(eval_bars[0].timestamp)
                virtual_bar_debt = 0.0
                market_speed_sec = prepared.payload.market_speed_sec
                skip_market_gaps = prepared.payload.skip_market_gaps
                close_on_stop = bool(msg.get("close_on_stop", False))
                playing = prepared.payload.auto_play and eval_cursor < len(eval_bars)

                warmup_snapshots = [
                    ReplayWarmupSnapshot(
                        bar=prepared.bars[i],
                        indicators=_indicator_point_at(prepared, i),
                    )
                    for i in range(w)
                ]
                init_msg = ManualInitMessage(
                    symbol=prepared.symbol,
                    interval=prepared.interval,
                    start=prepared.start,
                    end=prepared.end,
                    total_eval_bars=len(eval_bars),
                    seconds_per_bar=prepared.seconds_per_bar,
                    indicator_meta=prepared.indicator_meta,
                    warmup=warmup_snapshots,
                    portfolio=session.get_portfolio_state(),
                    metrics=session.compute_metrics(),
                )
                await websocket.send_json(init_msg.model_dump())

                # Push bar 0 as initial evaluation frame.
                bar0_tick = ManualTickMessage(
                    eval_index=eval_cursor,
                    total_eval_bars=len(eval_bars),
                    bars=[eval_bars[0]],
                    indicators=_indicator_slice(prepared, w, w + 1),
                    equity_points=[first_eq],
                    portfolio=session.get_portfolio_state(),
                    open_position=session.get_open_position_summary(),
                    metrics=session.compute_metrics(),
                )
                await websocket.send_json(bar0_tick.model_dump())

                if eval_cursor >= len(eval_bars):
                    playing = False
                    ended_msg = _build_ended_message(
                        prepared=prepared,
                        session=session,
                        eval_cursor=eval_cursor,
                        reason="completed",
                        close_open_position=close_on_stop,
                    )
                    await websocket.send_json(ended_msg.model_dump())

            elif action == "play":
                if prepared is None or session is None or session.ended:
                    await websocket.send_json(
                        {"type": "error", "detail": "Start an active manual session before playing."}
                    )
                    continue
                if eval_cursor < total_eval:
                    virtual_bar_debt = 0.0
                    playing = True

            elif action == "pause":
                playing = False
                await websocket.send_json({"type": "paused", "eval_index": eval_cursor})

            elif action == "set_speed":
                raw_speed = msg.get("market_speed_sec", market_speed_sec)
                try:
                    market_speed_sec = max(60, min(604800, int(raw_speed)))
                    if "skip_market_gaps" in msg:
                        skip_market_gaps = bool(msg["skip_market_gaps"])
                    virtual_bar_debt = 0.0
                except (TypeError, ValueError):
                    await websocket.send_json(
                        {"type": "error", "detail": "Invalid market_speed_sec value."}
                    )

            elif action == "step":
                if prepared is None or session is None or session.ended:
                    await websocket.send_json(
                        {"type": "error", "detail": "Start an active manual session before stepping."}
                    )
                    continue
                playing = False
                count = max(1, min(50, int(msg.get("count", 1))))
                start_abs = prepared.warmup_bars + eval_cursor
                stepped_bars: list[OHLCVBar] = []
                stepped_eq: list[EquityPoint] = []
                while len(stepped_bars) < count and eval_cursor < total_eval:
                    bar_idx = prepared.warmup_bars + eval_cursor
                    bar = prepared.bars[bar_idx]
                    eq_pt = session.step_bar(bar, is_warmup=False)
                    assert eq_pt is not None
                    stepped_bars.append(bar)
                    stepped_eq.append(eq_pt)
                    sim_clock_ts = float(bar.timestamp)
                    eval_cursor += 1

                if stepped_bars:
                    end_abs = prepared.warmup_bars + eval_cursor
                    tick_msg = ManualTickMessage(
                        eval_index=eval_cursor,
                        total_eval_bars=total_eval,
                        bars=stepped_bars,
                        indicators=_indicator_slice(prepared, start_abs, end_abs),
                        equity_points=stepped_eq,
                        portfolio=session.get_portfolio_state(),
                        open_position=session.get_open_position_summary(),
                        metrics=session.compute_metrics(),
                    )
                    await websocket.send_json(tick_msg.model_dump())

                if eval_cursor >= total_eval:
                    ended_msg = _build_ended_message(
                        prepared=prepared,
                        session=session,
                        eval_cursor=eval_cursor,
                        reason="completed",
                        close_open_position=close_on_stop,
                    )
                    await websocket.send_json(ended_msg.model_dump())

            elif action in ("buy", "sell", "close_position"):
                if prepared is None or session is None:
                    reject = ManualOrderRejectedMessage(
                        code="NO_ACTIVE_SESSION",
                        detail="Start a manual trading session before placing orders.",
                        side="sell" if action in ("sell", "close_position") else "buy",
                        requested_qty=None,
                    )
                    await websocket.send_json(reject.model_dump())
                    continue

                if action == "close_position":
                    if session.position is None:
                        reject = ManualOrderRejectedMessage(
                            code="NO_OPEN_POSITION",
                            detail="There is no open position to close.",
                            side="sell",
                            requested_qty=0.0,
                        )
                        await websocket.send_json(reject.model_dump())
                        continue
                    order_side: Literal["buy", "sell"] = (
                        "sell" if session.position.side == "long" else "buy"
                    )
                    req_qty: Any = session.position.quantity
                else:
                    order_side = "buy" if action == "buy" else "sell"
                    req_qty = msg.get("quantity")

                try:
                    fill_res = session.place_order(order_side, req_qty)
                    ack = ManualOrderAckMessage(
                        execution=fill_res.execution,
                        new_trades=fill_res.closed_trades,
                        equity_point=fill_res.equity_point,
                        portfolio=fill_res.portfolio,
                        open_position=fill_res.open_position,
                        metrics=fill_res.metrics,
                    )
                    await websocket.send_json(ack.model_dump())
                except ManualOrderValidationError as exc:
                    parsed_req: float | None = None
                    try:
                        parsed_req = float(req_qty)
                    except (TypeError, ValueError):
                        parsed_req = None
                    reject = ManualOrderRejectedMessage(
                        code=exc.code,
                        detail=exc.detail,
                        side=order_side,
                        requested_qty=parsed_req,
                    )
                    await websocket.send_json(reject.model_dump())

            elif action == "update_indicators":
                if prepared is None:
                    await websocket.send_json(
                        {"type": "error", "detail": "No active manual session."}
                    )
                    continue
                try:
                    raw_inds = msg.get("extra_indicators", [])
                    next_cfgs = _dedupe_indicator_configs(
                        [IndicatorConfig.model_validate(item) for item in raw_inds]
                    )
                    computed = (
                        await asyncio.to_thread(
                            compute_indicators, prepared.bars, next_cfgs
                        )
                        if next_cfgs
                        else []
                    )
                    prepared.indicator_configs = next_cfgs
                    prepared.indicator_meta = [
                        ReplayIndicatorMeta(
                            key=item.key,
                            id=item.id,
                            pane=item.pane,
                            outputs=list(item.series.keys()),
                        )
                        for item in computed
                    ]
                    prepared.indicator_series = {
                        item.key: item.series for item in computed
                    }
                    revealed_end = prepared.warmup_bars + eval_cursor
                    upd_msg = ManualIndicatorsUpdatedMessage(
                        indicator_meta=prepared.indicator_meta,
                        indicators=_indicator_slice(prepared, 0, revealed_end),
                    )
                    await websocket.send_json(upd_msg.model_dump())
                except (ValidationError, IndicatorValidationError) as exc:
                    await websocket.send_json({"type": "error", "detail": str(exc)})

            elif action == "stop":
                playing = False
                if "close_on_stop" in msg:
                    close_on_stop = bool(msg["close_on_stop"])
                if prepared is not None and session is not None and not session.ended:
                    ended_msg = _build_ended_message(
                        prepared=prepared,
                        session=session,
                        eval_cursor=eval_cursor,
                        reason="stopped",
                        close_open_position=close_on_stop,
                    )
                    await websocket.send_json(ended_msg.model_dump())
                else:
                    await websocket.send_json({"type": "error", "detail": "No active manual session to stop."})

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
