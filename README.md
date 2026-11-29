# trade_strat — Algorithmic Trading & Backtesting Platform

A quantitative trading strategy research repository featuring an interactive, localhost **Quant Trading Simulator & Backtesting Platform** ([`simulator/`](simulator/README.md)) powered by **FastAPI**, **`yfinance`**, **SQLite WAL caching**, **React + TypeScript + Vite**, and **TradingView Lightweight Charts v5**.

---

## Highlights

- **Normalized Market Data & Smart Cache (`yfinance` + SQLite WAL)**
  - Supports intraday and higher timeframes (`1m`, `2m`, `5m`, `15m`, `30m`, `90m`, `1h`, `1d`, `5d`, `1wk`, `1mo`, `3mo`) with built-in Yahoo Finance lookback guardrails.
  - Normalizes MultiIndex `yfinance` outputs, treats `YYYY-MM-DD` `end` dates inclusively through `23:59:59 UTC`, preserves exchange calendar dates on multi-day bars, and preloads `warmup_bars` before `start`.
  - Coalesces cached windows in `simulator/data/market_cache.sqlite3` with separate TTLs for live (15m) vs. settled historical (7d) series.

- **12 Strictly Causal Technical Indicators**
  - **Chart Overlays (`overlay`):** `sma`, `ema`, `wma`, `bollinger`, `vwap` (`auto` / `session` / `cumulative` anchor), `supertrend`
  - **Oscillator Sub-Panes (`subpane`):** `rsi`, `macd`, `atr`, `stochastic`, `roc`, `volume_sma`
  - Every indicator supports both batch DataFrame calculation and bar-by-bar `IncrementalIndicatorTracker` updates without look-ahead bias.

- **Dual Backtesting Engines & Risk Controls**
  - **`EventDrivenBacktester` & `EventDrivenSimulationSession`:** Stateful execution engine supporting `next_open` (default, causal) or `same_close` timing, long/short & reversals, bps + fixed commissions, slippage, 4 position sizing modes (`percent_equity`, `fixed_cash`, `fixed_shares`, `atr_risk`), fractional/whole share rounding, and intra-bar Stop-Loss, Take-Profit, and Trailing Stop exits (including gap-through fill pricing).
  - **`VectorizedBacktester`:** High-speed vectorized evaluator aligned with event-driven fill mechanics for rapid parameter sweeps.

- **Built-In Strategies, Visual Rule Builder & Python Plugins**
  - **5 Built-in Presets:** `ma_crossover`, `rsi_mean_reversion`, `bollinger_bands`, `macd_momentum`, `supertrend_trend`
  - **Custom Rule Builder (`custom_rules`):** Declarative JSON DSL supporting `all` (`AND`) / `any` (`OR`) rule groups, operators (`gt`, `gte`, `lt`, `lte`, `cross_above`, `cross_below`), and price, indicator output, or constant operands.
  - **Plugin Auto-Discovery:** Drop any `.py` file subclassing `BaseStrategy` into `simulator/strategies/` and it registers automatically at startup.

- **Localhost Analytics Studio & Live Replay (`WebSocket`)**
  - Interactive TradingView Lightweight Charts v5 workspace with candlestick, volume, indicator overlays/sub-panes, and Buy/Sell/SL/TP chart markers.
  - **5 Analytics Views:** *Performance & Heatmap* (KPI cards + monthly compounded returns matrix), *Equity & Drawdown* (vs. Buy & Hold), *Trade Ledger* (click-to-zoom trades), *Strategy Comparison* (up to 6 strategies side-by-side), and *Parameter Sweep* (grid search heatmap & ranked leaderboard).
  - **Live WebSocket Replay (`WS /ws/simulate`):** Stream bar-by-bar simulation playback with `play`, `pause`, `step`, `speed`, `seek`, and `stop` controls.
  - **Data Exports:** One-click client and server exports (`POST /api/backtest/export`) for CSV trade ledgers and full JSON backtest reports.

---

## Repository Layout

```text
trade_strat/
├── README.md                        # Repository overview & quick-start guide
├── requirements.txt                 # Root research environment dependencies
├── data.xlsx                        # Sample root dataset spreadsheet
├── dataset/                         # Historical backtest & transaction spreadsheets (.xlsx)
└── simulator/                       # Full-stack localhost trading simulator
    ├── README.md                    # Phase-by-phase engineering documentation
    ├── pyproject.toml               # Python package & pytest configuration (Python >= 3.11)
    ├── requirements.txt             # Backend runtime & test dependencies
    ├── run.py                       # Single-command CLI launcher (builds SPA / starts Uvicorn / opens browser)
    ├── start.ps1                    # Windows PowerShell convenience wrapper
    ├── backend/
    │   ├── main.py                  # FastAPI app wiring & built SPA static serving
    │   ├── config.py                # SIMULATOR_* environment settings
    │   ├── api/                     # REST routes (data, indicators, strategies, backtest) & WS replay
    │   ├── models/                  # Pydantic schemas for OHLCV, strategies, sweeps, metrics & replay
    │   └── services/                # yfinance fetcher, SQLite WAL cache, indicators, backtester, metrics, exporter
    ├── strategies/
    │   ├── base.py                  # BaseStrategy interface & parameter validation
    │   ├── presets.py               # 5 classic strategy presets
    │   └── rule_engine.py           # Declarative CustomRuleStrategy DSL evaluator
    ├── frontend/
    │   ├── package.json             # React 19 + TypeScript + Vite + Lightweight Charts v5
    │   └── src/
    │       ├── App.tsx              # Main studio UI, replay controls & analytics tabs
    │       ├── api.ts               # Typed REST & WebSocket client
    │       ├── styles.css           # Light/dark adaptive theme & responsive layout
    │       └── components/          # TradingChart, EquityChart, RuleBuilder, MetricsPanel, MonthlyHeatmap, ComparePanel, SweepPanel, TradeTable, ErrorBoundary
    └── tests/                       # Pytest suite covering market data, cache, indicators, backtester, metrics, strategies, APIs & WS replay
```

---

## Quick Start

### Prerequisites
- **Python `>= 3.11`** (with [`uv`](https://docs.astral.sh/uv/) or standard `venv` + `pip`)
- **Node.js & `npm`** (required once on a fresh clone to install frontend dependencies and build `simulator/frontend/dist`, which is gitignored)

### 1. Clone & Install Backend Dependencies

```powershell
git clone https://github.com/kaustavbhowal21/trade_strat.git
cd trade_strat\simulator
```

Using `uv` (recommended):
```powershell
uv venv .venv
uv pip install --python .venv\Scripts\python.exe -r requirements.txt
```

Or using standard Python `venv`:
```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

### 2. Install & Build the Frontend SPA

On a fresh clone, build the React/Vite bundle into `simulator/frontend/dist/`:

```powershell
cd frontend
npm install
npm run build
cd ..
```

*(During active frontend UI development, you can also run `npm run dev` on port `5173`, which works seamlessly alongside CORS defaults.)*

### 3. Launch the Simulator

From `simulator/`:

```powershell
.\.venv\Scripts\python.exe run.py
```

Or on Windows PowerShell:

```powershell
.\start.ps1
```

Optional launcher flags (`python run.py --help`):
- `--host 127.0.0.1` — bind address (default: `127.0.0.1`)
- `--port 8080` — custom HTTP port (default: `8000`)
- `--build` — rebuild `frontend/dist` with `npm run build` before starting
- `--reload` — enable Uvicorn auto-reload during backend development
- `--no-browser` — start the server without automatically opening a browser tab

Once running, visit:
- **Trading Simulator UI:** `http://127.0.0.1:8000/`
- **Interactive Swagger API Docs:** `http://127.0.0.1:8000/docs`
- **ReDoc API Docs:** `http://127.0.0.1:8000/redoc`
- **Health Endpoint:** `http://127.0.0.1:8000/api/health`
- **Live Replay WebSocket:** `ws://127.0.0.1:8000/ws/simulate`

---

## Configuration

Backend settings load from defaults or `SIMULATOR_*` environment variables (see [`simulator/backend/config.py`](simulator/backend/config.py)):

| Environment Variable | Default | Purpose |
| :--- | :--- | :--- |
| `SIMULATOR_CACHE_DB_PATH` | `simulator/data/market_cache.sqlite3` | Local SQLite WAL cache file path |
| `SIMULATOR_LIVE_CACHE_TTL_SECONDS` | `900` (15 min) | TTL for windows touching recent market activity |
| `SIMULATOR_HISTORICAL_CACHE_TTL_SECONDS` | `604800` (7 days) | TTL for settled historical OHLCV windows |
| `SIMULATOR_METADATA_CACHE_TTL_SECONDS` | `86400` (24 hours) | TTL for ticker validation & metadata |

---

## REST & WebSocket API Overview

| Method / Protocol | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/api/health` | Service status, version, and build phase |
| `GET` | `/api/data/intervals` | Supported timeframes and Yahoo Finance lookback constraints |
| `GET` | `/api/data/ohlcv` | Fetch normalized OHLCV bars (`symbol`, `interval`, `start`, `end`, `adjusted`, `warmup_bars`, `refresh`) |
| `GET` | `/api/data/ticker/{symbol}` | Validate ticker symbol and return exchange/currency/reference metadata |
| `GET` | `/api/data/cache` | Inspect cached symbol count, series count, and total cached bars |
| `DELETE` | `/api/data/cache` | Clear all cached data or filter by `?symbol=...` |
| `GET` | `/api/indicators` | List all 12 technical indicators and their parameter schemas |
| `POST` | `/api/indicators/compute` | Fetch OHLCV bars and compute requested indicators |
| `GET` | `/api/strategies` | List built-in presets, discovered plugins, and `custom_rules` schema |
| `GET` | `/api/strategies/{strategy_id}` | Inspect a single strategy's parameter schema |
| `POST` | `/api/backtest/run` | Execute a single preset, plugin, or `custom_rules` backtest |
| `POST` | `/api/backtest/compare` | Compare up to 6 strategies side-by-side over an identical market window |
| `POST` | `/api/backtest/sweep` | Run a 1D/2D+ parameter grid search (up to 250 combinations) ranked by chosen KPI |
| `POST` | `/api/backtest/export` | Export completed trade log (`csv`) or full report (`json`) as a file download |
| `WS` | `/ws/simulate` | Interactive bar-by-bar simulation replay stream (`start`, `play`, `pause`, `step`, `speed`, `seek`, `stop`) |

---

## Adding Custom Python Strategies

Drop any `.py` file inside [`simulator/strategies/`](simulator/strategies/) implementing `BaseStrategy` (see [`simulator/strategies/base.py`](simulator/strategies/base.py)):

```python
import pandas as pd
from backend.models.backtest import IndicatorConfig
from backend.models.strategy import StrategyParamSpec, StrategySpec
from strategies.base import BaseStrategy


class MyCustomStrategy(BaseStrategy):
    spec = StrategySpec(
        id="my_custom_strategy",
        name="My Custom Strategy",
        category="trend",
        description="Example custom plugin strategy.",
        supports_short=True,
        params=[
            StrategyParamSpec(
                name="period", label="EMA Period", param_type="int", default=20, min_value=2, max_value=200
            )
        ],
    )

    def required_warmup_bars(self, params: dict) -> int:
        return int(params["period"])

    def indicator_configs(self, params: dict) -> list[IndicatorConfig]:
        return [IndicatorConfig(id="ema", params={"period": params["period"]}, alias="ema_main")]

    def generate_signals(self, df: pd.DataFrame, indicators: dict, params: dict, allow_short: bool) -> list[int | None]:
        close = df["close"]
        ema = indicators["ema_main"]["value"]
        signals: list[int | None] = []
        for c, e in zip(close, ema):
            if pd.isna(e):
                signals.append(None)
            elif c > e:
                signals.append(1)
            elif c < e:
                signals.append(-1 if allow_short else 0)
            else:
                signals.append(None)
        return signals
```

Restart the backend (or run with `--reload`), and `my_custom_strategy` automatically appears in `/api/strategies` and the web UI selector.

---

## Running Tests

From `simulator/`:

```powershell
.\.venv\Scripts\python.exe -m pytest -v
```

Test modules in [`simulator/tests/`](simulator/tests/) cover market data normalization (`test_market_data.py`), SQLite TTL caching (`test_cache.py`), causal indicators & incremental tracking (`test_indicators.py`), event-driven vs. vectorized backtesting & risk stops (`test_backtester.py`), performance metrics (`test_metrics.py`), presets, custom rules & plugin discovery (`test_strategies.py`), REST APIs (`test_api_data.py`, `test_api_strategies.py`), WebSocket replay & built SPA serving (`test_ws_replay.py`), and exports/CLI launcher (`test_launcher_and_export.py`).

For detailed phase-by-phase notes, see [`simulator/README.md`](simulator/README.md).
