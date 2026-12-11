# trade_strat — Algorithmic Trading, Manual Paper Trading & Backtesting Platform

A quantitative trading strategy research repository featuring an interactive, localhost **Quant Trading Simulator, Manual Paper Trading Terminal & Backtesting Platform** ([`simulator/`](simulator/README.md)) powered by **FastAPI**, **`yfinance`**, **SQLite WAL caching**, **React 19 + TypeScript + Vite**, and **TradingView Lightweight Charts v5**.

---

## Highlights

- **Global Ticker Discovery, On-Demand Download & Smart SQLite Cache (`yfinance`)**
  - Search all Yahoo Finance instruments globally (`/api/data/search` & `TickerExplorerDialog`), inspect local cache status (`/api/data/dataset-status`), and download datasets on demand (`/api/data/download`).
  - Supports intraday and higher timeframes (`1m`, `2m`, `5m`, `15m`, `30m`, `90m`, `1h`, `1d`, `5d`, `1wk`, `1mo`, `3mo`) with Yahoo Finance lookback guardrails, inclusive `YYYY-MM-DD` end dates, ISO-8601 datetime bounds, exchange date preservation, and `warmup_bars` preloading.
  - Coalesces cached windows in `simulator/data/market_cache.sqlite3` with separate TTLs for live (15m) vs. settled historical (7d) series.

- **65 Strictly Causal Technical Indicators**
  - Full TradingView-aligned indicator catalog (`simulator/backend/services/indicators.py`) spanning **Trend** (`sma`, `ema`, `wma`, `dema`, `tema`, `hma`, `rma`, `vwma`, `alma`, `kama`, `mcginley`, `linreg`, `ma_ribbon`, `supertrend`, `sar`, `ichimoku`, `alligator`, `pivot_points`), **Volatility** (`bollinger`, `donchian`, `keltner`, `envelopes`, `atr`, `natr`, `hv`, `bb_pct_b`, `bb_width`, `choppiness`, `mass_index`), **Momentum** (`rsi`, `macd`, `stochastic`, `stoch_rsi`, `roc`, `momentum`, `adx`, `aroon`, `awesome`, `cci`, `cmo`, `coppock`, `dpo`, `fisher`, `kst`, `ppo`, `trix`, `tsi`, `ultimate`, `vortex`, `williams_r`, `rvi`, `bop`), and **Volume** (`vwap`, `volume_sma`, `obv`, `adl`, `cmf`, `mfi`, `chaikin_osc`, `elder_force`, `eom`, `klinger`, `pvt`, `vwmacd`, `nvi_pvi`).
  - Searchable **Indicator Browser** (`IndicatorBrowserDialog.tsx`) to configure and plot overlays and oscillator sub-panes directly onto the chart, with zero look-ahead bias (`IncrementalIndicatorTracker`).

- **Dual Backtesting Engines, 28 TradingView Strategies & Custom Rule Builder**
  - **`EventDrivenBacktester` & `EventDrivenSimulationSession`:** Causal execution (`next_open` or `same_close`), bps + fixed commissions, slippage, short-selling & reversals, 4 position sizing modes (`percent_equity`, `fixed_cash`, `fixed_shares`, `atr_risk`), fractional/whole shares, and intra-bar Stop-Loss, Take-Profit, and Trailing Stop exits.
  - **`VectorizedBacktester`:** High-speed NumPy evaluator aligned with event-driven fills for rapid parameter sweeps.
  - **28 Built-in Strategy Presets:** `ma_crossover`, `rsi_mean_reversion`, `bollinger_bands`, `macd_momentum`, `supertrend_trend`, `adx_di`, `aroon_trend`, `awesome_oscillator`, `bar_up_dn`, `channel_breakout`, `cci_strategy`, `cmf_strategy`, `consecutive_up_down`, `ichimoku_cloud`, `in_bar_breakout`, `keltner_channels`, `momentum_strategy`, `mfi_strategy`, `outside_bar`, `parabolic_sar`, `pivot_extension`, `roc_strategy`, `stochastic_slow`, `stoch_rsi_strategy`, `technical_ratings`, `vortex_strategy`, `williams_r_strategy`, and `vwap_reversion`.
  - **Custom Rule Builder (`custom_rules`) & Python Plugins:** Visual JSON DSL (`AND`/`OR`, `gt`/`gte`/`lt`/`lte`/`cross_above`/`cross_below`) plus automatic discovery of `.py` `BaseStrategy` plugins placed in `simulator/strategies/`.

- **Interactive Manual Paper Trading Mode (`WS /ws/manual-trade`)**
  - Start from any **past date and time** up to the current date/time (or custom end datetime) under a **fixed initial portfolio**.
  - **Buy & Sell in Volumes** via manual buttons, volume input box, and quick sizing presets (`25%`, `50%`, `Max`, `Close All`), with instant **validation error boxes** on illegal/invalid orders (non-positive qty, disabled fractional shares, insufficient cash, overselling held shares, or shorting when disabled).
  - **Variable Market-Time Speeds:** Watch candlesticks and indicators stream live at `15 min/sec`, `1 hour/sec`, `4 hours/sec`, `12 hours/sec`, `1 day/sec`, `3 days/sec`, or `1 week/sec` with `Play`/`Pause`, `+1 Candle`, and `Skip Closed-Market Gaps`.
  - **Live Side-Panel Portfolio & Metrics:** Real-time portfolio equity, cash, stock position value, unrealized/realized PnL, and full performance metrics updating on every candle and manual order.
  - **Stop Anytime & End-of-Session Evaluation:** Click **Stop Session** at any candle (with optional `Liquidate on Stop`) or run to the end date to open a detailed evaluation report (`MetricsPanel`, `MonthlyHeatmap`, `EquityChart`, `TradeTable`, `ManualExecutionsTable`, and CSV/JSON exports).

- **Localhost Analytics Studio & Live Strategy Replay (`WS /ws/simulate`)**
  - Interactive TradingView Lightweight Charts v5 workspace with candlesticks, volume, indicator overlays/sub-panes, and execution markers.
  - **Analytics Views:** *Performance & Heatmap*, *Equity & Drawdown*, *Trade Ledger*, *Order Executions* (Manual mode), *Strategy Comparison* (up to 6 strategies side-by-side), and *Parameter Sweep* (grid search heatmap & ranked leaderboard).
  - **Data Exports:** Client and server exports (`POST /api/backtest/export`) for CSV trade ledgers and full JSON reports.

---

## Repository Layout

```text
trade_strat/
├── README.md                        # Repository overview & quick-start guide
├── requirements.txt                 # Root research environment dependencies
├── data.xlsx                        # Sample root dataset spreadsheet
├── dataset/                         # Historical backtest & transaction spreadsheets (.xlsx)
└── simulator/                       # Full-stack localhost trading simulator
    ├── README.md                    # Detailed architecture, indicator/strategy lists & API docs
    ├── pyproject.toml               # Python package & pytest configuration (Python >= 3.11)
    ├── requirements.txt             # Backend runtime & test dependencies
    ├── run.py                       # Single-command CLI launcher (builds SPA / starts Uvicorn / opens browser)
    ├── start.ps1                    # Windows PowerShell convenience wrapper
    ├── backend/
    │   ├── main.py                  # FastAPI app wiring & built SPA static serving
    │   ├── config.py                # SIMULATOR_* environment settings
    │   ├── api/                     # REST routes (data, indicators, strategies, backtest) & WS (/ws/simulate, /ws/manual-trade)
    │   ├── models/                  # Pydantic schemas for OHLCV, strategies, sweeps, metrics, replay & manual trading
    │   └── services/                # yfinance fetcher, SQLite WAL cache, 65 indicators, backtester, manual_trader, metrics, exporter
    ├── strategies/
    │   ├── base.py                  # BaseStrategy interface & parameter validation
    │   ├── presets.py               # 28 built-in TradingView strategy presets
    │   └── rule_engine.py           # Declarative CustomRuleStrategy DSL evaluator
    ├── frontend/
    │   ├── package.json             # React 19 + TypeScript + Vite + Lightweight Charts v5
    │   └── src/
    │       ├── App.tsx              # Dual-workspace studio UI (Strategy Backtest & Manual Paper Trading)
    │       ├── api.ts               # Typed REST & WebSocket client
    │       ├── styles.css           # Light/dark adaptive theme & responsive layout
    │       └── components/          # TradingChart, EquityChart, RuleBuilder, MetricsPanel, MonthlyHeatmap, ComparePanel, SweepPanel, TradeTable, TickerExplorerDialog, IndicatorBrowserDialog, Manual* components
    └── tests/                       # Pytest suite (45 tests across 10 modules)
```

---

## Quick Start

### Prerequisites
- **Python `>= 3.11`** (with [`uv`](https://docs.astral.sh/uv/) or standard `venv` + `pip`)
- **Node.js & `npm`** (required once on a fresh clone to build `simulator/frontend/dist`, which is gitignored)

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
- **Live Strategy Replay WebSocket:** `ws://127.0.0.1:8000/ws/simulate`
- **Manual Paper Trading WebSocket:** `ws://127.0.0.1:8000/ws/manual-trade`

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
| `GET` | `/api/health` | Service status and version |
| `GET` | `/api/data/intervals` | Supported timeframes and Yahoo Finance lookback constraints |
| `GET` | `/api/data/ohlcv` | Fetch normalized OHLCV bars (`symbol`, `interval`, `start`, `end`, `adjusted`, `warmup_bars`, `refresh`) |
| `GET` | `/api/data/search` | Search Yahoo Finance tickers globally and annotate local cache state |
| `GET` | `/api/data/dataset-status` | Check local SQLite cache coverage without network calls |
| `POST` | `/api/data/download` | Explicitly download OHLCV dataset & metadata from `yfinance` into local cache |
| `GET` | `/api/data/ticker/{symbol}` | Validate ticker symbol and return exchange/currency/reference metadata |
| `GET` | `/api/data/cache` | Inspect cached symbol count, series count, and total cached bars |
| `DELETE` | `/api/data/cache` | Clear all cached data or filter by `?symbol=...` |
| `GET` | `/api/indicators` | List all 65 technical indicators and their parameter schemas |
| `POST` | `/api/indicators/compute` | Fetch OHLCV bars and compute requested indicators |
| `GET` | `/api/strategies` | List 28 built-in presets, discovered plugins, and `custom_rules` schema |
| `GET` | `/api/strategies/{strategy_id}` | Inspect a single strategy's parameter schema |
| `POST` | `/api/backtest/run` | Execute a single preset, plugin, or `custom_rules` backtest |
| `POST` | `/api/backtest/compare` | Compare up to 6 strategies side-by-side over an identical market window |
| `POST` | `/api/backtest/sweep` | Run a 1D/2D+ parameter grid search ranked by chosen KPI |
| `POST` | `/api/backtest/export` | Export completed trade log (`csv`) or full report (`json`) as a file download |
| `WS` | `/ws/simulate` | Interactive bar-by-bar strategy replay stream (`start`, `play`, `pause`, `step`, `speed`, `seek`, `stop`) |
| `WS` | `/ws/manual-trade` | Interactive manual paper trading stream (`start`, `play`, `pause`, `step`, `set_speed`, `buy`, `sell`, `close_position`, `update_indicators`, `stop`) |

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

Test modules in [`simulator/tests/`](simulator/tests/) cover market data normalization (`test_market_data.py`), SQLite TTL caching (`test_cache.py`), causal indicators & incremental tracking (`test_indicators.py`), event-driven vs. vectorized backtesting & risk stops (`test_backtester.py`), manual trading engine & validation (`test_manual_trader.py`), performance metrics (`test_metrics.py`), presets, custom rules & plugin discovery (`test_strategies.py`), REST APIs (`test_api_data.py`, `test_api_strategies.py`), WebSocket strategy replay & built SPA serving (`test_ws_replay.py`), WebSocket manual trading (`test_ws_manual_trade.py`), and exports/CLI launcher (`test_launcher_and_export.py`).

For detailed architecture and indicator/strategy references, see [`simulator/README.md`](simulator/README.md).
