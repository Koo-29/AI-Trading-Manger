# Software Requirements Specification (SRS) — AI Trading Manager

**Version**: 1.0.0 (Shipped `v1.0` Production Baseline — Commit `60aa1dd`)  
**Status**: Synchronized with Shipped Codebase  

## 1. Purpose, Scope & Shipped Architecture

**AI Trading Manager** is an institutional-grade **24-hour closed-loop multi-agent gold (`XAU/USD`) analysis, deterministic risk-gating, silent trigger monitoring, automated win-rate grading, and Telegram mobile execution workstation**.

The shipped `v1.0` architecture unifies:
- **Backend API & Scheduler**: Python `>=3.11`, **FastAPI**, **SQLAlchemy 2.0 Async** (`aiosqlite` for local/CI SQLite and `asyncpg`-ready for PostgreSQL), **Alembic** migrations (`0001`–`0003`), **Pydantic v2** strict contracts, and pure `decimal.Decimal` (`Numeric(18, 8)`) calculations.
- **Market Data & Calendar**: **Twelve Data REST API** primary spot `XAU/USD` adapter with automatic **Yahoo Finance v8** (`GC=F` & cross-asset batch) and deterministic offline fallback, plus **Forex Factory** weekly USD economic calendar XML ingestion (`6h` TTL cache).
- **Generative Intelligence**: Two-step **Gemini REST** pipeline (`google_search` grounding digest → Pydantic `responseSchema` structured JSON) with automatic offline mock fallback when `GEMINI_API_KEY` is unset.
- **Desktop Monitor + Mobile MT5 Workflow**: **Vite + React + Tailwind CSS** dual-view desktop workstation (`Command` and `Analytics & Review`) paired with **Telegram Bot HTML `<code>` Tap-to-Copy** alerts formatted to match mobile MT5 order entry (`Volume` → `Price` → `Stop Loss` → `TP1` → `TP2`). Manual order placement occurs strictly on mobile MT5 (no desktop broker order-entry page).

---

## 2. Core Domain Entities (Shipped SQLite / PostgreSQL Schema)

All tables use `Numeric(18, 8)` for monetary prices, ATR, levels, sizes, and R-multiples, and UTC `DateTime(timezone=True)` timestamps.

1. **`daily_playbooks` (`DailyPlaybook`)**: Daily *"Today's Playbook · Gold"* (`trading_date`, `symbol` unique key) storing lifecycle `status` (`DRAFT` → `RED_TEAM_REVIEW` → `REJECTED` → `RISK_APPROVED` → `WATCHING` → `TRIGGERED` → `REVIEWED` \| `FAILED`), `revision_round`, `thesis_summary`, `scenarios_json` (`A`, `B`, `C`, `HEDGE`), deterministic price/risk anchors (`spot_price`, `breakout_price`, `target_price`, `invalidation_level`, `max_position_size`, `atr_value`), `briefing_sent_at`, and automated `04:43 MYT` outcome grading (`outcome`, `realized_r`, `graded_at`).
2. **`market_pulse_snapshots` (`MarketPulseSnapshot`)**: Cross-asset quote snapshot (`XAUUSD`, `DXY`, `SPX`, `BTCUSD`, `USOIL`), rolling `Decimal` correlations (`corr_xau_dxy`, `corr_xau_btc`, `corr_xau_equities`), `anomaly_detected`, and `anomaly_tags` (e.g., `GOLD_DXY_CO_RALLY`).
3. **`agent_analysis_reports` (`AgentAnalysisReport`)**: Structured JSON payloads per `(trading_date, symbol, agent_type)` covering `CHART` (`is_deterministic=True`, including the 18-timeframe matrix & 4 resonance tiers), `NEWS`, `MACRO`, `SENTIMENT`, `STRATEGIST`, `RED_TEAM`, and `REVIEWER`.
4. **`red_team_reviews` (`RedTeamReview`)**: Per-round adversarial audit records linked to `daily_playbooks.id` (`revision_round`, `verdict`, `bear_case_summary`, `flaws_found`, `required_hedges`, `referenced_lesson_ids`).
5. **`trigger_events` (`TriggerEvent`)**: Real-time 24/7 Trigger Engine match log linked to `daily_playbooks.id` (`scenario_code`, `direction`, `trigger_price`, `invalidation_level`, `max_position_size`, `rule_matched`, `notified_at`, `triggered_at`).
6. **`lesson_learned_rules` (`LessonLearnedRule`)**: Versioned dynamic rules emitted by the `04:43 MYT` Reviewer (`category`, `rule_text`, `confidence_weight`, `is_active`) and injected into subsequent Strategist and Red Team prompts.

*(Optional Phase 2+ broker sync entities — `trading_accounts`, `positions`, `trade_executions`, and `journal_entries` — remain out of `v1.0` production scope while manual execution stays on mobile MT5.)*

---

## 3. Functional Requirements (`v1.0`)

### FR-1 Dual-View Workstation UI & Live Bias Indicators (`frontend/`)
- **FR-1.1 Two-Tab Navigation & Single-Row Header**:
  - Top bar (`HeaderBar`) stays on a single horizontal row without wrapping, offering exactly two workspace modes: **`Command`** (default) and **`Analytics & Review`**, with identical center switcher alignment across mode transitions.
  - Displays live `XAU/USD` spot price, playbook status pill, directional **Market Bias** badge (`▲ BULLISH BIAS` emerald, `▼ BEARISH BIAS` rose, or `◆ NEUTRAL` amber derived from 18-TF resonance, 4H EMA 52 relation, and News/Macro bias), locked `Risk` / `Max Lots` / `ATR` strip, `Run Premarket`, `Push Telegram`, and live API/TG status badge.
- **FR-1.2 Collapsible & Resizable Horizontal Pipeline (`Command` View)**:
  - Top canvas defaults to expanded 6-node left-to-right topology (`Market Pulse` → `Chart Engine` → stacked `News` / `Macro` / `Sentiment` → `Strategist` ⇄ `Red Team` loop → downstream `Risk Lock` & `24/7 Watcher`) with a single `Hide Pipeline` / `Show Pipeline` toggle inside the pipeline/ribbon and a draggable vertical resize rail (`140px`–`360px`, persisted in `localStorage`).
  - When collapsed into [`CompactStatusBar`](frontend/src/components/CompactStatusBar.tsx), displays color-coded directional summaries (`18-TF: BEAR (18/18)` / `BULL`, `News: BEAR` / `BULL`) rather than generic checkmarks.
  - Clicking any node opens a **right-side slide-over Node Inspector Drawer** (`480px`, `max-width: 92vw`, `Escape` + `X` close, `[Matrix Table]` default tab + `[Raw JSON]` tab) without covering `Today's Playbook`.
- **FR-1.3 Dual-Column `Today's Playbook · Gold`**:
  - Displays header bias regime subtitle (`Bias: Bearish (4H Below EMA52)` / `Bias: Bullish (4H Above EMA52)`), high-contrast `Stop Loss` & `Max Size (Lots + oz)` anchor cards, proportional 4-tier staggered `Visual Price Ladder` (`SL`, `PB`, `Spot`, `BO`, `TP1`, `TP2` without label collisions), `USD Calendar Guardrail` event table with `50% Size Cap` status, and `[A]`/`[B]`/`[C]`/`[+]` cards with `Copy MT5` snippets + toast feedback.
- **FR-1.4 `Analytics & Review` Workstation View**:
  - Renders the top **Manager Performance Strip** (4 dark KPI cards including a semi-circular `Signal Win Rate (%)` arc gauge, `Cumulative Net R`, `Avg Realized R:R`, `Guardrail Saves`) and hoverable SVG `Cumulative Net R Curve` with a `[Live DB | Sample Preview]` toggle.
  - Renders the full-screen **18-Timeframe Resonance Heatmap** (`15m`–`1w` grouped by 4 tiers) above **Daily Reviewer Lessons**, **Red Team Audit Trail**, and **24/7 Trigger Audit Feed** with `Show More (+N)` / `Show Less` pagination (default 5 items).

### FR-2 18-Timeframe Deterministic Market & Indicator Engine (`engine/`, Zero LLM)
- **FR-2.1 3-Base-Feed Ingestion**: Fetch spot `XAU/USD` `15min` (450 bars), `1h` (720 bars), and `1day` (500 bars) from Twelve Data when `TWELVEDATA_API_KEY` is configured, gracefully falling back to Yahoo Finance v8 (`GC=F`) and then deterministic baseline snapshots on HTTP errors/429/timeouts.
- **FR-2.2 Lossless Deterministic Resampling**: Aggregate consecutive OHLCV bars in pure `Decimal` across all **18 canonical timeframes**:
  - From `15m`: `15m`, `30m`, `45m`, `90m`
  - From `1h`: `1hr`, `2hr`, `3hr`, `4hr`, `6hr`, `8hr`, `12hr`
  - From `1day`: `1d`, `2d`, `3d`, `4d`, `5d`, `8d`, and Monday–Friday `1w`
- **FR-2.3 Indicators & 4 Resonance Tiers**: Compute pure `Decimal` `EMA 52`, `MACD (12, 26, 9)` (histogram, zero-line golden/death cross, swing bullish/bearish divergence), and Wilder `ATR (14)` across all 18 timeframes, summarizing into 4 tiers (`Macro Bias`, `Intraday Swing`, `Transition`, `Execution Trigger`).
- **FR-2.4 Cross-Asset Pulse & Lightweight Poll**: Compute rolling correlations (`XAU×DXY`, `XAU×BTC`, `XAU×Equities`) and `GOLD_DXY_CO_RALLY` anomalies. Periodic 24/7 watcher polls use 1-credit `/price?symbol=XAU/USD` (+ DXY) to stay well within free-tier quotas.

### FR-3 Deterministic Risk Engine, MT5 Sizing & Forex Factory Guardrails
- **FR-3.1 Authoritative Risk & MT5 Lots**: Lock `invalidation_level` with `ATR(14) * default_atr_multiplier` floor and compute `max_position_size` in troy ounces plus standard MT5 lots (`1.00 Lot = 100 oz`, `ROUND_DOWN` to `0.01`, minimum `0.01` when positive).
- **FR-3.2 Forex Factory USD Calendar Adapter**: Fetch `ff_calendar_thisweek.xml` (`6h` TTL cache, converted to `Asia/Kuala_Lumpur` UTC+8) to enforce:
  - **`50%` Size Haircut**: Automatically set `event_risk_haircut = 0.50` when one or more `USD High`-impact releases fall on the active trading session date.
  - **`T - 30m` Pre-Event Alert**: Emit `PRE_EVENT_HEDGE` advisory alert within `(0, 30]` minutes before a `USD High` release.
  - **`[T - 15m, T + 15m]` Whipsaw Lockout**: Suppress new entry triggers (`Scenario A` / `Scenario B`) inside the lockout window while always allowing `Scenario C` Hard Stop Loss alerts to fire.

### FR-4 Two-Step Gemini Grounding & Multi-Agent Loop
- **FR-4.1 Scheduled Timeline (`WORKFLOW_TIMEZONE=Asia/Kuala_Lumpur`)**:
  - `04:43`: Post-mortem Reviewer grades prior playbook (`WIN`/`LOSS`/`OPEN`/`EXPIRED`/`NO_TRADE`) and updates `lesson_learned_rules`.
  - `05:00`: Full pre-market run (Engine → News/Macro/Sentiment → Strategist ⇄ Red Team loop capped at `MAX_RED_TEAM_ROUNDS=3` → Risk Lock → `WATCHING`).
  - `08:00`: Morning Playbook briefing broadcast via Telegram (idempotent via `briefing_sent_at`).
  - `24/7` (`60s` interval): Silent deterministic Trigger Watcher poll.
- **FR-4.2 Two-Step Gemini Search Grounding**: Step 1 executes `generate_grounded_news_digest()` using Gemini `google_search` grounding (plain text, no `responseSchema`), injecting the live catalyst digest + Forex Factory calendar into Step 2 `generate_structured()` JSON schema calls across analyst nodes, seamlessly falling back to deterministic offline output if unconfigured or unreachable.

### FR-5 Telegram HTML Tap-to-Copy Mobile Execution
- Format all morning briefings and real-time trigger alerts in **Telegram `HTML` parse mode** (`html.escape` on dynamic strings) with every numeric execution parameter wrapped in standalone `<code>NUMBER</code>` tags ordered to match iOS/Android MT5 order entry: `Volume` → `Price` → `Stop Loss` → `TP1` → `TP2`.

### FR-6 Anti-Spam 24/7 Trigger Watcher
- Enforce **per-playbook single-fire deduplication** so once a `scenario_code` (`A`, `B`, `C`, `HEDGE`, `PRE_EVENT_HEDGE`) triggers and notifies for a `playbook_id`, it cannot re-fire on subsequent polls for that playbook.
- Respect `TRIGGER_COOLDOWN_SECONDS=900` and **weekend closure silence** (`Saturday 05:00 MYT` through `Monday 05:59 MYT`), returning `silent=True` with zero DB writes or Telegram broadcasts during spot market closure.

### FR-7 Automated `04:43 MYT` Win-Rate Grading & Performance Analytics
- Deterministically grade triggered setups (`Scenario A` / `B`) against chronological intraday OHLCV bars (conservative same-bar tie-breaker checking `SL` before `TP1`) or daily OHLC fallback as `WIN` (`tp1_r` or `tp2_r`), `LOSS` (`-1.00R`), `EXPIRED` (mark-to-market `R` at cutoff), or `OPEN`.
- Grade un-triggered sessions as `NO_TRADE` (`realized_r = None`), excluding them from the win-rate denominator.
- Expose `GET /api/v1/analytics/performance` with automatic historical backfill (`winRate`, `totalTriggered`, `wins`, `losses`, `openOrExpired`, `noTradeCount`, `netR`, `avgWinR`, `guardrailSaves`, and `equityCurve`).

---

## 4. Non-Functional Requirements

- **NFR-1 Financial Precision**: All prices, levels, ATR, ounces, lots, correlations, and R-multiples must use `decimal.Decimal` (`Numeric(18, 8)`) — never binary `float` inside business logic.
- **NFR-2 Timezone Consistency**: Persist all timestamps in UTC ISO-8601; convert scheduled windows and Forex Factory release times explicitly into `Asia/Kuala_Lumpur` (UTC+8, with Windows tzdata fallback).
- **NFR-3 Database Portability**: Run identically on SQLite (`aiosqlite`) via Alembic `0001`–`0003` (+ safe startup `PRAGMA table_info` column check) and PostgreSQL (`asyncpg`).
- **NFR-4 Security & Env Config**: Load all keys (`GEMINI_API_KEY`, `TWELVEDATA_API_KEY`, `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`) strictly via `core/config.py`; never commit `.env` or secrets.
- **NFR-5 Deterministic vs. Generative Separation**: `engine/` and `risk_engine.py` remain 100% zero-LLM, reproducible, and authoritative over generative agent outputs.
- **NFR-6 Testability**: Automated CI gate runs `ruff check .`, `ruff format --check .`, `mypy src` (`strict`), offline `pytest` (isolated in-memory SQLite + mocked HTTP transports), and `frontend` `tsc && vite build`.
