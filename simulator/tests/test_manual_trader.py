"""Unit tests for the stateful ManualTradingSession engine."""

from __future__ import annotations

import pytest

from backend.models.manual_trade import ManualSessionConfig
from backend.models.market_data import OHLCVBar
from backend.services.manual_trader import (
    ManualOrderValidationError,
    ManualTradingSession,
)


def _bar(ts: int, time_str: str, close: float) -> OHLCVBar:
    return OHLCVBar(
        timestamp=ts,
        time=time_str,
        open=close - 0.5,
        high=close + 1.0,
        low=close - 1.0,
        close=close,
        volume=10_000,
    )


def test_manual_order_validation_rejects_illegal_transactions() -> None:
    cfg = ManualSessionConfig(
        initial_capital=1000.0,
        commission_bps=10.0,
        slippage_bps=0.0,
        allow_short=False,
        allow_fractional_shares=False,
        interval="1d",
    )
    session = ManualTradingSession(
        symbol="AAPL",
        config=cfg,
        benchmark_anchor_price=100.0,
    )

    # 1. Before first evaluation bar
    with pytest.raises(ManualOrderValidationError) as exc_start:
        session.place_order("buy", 1)
    assert exc_start.value.code == "MARKET_NOT_STARTED"

    session.step_bar(_bar(1704067200, "2024-01-01", 100.0), is_warmup=False)

    # 2. Non-positive and non-numeric quantities
    for bad_qty in (0, -3, "not-a-number"):
        with pytest.raises(ManualOrderValidationError):
            session.place_order("buy", bad_qty)

    # 3. Fractional quantity rejected when disabled
    with pytest.raises(ManualOrderValidationError) as exc_frac:
        session.place_order("buy", 1.5)
    assert exc_frac.value.code == "FRACTIONAL_DISABLED"

    # 4. Selling with 0 holdings when shorting disabled
    with pytest.raises(ManualOrderValidationError) as exc_short:
        session.place_order("sell", 1)
    assert exc_short.value.code == "SHORT_DISABLED"

    # 5. Insufficient cash (10 * 100 = 1000 + $1 commission > $1000)
    with pytest.raises(ManualOrderValidationError) as exc_cash:
        session.place_order("buy", 10)
    assert exc_cash.value.code == "INSUFFICIENT_FUNDS"

    # Buy 5 shares cleanly, then try to sell 6 shares
    session.place_order("buy", 5)
    with pytest.raises(ManualOrderValidationError) as exc_hold:
        session.place_order("sell", 6)
    assert exc_hold.value.code == "INSUFFICIENT_HOLDINGS"

    # 6. Post-stop order rejected
    session.finalize(close_open_position=False)
    with pytest.raises(ManualOrderValidationError) as exc_end:
        session.place_order("sell", 1)
    assert exc_end.value.code == "SESSION_ENDED"


def test_manual_scale_in_partial_sell_and_metrics_accounting() -> None:
    cfg = ManualSessionConfig(
        initial_capital=10_000.0,
        commission_bps=0.0,
        fixed_commission=0.0,
        slippage_bps=0.0,
        allow_short=False,
        allow_fractional_shares=True,
        interval="1d",
    )
    session = ManualTradingSession(
        symbol="MSFT",
        config=cfg,
        benchmark_anchor_price=100.0,
    )

    # Bar 0: buy 10 @ $100
    session.step_bar(_bar(1704067200, "2024-01-01", 100.0), is_warmup=False)
    res1 = session.place_order("buy", 10)
    assert res1.portfolio.position_qty == pytest.approx(10.0)
    assert res1.portfolio.cash == pytest.approx(9000.0)
    assert res1.portfolio.equity == pytest.approx(10_000.0)

    # Bar 1: price rises to $120, buy 10 more -> avg entry = $110, qty = 20
    session.step_bar(_bar(1704153600, "2024-01-02", 120.0), is_warmup=False)
    res2 = session.place_order("buy", 10)
    assert res2.portfolio.position_qty == pytest.approx(20.0)
    assert res2.portfolio.avg_entry_price == pytest.approx(110.0)
    assert res2.portfolio.cash == pytest.approx(7800.0)
    assert res2.portfolio.equity == pytest.approx(10_200.0)

    # Bar 2: price rises to $130, sell half (10 shares) -> realized PnL = (130 - 110) * 10 = +200
    session.step_bar(_bar(1704240000, "2024-01-03", 130.0), is_warmup=False)
    res3 = session.place_order("sell", 10)
    assert len(res3.closed_trades) == 1
    assert res3.closed_trades[0].net_pnl == pytest.approx(200.0)
    assert res3.portfolio.position_qty == pytest.approx(10.0)
    assert res3.portfolio.realized_pnl == pytest.approx(200.0)
    # Remaining 10 shares @ $130 = $1300; cash = 7800 + 1300 = 9100; equity = 10400
    assert res3.portfolio.equity == pytest.approx(10_400.0)

    # Finalize with close_open_position=True closes remaining 10 shares @ $130
    closing = session.finalize(close_open_position=True)
    assert closing is not None
    assert session.position is None
    assert session.cash == pytest.approx(10_400.0)
    metrics = session.compute_metrics()
    assert metrics.final_equity == pytest.approx(10_400.0)
    assert metrics.total_trades == 2
    assert metrics.winning_trades == 2
    assert metrics.win_rate_pct == pytest.approx(100.0)


def test_manual_short_selling_and_cover() -> None:
    cfg = ManualSessionConfig(
        initial_capital=5000.0,
        commission_bps=0.0,
        slippage_bps=0.0,
        allow_short=True,
        allow_fractional_shares=True,
        interval="1h",
    )
    session = ManualTradingSession(
        symbol="SPY",
        config=cfg,
        benchmark_anchor_price=100.0,
    )
    session.step_bar(_bar(1704067200, "2024-01-01T14:00:00Z", 100.0), is_warmup=False)

    # Excessive short exceeding 100% equity collateral is rejected
    with pytest.raises(ManualOrderValidationError) as exc_margin:
        session.place_order("sell", 60)
    assert exc_margin.value.code == "INSUFFICIENT_MARGIN"

    # Valid short 20 @ $100
    res_short = session.place_order("sell", 20)
    assert res_short.portfolio.position_side == "short"
    assert res_short.portfolio.position_qty == pytest.approx(-20.0)

    # Price drops to $90 -> cover all 20 shares -> +$200 profit
    session.step_bar(_bar(1704070800, "2024-01-01T15:00:00Z", 90.0), is_warmup=False)
    res_cover = session.place_order("buy", 20)
    assert res_cover.portfolio.position_side == "flat"
    assert res_cover.closed_trades[0].side == "short"
    assert res_cover.closed_trades[0].net_pnl == pytest.approx(200.0)
    assert res_cover.portfolio.equity == pytest.approx(5200.0)
