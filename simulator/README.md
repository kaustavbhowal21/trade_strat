# Quant Trading Simulator & Backtesting Platform

A localhost interactive trading simulator, real-time indicator visualizer, and dual-engine backtesting platform powered by `yfinance`, FastAPI, and TradingView Lightweight Charts.

---

## Roadmap & Progress

- [x] **Phase 1 — Foundation & `yfinance` Data Service**
  - Isolated `simulator/` project structure, `pyproject.toml`, and local `.venv`
  - `yfinance` market data service with MultiIndex normalization, timezone-safe exchange date handling, warm-up bar preloading, and Yahoo Finance interval lookback guardrails
  - Persistent SQLite OHLCV & ticker metadata cache (`data/market_cache.sqlite3`) with live vs. historical TTLs and window coalescing
  - FastAPI REST endpoints (`/api/health`, `/api/data/intervals`, `/api/data/ohlcv`, `/api/data/ticker/{symbol}`, `/api/data/cache`)
  - Automated unit and FastAPI integration test suite (`pytest`)
- [x] **Phase 2 — Indicators & Core Backtesting Engines**
  - Strictly causal technical indicator library (`sma`, `ema`, `wma`, `bollinger`, `vwap`, `supertrend`, `rsi`, `macd`, `atr`, `stochastic`, `roc`, `volume_sma`) + bar-by-bar `IncrementalIndicatorTracker`
  - Stateful `EventDrivenBacktester` & `EventDrivenSimulationSession` (next-bar open execution, slippage, bps/fixed commissions, long/short & reversals, intra-bar SL/TP/trailing stop with gap-through protection, and 4 position sizing modes)
  - Fast `VectorizedBacktester` matching `EventDrivenBacktester` equity curves for full-equity sweeps
  - Comprehensive `compute_performance_metrics` engine (Total Return, CAGR, Alpha/Beta vs. Buy & Hold, Sharpe, Sortino, Calmar, Omega, VaR/CVaR, Max Drawdown & Duration, Trade Stats, and Monthly Compounded Returns)
- [x] **Phase 3 — Strategy Presets & Rule Builder**
  - Unified `BaseStrategy` contract with parameter schema introspection (`strategies/base.py`)
  - 5 built-in strategies (`ma_crossover`, `rsi_mean_reversion`, `bollinger_bands`, `macd_momentum`, `supertrend_trend`) + automatic discovery of user `.py` strategy plugins dropped in `strategies/`
  - Declarative `CustomRuleStrategy` JSON DSL (`custom_rules`) supporting `gt`, `gte`, `lt`, `lte`, `cross_above`, `cross_below`, and `AND`/`OR` rule groups across prices, indicators, and constants
  - Full FastAPI orchestration endpoints: `/api/indicators`, `/api/indicators/compute`, `/api/strategies`, `/api/backtest/run`, `/api/backtest/compare`, and `/api/backtest/sweep`
- [x] **Phase 4 — Localhost Web UI & WebSocket Real-Time Replay Visualizer**
  - WebSocket live simulation stream (`WS /ws/simulate`) supporting `start`, `play`, `pause`, `step`, `speed`, `seek`, and `stop` actions with live running metrics and open-position updates
  - React + TypeScript + Vite SPA (`frontend/`) built into `frontend/dist/` and served directly by FastAPI at `http://127.0.0.1:8000/`
  - TradingView Lightweight Charts v5 multi-pane visualizer: candlesticks, volume, indicator overlays, synchronized oscillator sub-panes (RSI, MACD, ATR, Stochastic), Buy/Sell/SL/TP chart markers, and click-to-zoom Trade Ledger
  - Strategy Studio sidebar supporting preset parameters, interactive Custom Rule Builder, extra chart indicators, and risk/execution settings
- [x] **Phase 5 — Analytics Dashboard & Strategy Comparison**
  - Extended KPI evaluation cards (Alpha/Beta, 95% VaR/CVaR, Omega Ratio, Best/Worst Trade, Win/Loss Streaks) paired with a calendar **Monthly Returns Heatmap** (`MonthlyHeatmap.tsx`)
  - **Side-by-Side Strategy Comparison** (`ComparePanel.tsx`) overlaying up to 6 equity curves + Buy & Hold benchmark and comparing risk/return KPIs over an identical market window
  - **Parameter Sweep Workbench** (`SweepPanel.tsx`) featuring 1D/2D grid sweeps, an interactive parameter stability heatmap (click any cell to load & backtest), and a sortable ranked leaderboard
- [x] **Phase 6 — Single-Command Launcher & Export Polish**
  - Single-command launcher (`run.py` + `start.ps1`) supporting `--host`, `--port`, `--reload`, `--build`, and automatic browser open once ready (`--no-browser` to disable)
  - Server-side `POST /api/backtest/export` (`csv` / `json` attachments via `services/exporter.py`) and instant in-browser CSV Trade Ledger & JSON Report downloads
  - Full Engine & Risk controls exposed in the UI (`Position Sizing`, `Size Value`, `Trailing Stop %`, `Execution Timing`, `Allow Fractional Shares`), ticker autocomplete `<datalist>` + **Verify Ticker** metadata check, and cache refresh/clear actions

---

## Project Structure

```text
simulator/
├── README.md
├── pyproject.toml
├── requirements.txt
├── run.py                       # Single-command launcher (starts FastAPI + opens browser)
├── start.ps1                    # Windows PowerShell convenience launcher
├── backend/
│   ├── main.py                  # FastAPI app entrypoint, SPA serving & router wiring
│   ├── config.py                # Runtime configuration (SIMULATOR_* env vars)
│   ├── api/
│   │   ├── data_routes.py       # Phase 1 market data & cache endpoints
│   │   ├── indicator_routes.py  # Phase 3 indicator catalog & compute endpoints
│   │   ├── strategy_routes.py   # Phase 3 strategy discovery endpoints
│   │   ├── backtest_routes.py   # Phase 3 backtest run, compare & sweep endpoints
│   │   └── ws_routes.py         # Phase 4 WebSocket live simulation replay endpoint
│   ├── models/
│   │   ├── market_data.py       # Pydantic schemas for OHLCV & cache
│   │   ├── backtest.py          # Pydantic schemas for indicators, config, trades & metrics
│   │   ├── strategy.py          # Pydantic schemas for strategies, custom rule DSL & sweeps
│   │   └── replay.py            # Pydantic schemas for WebSocket replay frames
│   └── services/
│       ├── cache.py             # SQLite WAL cache for bars, windows & ticker info
│       ├── market_data.py       # yfinance loader, validator & normalizer
│       ├── indicators.py        # Causal technical indicators + IncrementalIndicatorTracker
│       ├── backtester.py        # Event-driven & vectorized backtesting engines
│       ├── metrics.py           # Return, risk, drawdown, and trade analytics
│       ├── strategy_runner.py   # StrategyRegistry & backtest/compare/sweep orchestrator
│       └── exporter.py          # RFC-4180 CSV & JSON report export helpers
├── strategies/
│   ├── base.py                  # BaseStrategy interface (drop custom .py plugins here)
│   ├── presets.py               # 5 built-in strategy presets
│   └── rule_engine.py           # Custom JSON Rule Builder DSL evaluator
├── frontend/
│   ├── package.json             # React + TypeScript + Vite + Lightweight Charts v5
│   ├── src/
│   │   ├── App.tsx              # Main simulator workspace, replay player & accessible tabs
│   │   ├── api.ts               # Typed REST + WebSocket helpers
│   │   ├── styles.css           # Light/dark adaptive design tokens & responsive layout
│   │   ├── utils/export.ts      # Client-side CSV & JSON report download utilities
│   │   └── components/          # TradingChart, EquityChart, RuleBuilder, TradeTable, MetricsPanel, MonthlyHeatmap, ComparePanel, SweepPanel
│   └── dist/                    # Built static SPA served by FastAPI
├── data/                        # Local SQLite cache (gitignored)
└── tests/                       # Unit, REST API, WebSocket, and launcher tests (38 tests)
```

---

## Setup & Running Locally

### 1. Create / Activate Virtual Environment

From the `simulator/` directory:

```powershell
uv venv .venv --python 3.14
uv pip install --python .venv\Scripts\python.exe -r requirements.txt
```

### 2. Start the Simulator (Single Command)

From the `simulator/` directory:

```powershell
.\.venv\Scripts\python.exe run.py
```

Or on Windows PowerShell:

```powershell
.\start.ps1
```

Useful launcher flags:
- `--no-browser` — start server without auto-opening a browser tab
- `--port 8080` — bind to a custom port
- `--build` — rebuild `frontend/dist` with Vite before serving
- `--reload` — enable Uvicorn hot-reload during backend development

Available browser URLs:
- **Trading Simulator Web App:** `http://127.0.0.1:8000/`
- **Interactive API Webpage (Swagger UI):** `http://127.0.0.1:8000/docs`
- **Alternative API Docs (ReDoc):** `http://127.0.0.1:8000/redoc`
- **Health Check JSON:** `http://127.0.0.1:8000/api/health`
- **Live Replay WebSocket:** `ws://127.0.0.1:8000/ws/simulate`

### 3. Run Tests

From the `simulator/` directory:

```powershell
.\.venv\Scripts\python.exe -m pytest -v
```

---

## Phase 1 API Reference

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/api/health` | Service health and active build phase |
| `GET` | `/api/data/intervals` | Supported timeframes (`1m`–`3mo`) and Yahoo Finance lookback limits |
| `GET` | `/api/data/ohlcv` | Fetch normalized OHLCV bars (`symbol`, `interval`, `start`, `end`, `adjusted`, `warmup_bars`, `refresh`) |
| `GET` | `/api/data/ticker/{symbol}` | Validate ticker and retrieve instrument metadata & reference price |
| `GET` | `/api/data/cache` | Inspect cached series counts, bar counts, and date spans |
| `DELETE` | `/api/data/cache` | Clear all cached data or filter by `?symbol=...` |

### Example Request

```text
GET http://127.0.0.1:8000/api/data/ohlcv?symbol=AAPL&interval=1d&start=2024-01-01&end=2024-12-31&warmup_bars=50
```

---

## Phase 3 API Reference

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/api/indicators` | List all 12 technical indicators and parameter schemas |
| `POST` | `/api/indicators/compute` | Fetch OHLCV bars and compute requested indicators |
| `GET` | `/api/strategies` | List built-in presets, custom plugins, and `custom_rules` metadata |
| `GET` | `/api/strategies/{strategy_id}` | Inspect a single strategy's parameter schema |
| `POST` | `/api/backtest/run` | Run a preset, plugin, or `custom_rules` backtest with auto-warmup |
| `POST` | `/api/backtest/compare` | Compare up to 6 strategies side-by-side over a shared period |
| `POST` | `/api/backtest/sweep` | Parameter grid search ranked by Sharpe, Return, Sortino, Calmar, or Net Profit |
| `POST` | `/api/backtest/export` | Export backtest trades as `text/csv` or full report as `application/json` |

---

## Phase 1 Design Highlights

- **Inclusive End Dates**: Unlike raw `yfinance` (which treats `end` as exclusive), `YYYY-MM-DD` end dates are queried inclusively through `23:59:59 UTC`.
- **Non-UTC Exchange Date Preservation**: Daily/weekly/monthly bars preserve the exchange's local calendar date (preventing `+05:30` / Asian markets from shifting one day backward when normalized to UTC).
- **Warm-Up Preloading**: Setting `warmup_bars=N` prepends up to `N` historical bars before `start` so moving averages and oscillators are ready on day 1 of a backtest.
- **Smart Cache TTLs**: Recent windows (within 24h of now) expire after 15 minutes (`SIMULATOR_LIVE_CACHE_TTL_SECONDS=900`), while settled historical ranges remain cached for 7 days unless `refresh=true`.

---

## Phase 2 Engine Highlights

- **Zero Look-Ahead Guarantee**: Every indicator (`sma`, `ema`, `wma`, `bollinger`, `vwap`, `supertrend`, `rsi`, `macd`, `atr`, `stochastic`, `roc`, `volume_sma`) is strictly causal—prefix truncation never alters prior bar outputs, and `EventDrivenBacktester` executes bar $t$ close signals on bar $t+1$ open by default (`execution_timing="next_open"`).
- **Realistic Execution & Risk Controls**: Supports `percent_equity`, `fixed_cash`, `fixed_shares`, and `atr_risk` position sizing, bps + fixed commissions, adverse fill slippage, short-selling & position reversals, and intra-bar Stop-Loss / Take-Profit / Trailing Stop exits (including gap-through fill pricing and re-entry blocking until the signal clears).
- **Vectorized + Event-Driven Parity**: `VectorizedBacktester` tracks exact entry/exit fill pricing, slippage, and commissions so fast parameter sweeps match `EventDrivenBacktester` equity curves when intra-bar stops are disabled.
- **Full Evaluation Metrics**: Computes Total Return, CAGR, Benchmark Buy & Hold comparison, Alpha/Beta, Annualized Volatility, Sharpe, Sortino, Calmar, Omega, 95% VaR/CVaR, Max Drawdown & Duration, Trade Win Rate / Profit Factor / Expectancy / Streaks, Exposure %, and Monthly Compounded Returns.
