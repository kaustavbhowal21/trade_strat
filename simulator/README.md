# Quant Trading Simulator & Backtesting Platform

A localhost interactive trading simulator, **Manual Paper Trading** terminal, real-time TradingView indicator visualizer (**65 indicators**), and dual-engine backtesting platform (**28 built-in strategies + Custom Rule Builder + Python plugins**) powered by `yfinance`, FastAPI, SQLite WAL caching, React 19, TypeScript, and TradingView Lightweight Charts v5.

---

## Implemented Features & Capabilities

- **Phase 1 — `yfinance` Market Data Service & Smart Cache**
  - Supports intraday and higher timeframes (`1m`, `2m`, `5m`, `15m`, `30m`, `90m`, `1h`, `1d`, `5d`, `1wk`, `1mo`, `3mo`) with built-in Yahoo Finance lookback guardrails.
  - MultiIndex normalization, inclusive `YYYY-MM-DD` end dates (`23:59:59 UTC`), exchange calendar date preservation on multi-day bars, ISO-8601 datetime support, and automatic `warmup_bars` preloading.
  - Persistent SQLite WAL cache (`data/market_cache.sqlite3`) with live (15m) vs. settled historical (7d) TTLs and window coalescing.
  - **Global Ticker Explorer & On-Demand Dataset Downloader:** Search any Yahoo Finance ticker worldwide (`/api/data/search`), inspect local cache coverage (`/api/data/dataset-status`), download datasets on demand (`/api/data/download`), verify metadata (`/api/data/ticker/{symbol}`), or clear per-symbol/all cache (`DELETE /api/data/cache`).

- **Phase 2 — 65 Causal Technical Indicators & Dual Backtesting Engines**
  - **65 Strictly Causal Technical Indicators** (`services/indicators.py`) across `trend`, `momentum`, `volatility`, and `volume` categories, supporting both batch computation and bar-by-bar `IncrementalIndicatorTracker` updates.
  - **`EventDrivenBacktester` & `EventDrivenSimulationSession`:** Chronological bar-by-bar simulation with `next_open` (zero look-ahead) or `same_close` execution, bps + fixed commissions, adverse slippage, short-selling & reversals, 4 position sizing modes (`percent_equity`, `fixed_cash`, `fixed_shares`, `atr_risk`), fractional/whole-share control, and intra-bar Stop-Loss / Take-Profit / Trailing Stop exits (with gap-through protection).
  - **`VectorizedBacktester`:** Fast NumPy evaluator matching `EventDrivenBacktester` equity curves for full-equity parameter sweeps.
  - **Comprehensive Performance Engine (`compute_performance_metrics`):** Total Return, CAGR, Buy & Hold Benchmark, Excess Return, Alpha/Beta, Annualized Volatility, Sharpe, Sortino, Calmar, Omega, 95% VaR/CVaR, Max & Avg Drawdown + Duration, Trade Win Rate / Profit Factor / Expectancy / Best & Worst Trade / Streaks, Exposure %, Fees & Slippage, and Calendar Monthly Compounded Returns.

- **Phase 3 — 28 Built-In TradingView Strategies, Custom Rule Builder & Plugins**
  - **28 Built-In Strategy Presets** (`strategies/presets.py`) covering trend, momentum, mean reversion, and volatility/breakout systems (listed in full below), plus `BaseStrategy` parameter schema validation.
  - **Custom Rule Builder (`custom_rules`):** Interactive visual DSL (`RuleBuilder.tsx` / `strategies/rule_engine.py`) supporting `all` (`AND`) / `any` (`OR`) groups, `gt`, `gte`, `lt`, `lte`, `cross_above`, and `cross_below` across price fields, indicator outputs, and constants.
  - **Python Plugin Auto-Discovery:** Drop any `.py` file subclassing `BaseStrategy` into `strategies/` to register it automatically on startup.

- **Phase 4 & 5 — Web UI, Multi-Pane Charting, Analytics & Live Strategy Replay**
  - **TradingView Lightweight Charts v5 Visualizer (`TradingChart.tsx`):** Candlesticks, volume histogram, unlimited overlay & sub-pane indicators (histograms, dashed bands, Parabolic SAR dots, step-line pivot levels, reference levels), Buy/Sell/SL/TP/Manual execution markers, and click-to-zoom Trade Ledger & Execution Blotter.
  - **TradingView Indicator Browser (`IndicatorBrowserDialog.tsx`):** Search and filter all 65 indicators by category or pane, customize parameters, and plot directly onto the live chart.
  - **Live Strategy Replay (`WS /ws/simulate`):** Stream bar-by-bar strategy execution with `play`, `pause`, `step`, `speed`, `seek`, and `stop`.
  - **Analytics Dashboard:** Performance KPIs + **Monthly Returns Heatmap** (`MonthlyHeatmap.tsx`), **Equity & Underwater Drawdown Chart** (`EquityChart.tsx`), **Trade Ledger** (`TradeTable.tsx`), **Side-by-Side Strategy Comparison** (`ComparePanel.tsx`, up to 6 runs + Buy & Hold), and **Parameter Sweep Workbench** (`SweepPanel.tsx` with 2D heatmap & ranked leaderboard).

- **Phase 6 — Launcher, Exports & UI Polish**
  - Single-command launcher (`run.py` + `start.ps1`) with `--host`, `--port`, `--reload`, `--build`, and `--no-browser` flags.
  - Server-side (`POST /api/backtest/export`) and in-browser CSV Trade Ledger & JSON Report downloads (`utils/export.ts`).
  - Adaptive Light / Dark / System theme switcher.

- **Phase 7 — Interactive Manual Paper Trading Mode (`WS /ws/manual-trade`)**
  - **Historical Date-Time Replay:** Start from any past date & time (`datetime-local` converted to UTC ISO-8601) up to the current date/time (or a custom end date/time) under a **fixed initial portfolio** locked at session start.
  - **Variable Market-Time Speeds (`ManualControlBar.tsx`):** Stream candles live at `15 min/sec`, `1 hour/sec`, `4 hours/sec`, `12 hours/sec`, `1 day/sec`, `3 days/sec`, or `1 week/sec`, with `Play`/`Pause`, `+1 Candle` stepping, `Skip Closed-Market Gaps` toggle, and 10 Hz frame batching for high-speed intraday streams.
  - **Manual Order Ticket & Strict Validation (`ManualOrderTicket.tsx` + `ManualTradingSession`):** Buy and Sell in user-specified share/unit volumes (with quick `25%`, `50%`, `Max`, `50% Pos`, `Close All` presets) and instant client + server validation error boxes (`role="alert"`) for non-positive/non-numeric volumes, disabled fractional shares, insufficient cash, overselling held shares, or shorting when disabled.
  - **Live Side-Panel Portfolio & Metrics (`ManualLiveSidebarPanel.tsx`):** Real-time updates on every candle tick and manual fill for Portfolio Equity, Cash Balance, Stock Holding Value, Avg Entry Price, Unrealized & Realized PnL, and all risk/return/trade performance metrics.
  - **Anytime Stop & End-of-Session Evaluation (`ManualEndSummaryModal.tsx`):** Stop at any candle (with optional `Liquidate on Stop`) or run to completion to inspect a full evaluation dialog with `MetricsPanel`, `MonthlyHeatmap`, `EquityChart`, `TradeTable`, `ManualExecutionsTable`, and CSV/JSON exports.

---

## Supported Technical Indicators (65 Total)

| Category | Pane | Indicators (`id`) |
| :--- | :--- | :--- |
| **Trend (18)** | `overlay` | `sma`, `ema`, `wma`, `dema`, `tema`, `hma`, `rma`, `vwma`, `alma`, `kama`, `mcginley`, `linreg`, `ma_ribbon`, `supertrend`, `sar`, `ichimoku`, `alligator`, `pivot_points` |
| **Volatility (11)** | `overlay` / `subpane` | Overlays: `bollinger`, `donchian`, `keltner`, `envelopes` • Sub-panes: `atr`, `natr`, `hv`, `bb_pct_b`, `bb_width`, `choppiness`, `mass_index` |
| **Momentum (23)** | `subpane` | `rsi`, `macd`, `stochastic`, `stoch_rsi`, `roc`, `momentum`, `adx`, `aroon`, `awesome`, `cci`, `cmo`, `coppock`, `dpo`, `fisher`, `kst`, `ppo`, `trix`, `tsi`, `ultimate`, `vortex`, `williams_r`, `rvi`, `bop` |
| **Volume (13)** | `overlay` / `subpane` | Overlay: `vwap` • Sub-panes: `volume_sma`, `obv`, `adl`, `cmf`, `mfi`, `chaikin_osc`, `elder_force`, `eom`, `klinger`, `pvt`, `vwmacd`, `nvi_pvi` |

---

## Built-In TradingView Strategies (28 Presets + Custom Rules)

- **Trend:** `ma_crossover`, `supertrend_trend`, `adx_di`, `aroon_trend`, `ichimoku_cloud`, `parabolic_sar`, `vortex_strategy`, `vwap_reversion`
- **Momentum:** `macd_momentum`, `awesome_oscillator`, `bar_up_dn`, `cmf_strategy`, `consecutive_up_down`, `momentum_strategy`, `outside_bar`, `roc_strategy`, `technical_ratings`
- **Mean Reversion:** `rsi_mean_reversion`, `cci_strategy`, `mfi_strategy`, `pivot_extension`, `stochastic_slow`, `stoch_rsi_strategy`, `williams_r_strategy`
- **Volatility & Breakout:** `bollinger_bands`, `channel_breakout`, `in_bar_breakout`, `keltner_channels`
- **Custom:** `custom_rules` (visual JSON rule builder) + any `.py` plugin subclassing `BaseStrategy` in `strategies/`

---

## Project Structure

```text
simulator/
├── README.md
├── pyproject.toml
├── requirements.txt
├── run.py                                  # Single-command launcher (starts FastAPI + opens browser)
├── start.ps1                               # Windows PowerShell convenience launcher
├── backend/
│   ├── main.py                             # FastAPI entrypoint, SPA static serving & router wiring
│   ├── config.py                           # Runtime configuration (SIMULATOR_* env vars)
│   ├── api/
│   │   ├── data_routes.py                  # Market data, ticker search, download & cache endpoints
│   │   ├── indicator_routes.py             # 65-indicator catalog & compute endpoints
│   │   ├── strategy_routes.py              # Strategy catalog & schema endpoints
│   │   ├── backtest_routes.py              # Backtest run, compare, sweep & export endpoints
│   │   ├── ws_routes.py                    # WebSocket live automated strategy replay (/ws/simulate)
│   │   └── ws_manual_routes.py             # WebSocket interactive manual trading (/ws/manual-trade)
│   ├── models/
│   │   ├── market_data.py                  # OHLCV, search, dataset status & download schemas
│   │   ├── backtest.py                     # Indicator, config, trade & performance metric schemas
│   │   ├── strategy.py                     # Strategy, custom rule DSL & sweep schemas
│   │   ├── replay.py                       # Strategy replay WebSocket message schemas
│   │   └── manual_trade.py                 # Manual trading session, order & evaluation schemas
│   └── services/
│       ├── cache.py                        # SQLite WAL cache for bars, windows & ticker metadata
│       ├── market_data.py                  # yfinance fetcher, search, validator & normalizer
│       ├── indicators.py                   # 65 causal indicators + IncrementalIndicatorTracker
│       ├── backtester.py                   # Event-driven & vectorized backtesting engines
│       ├── manual_trader.py                # Stateful ManualTradingSession & order validation
│       ├── metrics.py                      # Return, risk, drawdown & trade analytics
│       ├── strategy_runner.py              # StrategyRegistry & backtest/compare/sweep orchestrator
│       └── exporter.py                     # RFC-4180 CSV & JSON report export helpers
├── strategies/
│   ├── base.py                             # BaseStrategy interface (drop custom .py plugins here)
│   ├── presets.py                          # 28 built-in TradingView strategy presets
│   └── rule_engine.py                      # Custom JSON Rule Builder DSL evaluator
├── frontend/
│   ├── package.json                        # React 19 + TypeScript + Vite + Lightweight Charts v5
│   ├── src/
│   │   ├── App.tsx                         # Dual-workspace app (Strategy Backtest & Manual Trading)
│   │   ├── api.ts                          # Typed REST & WebSocket clients
│   │   ├── types.ts                        # Shared TypeScript domain & WS schemas
│   │   ├── styles.css                      # Light/dark adaptive design tokens & responsive layout
│   │   ├── utils/export.ts                 # Client-side CSV & JSON report download utilities
│   │   └── components/
│   │       ├── TradingChart.tsx            # Multi-pane candlestick, indicator & marker chart
│   │       ├── EquityChart.tsx             # Equity vs. Buy & Hold + Underwater Drawdown chart
│   │       ├── MetricsPanel.tsx            # KPI cards + MonthlyHeatmap container
│   │       ├── MonthlyHeatmap.tsx          # Calendar monthly returns heatmap
│   │       ├── TradeTable.tsx              # Click-to-zoom Trade Ledger
│   │       ├── ComparePanel.tsx            # Side-by-side strategy comparison (up to 6 runs)
│   │       ├── SweepPanel.tsx              # 1D/2D parameter grid sweep & stability heatmap
│   │       ├── RuleBuilder.tsx             # Visual JSON Custom Rule Builder
│   │       ├── TickerExplorerDialog.tsx    # Global yfinance ticker search & local cache manager
│   │       ├── IndicatorBrowserDialog.tsx  # 65-indicator searchable TradingView catalog dialog
│   │       ├── ManualSessionSetup.tsx      # Manual session config (ticker, past datetime, fixed capital)
│   │       ├── ManualOrderTicket.tsx       # Buy/Sell volume ticket & inline illegal-order error box
│   │       ├── ManualLiveSidebarPanel.tsx  # Live side-panel portfolio & performance metrics
│   │       ├── ManualControlBar.tsx        # Speed presets (15m/s–1wk/s), play/pause, step & Stop
│   │       ├── ManualExecutionsTable.tsx   # Individual manual fill blotter
│   │       ├── ManualEndSummaryModal.tsx   # End-of-session evaluation dialog
│   │       └── ErrorBoundary.tsx           # React render error boundary
│   └── dist/                               # Built static SPA served by FastAPI
├── data/                                   # Local SQLite cache (gitignored)
└── tests/                                  # Pytest suite (45 tests across 10 test modules)
```

---

## Setup & Running Locally

### 1. Create / Activate Virtual Environment

From the `simulator/` directory:

```powershell
uv venv .venv --python 3.14
uv pip install --python .venv\Scripts\python.exe -r requirements.txt
```

### 2. Build the Frontend (First Clone or After UI Changes)

```powershell
cd frontend
npm install
npm run build
cd ..
```

### 3. Start the Simulator (Single Command)

From the `simulator/` directory:

```powershell
.\.venv\Scripts\python.exe run.py
```

Or on Windows PowerShell:

```powershell
.\start.ps1
```

Launcher flags:
- `--no-browser` — start server without auto-opening a browser tab
- `--port 8080` — bind to a custom port (default `8000`)
- `--build` — rebuild `frontend/dist` with Vite before serving
- `--reload` — enable Uvicorn hot-reload during backend development

Available URLs:
- **Trading Simulator Web App:** `http://127.0.0.1:8000/`
- **Interactive API Docs (Swagger UI):** `http://127.0.0.1:8000/docs`
- **Alternative API Docs (ReDoc):** `http://127.0.0.1:8000/redoc`
- **Health Check JSON:** `http://127.0.0.1:8000/api/health`
- **Live Strategy Replay WebSocket:** `ws://127.0.0.1:8000/ws/simulate`
- **Manual Paper Trading WebSocket:** `ws://127.0.0.1:8000/ws/manual-trade`

### 4. Run Tests

From the `simulator/` directory:

```powershell
.\.venv\Scripts\python.exe -m pytest -v
```

---

## REST & WebSocket API Reference

| Method / Protocol | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/api/health` | Service health and version status |
| `GET` | `/api/data/intervals` | Supported timeframes (`1m`–`3mo`) and Yahoo Finance lookback limits |
| `GET` | `/api/data/ohlcv` | Fetch normalized OHLCV bars (`symbol`, `interval`, `start`, `end`, `adjusted`, `warmup_bars`, `refresh`) |
| `GET` | `/api/data/search` | Search Yahoo Finance tickers globally and annotate local cache state |
| `GET` | `/api/data/dataset-status` | Check local SQLite cache coverage for a ticker/window without hitting network |
| `POST` | `/api/data/download` | Explicitly download OHLCV dataset & metadata from `yfinance` into local cache |
| `GET` | `/api/data/ticker/{symbol}` | Validate ticker and retrieve instrument metadata & reference price |
| `GET` | `/api/data/cache` | Inspect cached series counts, bar counts, and date spans |
| `DELETE` | `/api/data/cache` | Clear all cached data or filter by `?symbol=...` |
| `GET` | `/api/indicators` | List all 65 technical indicators and parameter schemas |
| `POST` | `/api/indicators/compute` | Fetch OHLCV bars and compute requested indicators |
| `GET` | `/api/strategies` | List 28 built-in presets, discovered plugins, and `custom_rules` metadata |
| `GET` | `/api/strategies/{strategy_id}` | Inspect a single strategy's parameter schema |
| `POST` | `/api/backtest/run` | Run a preset, plugin, or `custom_rules` backtest with auto-warmup |
| `POST` | `/api/backtest/compare` | Compare up to 6 strategies side-by-side over a shared period |
| `POST` | `/api/backtest/sweep` | Parameter grid search ranked by Sharpe, Return, Sortino, Calmar, or Net Profit |
| `POST` | `/api/backtest/export` | Export backtest trades as `text/csv` or full report as `application/json` |
| `WS` | `/ws/simulate` | Automated strategy live replay (`start`, `play`, `pause`, `step`, `speed`, `seek`, `stop`) |
| `WS` | `/ws/manual-trade` | Manual paper trading (`start`, `play`, `pause`, `step`, `set_speed`, `buy`, `sell`, `close_position`, `update_indicators`, `stop`) |
