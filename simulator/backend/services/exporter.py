"""Export utilities generating RFC-4180 CSV trade ledgers and JSON backtest reports."""

from __future__ import annotations

import csv
import io
import re

from backend.models.strategy import BacktestRunResponse

_SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]+")


def sanitize_filename_token(token: str) -> str:
    """Sanitize symbol or strategy identifiers for Content-Disposition filenames."""
    cleaned = _SAFE_FILENAME_RE.sub("_", token.strip())
    return cleaned.strip("._-") or "export"


def trades_to_csv(response: BacktestRunResponse) -> str:
    """Serialize executed trades from a BacktestRunResponse into CSV text."""
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(
        [
            "trade_id",
            "side",
            "entry_time",
            "entry_price",
            "exit_time",
            "exit_price",
            "quantity",
            "gross_pnl",
            "commission_paid",
            "slippage_cost",
            "net_pnl",
            "return_pct",
            "holding_bars",
            "exit_reason",
        ]
    )
    for t in response.result.trades:
        writer.writerow(
            [
                t.trade_id,
                t.side,
                t.entry_time,
                f"{t.entry_price:.6f}",
                t.exit_time,
                f"{t.exit_price:.6f}",
                f"{t.quantity:.6f}",
                f"{t.gross_pnl:.4f}",
                f"{t.commission_paid:.4f}",
                f"{t.slippage_cost:.4f}",
                f"{t.net_pnl:.4f}",
                f"{t.return_pct:.4f}",
                t.holding_bars,
                t.exit_reason,
            ]
        )
    return buf.getvalue()
