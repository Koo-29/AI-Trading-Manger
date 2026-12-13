# AI Trading Manager (`v1.0`)

Full-stack **24-Hour Closed-Loop Multi-Agent Gold (`XAU/USD`) Trading Decision & Risk Workstation** built with **FastAPI**, **SQLAlchemy 2.0 Async**, **SQLite (`aiosqlite`) / PostgreSQL (`asyncpg`)**, **Alembic**, **Vite + React + Tailwind CSS**, and **Telegram Bot HTML Tap-to-Copy** alerts.

> **Mobile MT5 Execution Model**: Manual order entry and position management take place directly in mobile MT5 using Telegram HTML `<code>` Tap-to-Copy tickets (`Volume` → `Price` → `Stop Loss` → `TP1` → `TP2`) and `Copy MT5` setup snippets on `Today's Playbook`. There is intentionally no separate desktop order-entry tab.

## Core Architecture & Features (`v1.0` · `60aa1dd`)

1. **Dual-View Institutional Workstation (`frontend/`)**
   - **`Command` Mode (Default)**:
     - Single-row fixed [`HeaderBar`](frontend/src/components/HeaderBar.tsx) with live `XAU/USD` spot price, playbook status pill, high-contrast directional **Market Bias** pill (`▲ BULLISH BIAS` / `▼ BEARISH BIAS` / `◆ NEUTRAL`), `Risk Cap` / `Max Size (Lots)` / `ATR` readout, `Run Premarket`, and `Push Telegram`.
     - Collapsible, vertically resizable (`140px`–`360px`, persisted in `localStorage`) 6-node horizontal workflow canvas ([`HorizontalPipeline`](frontend/src/components/HorizontalPipeline.tsx)) & directional compact ribbon ([`CompactStatusBar`](frontend/src/components/CompactStatusBar.tsx) displaying `18-TF: BEAR/BULL (n/18)` and `News: BEAR/BULL`).
     - Right-side slide-over Node Inspector Drawer (`480px`, `max-width: 92vw`, `Escape` + `X` close, `[Matrix Table]` and `[Raw JSON]` tabs) keeping `Today's Playbook` unobstructed.
     - Dual-column `Today's Playbook · Gold` with regime bias subtitle (`Bias: Bearish (4H Below EMA52)` / `Bias: Bullish (4H Above EMA52)`), proportional 4-tier staggered `Visual Price Ladder`, `USD Calendar Guardrail` table, and `Copy MT5` scenario cards (`[A]`, `[B]`, `[C]`, `[+] Hedge`).
   - **`Analytics & Review` Mode**:
     - Top **Manager Performance Strip** ([`PerformanceStrip`](frontend/src/components/PerformanceStrip.tsx)) with 4 KPI cards (`Signal Win Rate %` semi-circular arc gauge, `Cumulative Net R`, `Avg Realized R:R`, `Guardrail Saves`) and hoverable SVG `Cumulative Net R Curve` (`[Live DB | Sample Preview]` toggle).
     - Full-screen **18-Timeframe Resonance Heatmap** (`15m`–`1w` across 4 tiers) plus **Daily Reviewer Lessons**, **Red Team Audit Trail**, and **24/7 Trigger Audit Feed** with `Show More (+N)` / `Show Less` pagination (default 5 items).

2. **18-Timeframe Deterministic Resampling Engine (`engine/indicators.py`)**
   - Fetches 3 Twelve Data spot `XAU/USD` base series (`15min` × 450 bars, `1h` × 720 bars, `1day` × 500 bars, with automatic Yahoo Finance v8 `GC=F` fallback and cross-asset batch quotes) and deterministically resamples into all **18 timeframes** (`15m`–`1w`) grouped into 4 tiers (`Macro Bias`, `Intraday Swing`, `Transition`, `Execution Trigger`).
   - Computes pure `decimal.Decimal` `EMA 52`, `MACD (12, 26, 9)` zero-line cross & divergence, and `ATR (14)`. Live 24/7 watcher polls spot `XAU/USD` via 1-credit `/price`.

3. **Deterministic Risk, MT5 Lot Sizing & Forex Factory Guardrails**
   - Converts exact troy ounces (`Numeric(18, 8)`) to standard MT5 lots (`1.00 Lot = 100 oz`, `ROUND_DOWN` to `0.01`) enforced strictly by [`risk_engine.py`](src/ai_trading_manager/engine/risk_engine.py) (`AGENTS.md` Rule 7: LLM agents can never relax or override deterministic risk limits).
   - Ingests weekly USD macroeconomic releases from Forex Factory XML (`6h` TTL cache, `Asia/Kuala_Lumpur` clock), applying an automatic **`50%` event-risk position haircut** on `USD High` days, **`T - 30m` pre-event Telegram hedge alerts**, and **`[T - 15m, T + 15m]` whipsaw entry lockout** (while never blocking `Scenario C` Hard Stop Loss).

4. **Two-Step Gemini Grounding, Anti-Spam Watcher & Automated `04:43 MYT` Grading**
   - **Two-Step Gemini Adapter**: Step 1 plain-text `google_search` catalyst grounding → Step 2 Pydantic v2 `responseSchema` (`application/json`) structured reasoning across News, Macro, Sentiment, Strategist ⇄ Red Team loop (`MAX_RED_TEAM_ROUNDS=3`), and Reviewer (with offline mock fallback when `GEMINI_API_KEY` is unset).
   - **Anti-Spam 24/7 Trigger Watcher**: Single-fire per-playbook deduplication per scenario code + `900s` cooldown + Saturday `05:00` – Monday `05:59 MYT` weekend closure silence.
   - **Automated `04:43 MYT` Outcome Grader**: Deterministically grades triggered setups (`WIN`, `LOSS` `-1.00R`, `OPEN`, `EXPIRED` mark-to-market `R`, excluding `NO_TRADE` from win-rate denominator) and serves historical backfilled analytics via `GET /api/v1/analytics/performance`.

## Quick Start

### Backend (FastAPI + SQLite + Alembic)

```bash
python -m venv .venv
# Windows (PowerShell)
.venv\Scripts\Activate.ps1
# Install package + dev tools
pip install -e ".[dev]"

# Copy environment template and set optional API keys / Telegram credentials
cp .env.example .env

# Run database migrations
alembic upgrade head

# Start FastAPI server (runs background 24h scheduler when ENABLE_SCHEDULER=true)
uvicorn ai_trading_manager.main:app --host 127.0.0.1 --port 8000
```

### Frontend Workstation (Vite + React + Tailwind CSS)

```bash
cd frontend
npm install
npm run dev
# Open http://127.0.0.1:5173 (proxies /api/* and /health to http://127.0.0.1:8000)
```

### Quality Verification Gates

```bash
ruff check .
ruff format --check .
mypy src
pytest
cd frontend && npm run build
```

## Source-of-Truth Documents

| Document | Purpose |
| --- | --- |
| [`AGENTS.md`](AGENTS.md) | Coding invariants (`Decimal`, UTC, layering, zero-LLM `engine/` boundary) & verify commands |
| [`SRS.md`](SRS.md) | Software Requirements Specification (`v1.0` shipped functional & non-functional baseline) |
| [`SDD.md`](SDD.md) | Software Design Document (architecture, ORM schema, Alembic `0001`–`0003`, API contracts) |
| [`CONTRIBUTING.md`](CONTRIBUTING.md) | Git branching (`main` / `develop` / `feat/*`), Conventional Commits, PR/CI flow |
| [`RUNBOOK.md`](RUNBOOK.md) | Operational runbook for the 24-hour multi-agent gold workflow & recovery |
| [`CHANGELOG.md`](CHANGELOG.md) | Release history and shipped slice milestones (Keep a Changelog / SemVer) |
| [`SECURITY.md`](SECURITY.md) | Secret management, deterministic risk-control integrity, and vulnerability reporting |
| [`docs/PHASE1_VERTICAL_SLICES.md`](docs/PHASE1_VERTICAL_SLICES.md) | Vertical slice specifications & acceptance criteria |

## Branching Model

- `main`: Protected production branch (`60aa1dd` baseline). Updated only via Release PRs from `develop` or `hotfix/*`.
- `develop`: Integration branch receiving Squash-and-Merge feature/fix PRs.
- `feat/<id>-<slug>` / `fix/<id>-<slug>` / `docs/<slug>`: Isolated working branches off `develop`.
