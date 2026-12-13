# Software Design Document (SDD) — AI Trading Manager

**Version**: 1.0.0 (Shipped `v1.0` Production Architecture — Commit `60aa1dd`)  
**Architecture Style**: Modular Layered Async FastAPI Backend + Deterministic Quantitative Engine + Two-Step Gemini Agent Loop + Dual-View React Workstation

## 1. High-Level Full-Stack Architecture

### 1.1 Layered System Topology

```text
[Desktop React Workstation (Command | Analytics & Review)]      [Mobile Telegram + MT5]
                         │ REST JSON (/api/v1/*)                          ▲ HTML <code>
                         ▼                                                │ Tap-to-Copy
           [FastAPI Routers (api/v1/dashboard.py)]   <-- Pydantic v2 DTOs (schemas/)
                         │
          ┌──────────────┼──────────────────┐
          ▼              ▼                  ▼
   [services/]      [agents/]         [bot/notifier.py]
   Dashboard,       Orchestrator,     HTML Telegram API
   MarketFeed,      Scheduler,        Client (httpx)
   Calendar XML     Two-Step Gemini
          │              │
          └──────┬───────┘
                 ▼
      [Deterministic engine/]        <-- Zero LLM, pure Decimal math:
      correlations, indicators,          risk_engine, trigger_engine,
      outcome_grader                     18-TF resampling
                 │
                 ▼
     [db/repositories/workflow_repo.py] <-- Async SQLAlchemy 2.0
                 │
                 ▼
     [db/models/workflow.py]         <-- Alembic (0001 -> 0003) -> SQLite / PostgreSQL
```

### 1.2 24-Hour Closed-Loop Multi-Agent Workflow (`Asia/Kuala_Lumpur`)

```mermaid
flowchart TD
    subgraph Feeds["External Deterministic Feeds & Guardrails"]
        TD["Twelve Data Spot XAU/USD (15m/1h/1d + /price)"]
        YF["Yahoo Finance v8 Fallback (GC=F & Cross-Assets)"]
        FF["Forex Factory Weekly USD XML (6h TTL Cache)"]
    end

    subgraph DeterministicEngine["Deterministic Quantitative Engine (Zero LLM)"]
        MP["05:00 Market Pulse (engine/correlations.py)<br/>Cross-Asset Correlations & Co-Rally Anomaly"]
        CH["18-TF Chart Engine (engine/indicators.py)<br/>3-Base-Feed Resample -> MACD(12,26,9) + EMA52 + ATR14"]
        RK["Risk Engine (engine/risk_engine.py)<br/>Hard SL Floor + 50% USD Event Haircut + MT5 Lots"]
        TR["24/7 Trigger Watcher (engine/trigger_engine.py)<br/>1-Credit /price Poll, Weekend Silence, Whipsaw Lockout"]
        OG["04:43 Outcome Grader (engine/outcome_grader.py)<br/>Intraday Bar Grading (WIN/LOSS/EXPIRED/NO_TRADE) & Net R"]
    end

    subgraph GenerativeAgents["Generative Agents (Two-Step Gemini Search + Structured JSON)"]
        GR["Step 1: Google Search Catalyst Digest (Plain Text)"]
        NA["News / Macro / Sentiment Analysts (Structured JSON)"]
        ST["Strategist Agent (If-Then Scenarios A/B/C + Hedge)"]
        RT["Red Team Adversarial Loop (REJECTED -> Rewrite <= 3)"]
        RV["04:43 Reviewer Agent (Post-Mortem & Lesson Rules)"]
    end

    DB[("SQLite / PostgreSQL<br/>6 Workflow Tables + Lessons KB")]
    TG["Telegram Bot (HTML <code> Tap-to-Copy)<br/>08:00 Briefing, T-30m Pre-Event, Instant Triggers"]
    UI["React Workstation<br/>Command Mode | Analytics & Review"]

    TD --> MP
    TD --> CH
    TD --> TR
    YF --> MP
    YF --> CH
    FF --> RK
    FF --> TR

    MP --> GR
    GR --> NA
    FF --> NA
    CH --> ST
    NA --> ST
    DB -.->|"Active Lesson Rules"| ST
    DB -.->|"Past Thesis Rules"| RT

    ST -->|"DRAFT -> RED_TEAM_REVIEW"| RT
    RT -->|"REJECTED (Add Hedge)"| ST
    RT -->|"APPROVED"| RK
    RK -->|"RISK_APPROVED -> WATCHING"| DB
    RK -->|"08:00 Briefing"| TG
    RK -->|"Locked Limits"| TR

    TR -->|"Single-Fire Match -> TRIGGERED"| TG
    TR -->|"Persist TriggerEvent"| DB
    TR -.->|"04:43 Cutoff Bars & Triggers"| OG
    OG -->|"Persist outcome + realized_r"| DB
    OG --> RV
    RV -->|"Distill LessonLearnedRule -> REVIEWED"| DB
    DB --> UI
```

---

## 2. Configuration (`core/config.py`) & Database Session (`db/session.py`, `main.py`)

Settings are loaded strictly from environment variables / `.env` via `pydantic_settings.BaseSettings` (`extra="ignore"`):

| Setting Key | Shipped Default | Purpose |
| --- | --- | --- |
| `DATABASE_URL` | `sqlite+aiosqlite:///./data/trading_manager.db` | Async SQLAlchemy URL (`aiosqlite` / `asyncpg`) |
| `WORKFLOW_TIMEZONE` | `"Asia/Kuala_Lumpur"` | Trading-session clock (falls back to `UTC+08:00` if `tzdata` missing on Windows) |
| `ENABLE_SCHEDULER` | `True` | Enables asyncio 24h loop in FastAPI `lifespan` (disabled automatically under `pytest`) |
| `SCHEDULER_POLL_INTERVAL_SECONDS` | `60` | Live 24/7 watcher trigger polling cadence |
| `SCHEDULER_TICK_INTERVAL_SECONDS` | `15.0` | Internal scheduler wake-up tick interval |
| `DEFAULT_ACCOUNT_BALANCE` | `Decimal("100000.00000000")` | Default capital used by deterministic `RiskCalibrationInput` |
| `DEFAULT_RISK_PCT` | `Decimal("0.01")` | Per-trade risk budget fraction (`1%`) |
| `DEFAULT_ATR_MULTIPLIER` | `Decimal("1.20")` | Minimum stop distance floor (`1.20 * ATR(14)`) |
| `MAX_RED_TEAM_ROUNDS` | `3` | Hard retry cap for `Strategist <-> Red Team` loop |
| `TRIGGER_COOLDOWN_SECONDS` | `900` | Minimum cooldown safety window (`15m`) alongside per-playbook dedup |
| `DEFAULT_DXY_HEDGE_THRESHOLD` | `Decimal("105.2000")` | Default Red Team DXY inverse hedge trigger |
| `ECONOMIC_CALENDAR_ENABLED` / `_TTL_SECONDS` | `True` / `21600` | Forex Factory weekly USD XML guardrail toggle & `6h` cache TTL |
| `PRE_EVENT_ALERT_MINUTES` | `30` | `T - 30m` pre-event `PRE_EVENT_HEDGE` advisory window |
| `WHIPSAW_LOCKOUT_BEFORE_MINUTES` / `_AFTER_MINUTES` | `15` / `15` | `[T - 15m, T + 15m]` entry lockout window around USD High releases |
| `TWELVEDATA_API_KEY` / `_BASE_URL` | `None` / `"https://api.twelvedata.com"` | Primary spot `XAU/USD` feed (falls back to Yahoo `GC=F` when unset/throttled) |
| `GEMINI_API_KEY` / `GEMINI_MODEL` | `None` / `"gemini-2.5-flash"` | Gemini REST API key & model (offline mock fallback when unset) |
| `ENABLE_NEWS_GROUNDING` | `True` | Enables Step 1 `google_search` live catalyst grounding |
| `TELEGRAM_BOT_TOKEN` / `TELEGRAM_CHAT_ID` | `None` / `None` | Telegram Bot delivery credentials (dry-run validated when unset) |

FastAPI `lifespan` (`src/ai_trading_manager/main.py`) runs `Base.metadata.create_all`, executes `_ensure_sqlite_playbook_outcome_columns()` via `PRAGMA table_info(daily_playbooks)` to add `outcome`, `realized_r`, and `graded_at` on older local SQLite files if needed, and manages `WorkflowScheduler` startup/shutdown.

---

## 3. Database Schema (Alembic `0001` → `0003`)

Implemented in `src/ai_trading_manager/db/models/workflow.py` (`NUMERIC_MONEY = Numeric(18, 8)`):

### §3.1 `daily_playbooks`
| Column | Type | Constraints / Notes |
| --- | --- | --- |
| `id` | `Integer` | PK, autoincrement |
| `trading_date` | `Date` | Not Null, indexed; `UniqueConstraint("trading_date", "symbol")` |
| `symbol` | `String(32)` | Not Null, default `"XAUUSD"`, indexed |
| `status` | `Enum(PlaybookStatus)` | `DRAFT` \| `RED_TEAM_REVIEW` \| `REJECTED` \| `RISK_APPROVED` \| `WATCHING` \| `TRIGGERED` \| `REVIEWED` \| `FAILED` |
| `revision_round` | `Integer` | Not Null, default `1` |
| `thesis_summary` | `Text` | Not Null |
| `scenarios_json` | `JSON` | List of conditional scenarios `A`, `B`, `C`, `HEDGE` |
| `spot_price` | `Numeric(18, 8)` | Not Null |
| `breakout_price` | `Numeric(18, 8)` | Not Null |
| `target_price` | `Numeric(18, 8)` | Not Null |
| `invalidation_level` | `Numeric(18, 8)` | Nullable (locked by deterministic Risk Engine) |
| `max_position_size` | `Numeric(18, 8)` | Nullable (troy oz; converted via `oz_to_lots` in DTOs/Telegram) |
| `atr_value` | `Numeric(18, 8)` | Nullable (`ATR(14)`) |
| `briefing_sent_at` | `DateTime(timezone=True)` | Nullable, UTC idempotency timestamp for 08:00 briefing |
| `outcome` | `String(16)` | Nullable, indexed (`0003_playbook_outcomes`: `WIN` \| `LOSS` \| `OPEN` \| `EXPIRED` \| `NO_TRADE`) |
| `realized_r` | `Numeric(18, 8)` | Nullable (`0003_playbook_outcomes`, `None` for `NO_TRADE`) |
| `graded_at` | `DateTime(timezone=True)` | Nullable (`0003_playbook_outcomes`, UTC) |
| `created_at` / `updated_at` | `DateTime(timezone=True)` | Not Null, UTC (`TimestampMixin`) |

### §3.2 `red_team_reviews`
| Column | Type | Constraints |
| --- | --- | --- |
| `id` | `Integer` | PK, autoincrement |
| `playbook_id` | `Integer` | FK -> `daily_playbooks.id` (CASCADE), indexed |
| `revision_round` | `Integer` | Not Null |
| `verdict` | `Enum(RedTeamVerdict)` | `APPROVED` \| `REJECTED`, Not Null |
| `bear_case_summary` | `Text` | Not Null |
| `flaws_found` / `required_hedges` | `JSON` | `list[str]` |
| `referenced_lesson_ids` | `JSON` | `list[int]` |
| `created_at` | `DateTime(timezone=True)` | Not Null, UTC |

### §3.3 `lesson_learned_rules`
| Column | Type | Constraints |
| --- | --- | --- |
| `id` | `Integer` | PK, autoincrement |
| `source_playbook_id` | `Integer` | FK -> `daily_playbooks.id` (SET NULL), Nullable, indexed |
| `symbol` | `String(32)` | Not Null, default `"XAUUSD"`, indexed |
| `category` | `String(32)` | Not Null (`THESIS` \| `TIMING` \| `SIZING` \| `EXECUTION` \| `MACRO` \| `PSYCHOLOGY`) |
| `rule_text` | `Text` | Not Null |
| `confidence_weight` | `Integer` | Not Null (`1..5`) |
| `is_active` | `Boolean` | Not Null, default `True`, indexed |
| `created_at` / `updated_at` | `DateTime(timezone=True)` | Not Null, UTC |

### §3.4 `market_pulse_snapshots`
| Column | Type | Constraints |
| --- | --- | --- |
| `id` | `Integer` | PK, autoincrement |
| `trading_date` | `Date` | Not Null, indexed |
| `symbol` | `String(32)` | Not Null, default `"XAUUSD"`, indexed |
| `asset_prices` | `JSON` | Map of exact `Decimal` strings (`XAUUSD`, `DXY`, `SPX`, `BTCUSD`, `USOIL`) |
| `corr_xau_dxy` / `corr_xau_btc` / `corr_xau_equities` | `Numeric(18, 8)` | Not Null |
| `anomaly_detected` | `Boolean` | Not Null, default `False` |
| `anomaly_tags` | `JSON` | `list[str]` (e.g., `["GOLD_DXY_CO_RALLY"]`) |
| `scanned_at` | `DateTime(timezone=True)` | Not Null, UTC |

### §3.5 `agent_analysis_reports`
| Column | Type | Constraints |
| --- | --- | --- |
| `id` | `Integer` | PK, autoincrement |
| `trading_date` | `Date` | Not Null, indexed |
| `symbol` | `String(32)` | Not Null, default `"XAUUSD"`, indexed |
| `agent_type` | `Enum(AgentType)` | `NEWS` \| `MACRO` \| `CHART` \| `SENTIMENT` \| `STRATEGIST` \| `RED_TEAM` \| `REVIEWER` |
| `summary` / `bias` | `Text` / `String(16)` | Summary text + `BULLISH` \| `BEARISH` \| `NEUTRAL` |
| `payload` | `JSON` | Validated Pydantic JSON payload (includes 18-TF `matrix` & `tiers` for `CHART`) |
| `is_deterministic` | `Boolean` | `True` for `CHART`, `False` for generative nodes |
| `created_at` | `DateTime(timezone=True)` | Not Null, UTC |

### §3.6 `trigger_events` (`0002_trigger_events`)
| Column | Type | Constraints |
| --- | --- | --- |
| `id` | `Integer` | PK, autoincrement |
| `playbook_id` | `Integer` | FK -> `daily_playbooks.id` (CASCADE), indexed |
| `scenario_code` | `String(16)` | `A` \| `B` \| `C` \| `HEDGE` \| `INVALIDATION` \| `PRE_EVENT_HEDGE` |
| `direction` | `String(16)` | `LONG` \| `SHORT` \| `REDUCE` \| `FLAT` |
| `trigger_price` / `invalidation_level` / `max_position_size` | `Numeric(18, 8)` | Not Null |
| `rule_matched` | `String(255)` | Not Null |
| `notified_at` / `triggered_at` | `DateTime(timezone=True)` | `triggered_at` Not Null UTC |

---

## 4. Deterministic Engines & Multi-Agent Rules

### §4.1 3-Base-Feed → 18-Timeframe Resampling Matrix (`engine/indicators.py`)
External JSON floats/strings are converted immediately into `Decimal` in `services/market_feed.py`. Three Twelve Data spot `XAU/USD` feeds (with Yahoo Finance `GC=F` fallback) resample deterministically into 18 canonical timeframes grouped into 4 resonance tiers:

| Resonance Tier | Base Feed (`outputsize`) | Resampled Timeframes |
| --- | --- | --- |
| **Macro Bias** (`MACRO_BIAS`) | `1day` (`500`) | `1w` (Mon–Fri calendar week), `8d`, `5d`, `4d`, `3d`, `2d`, `1d` |
| **Intraday Swing** (`INTRADAY_SWING`) | `1h` (`720`) | `12hr`, `8hr`, `6hr`, `4hr`, `3hr`, `2hr` |
| **Transition** (`TRANSITION`) | `1h` / `15min` | `1hr`, `90m` |
| **Execution Trigger** (`EXECUTION_TRIGGER`) | `15min` (`450`) | `45m`, `30m`, `15m` |

Each timeframe computes exact `Decimal` `EMA 52` (`ema_52_bias`: `SUPPORT` / `RESISTANCE` / `AT_LEVEL`), `MACD (12, 26, 9)` (histogram, zero-line cross, swing divergence), and Wilder `ATR (14)`. Live 24/7 polling calls `fetch_spot_and_dxy()` (`GET /price?symbol=XAU/USD`, 1 credit/poll).

### §4.2 Deterministic Risk Engine & MT5 Lot Conversion (`engine/risk_engine.py`)
- `risk_budget_usd = account_balance * risk_pct` (`2dp`)
- `stop_distance = max(abs(planned_entry - candidate_invalidation), atr_14 * atr_multiplier)`
- `max_position_size = (risk_budget_usd / stop_distance * correlation_haircut * event_risk_haircut)` (`ROUND_DOWN` to `0.0001` oz)
- `oz_to_lots(oz) = max((oz / 100).quantize("0.01", ROUND_DOWN), "0.01")` when `oz > 0`, else `"0.00"` (`1.00 Lot = 100 oz`).

### §4.3 Forex Factory Calendar Guardrails (`services/economic_calendar.py`)
- Parses `ff_calendar_thisweek.xml` into UTC and `Asia/Kuala_Lumpur` (`MYT`) `EconomicEvent` DTOs with a `6h` TTL memory cache and empty-list safe degradation.
- Active `USD High` release today sets `event_risk_haircut = Decimal("0.50")` (`50% Size Cap`) on `RiskCalibrationInput`, injects an explicit warning banner into Telegram briefings, enables `T - 30m` `PRE_EVENT_HEDGE` advisory alerts, and blocks new `Scenario A` / `B` entries inside `[T - 15m, T + 15m]` while keeping `Scenario C` Hard Stop Loss active.

### §4.4 Two-Step Gemini Search Grounding (`agents/llm_client.py`)
1. **Step 1 (`generate_grounded_news_digest`)**: Calls Gemini REST with `tools=[{"google_search": {}}]` and plain-text output (required because Gemini rejects combining `google_search` with `responseSchema`).
2. **Step 2 (`generate_structured`)**: Passes the live catalyst digest and upcoming USD calendar into Pydantic v2 `responseSchema` (`application/json`) prompts for `News`, `Macro`, `Sentiment`, `Strategist`, `RedTeam`, and `Reviewer`, automatically falling back to deterministic mock factories if offline.

### §4.5 Anti-Spam 24/7 Trigger Engine (`engine/trigger_engine.py`)
- **Evaluation Priority**: `Scenario C` (`price <= invalidation_level`) > `Scenario A` (`>= breakout_price`) > `Scenario B` (`pullback_low <= price <= pullback_high`) > `HEDGE` (`dxy_price > dxy_hedge_threshold`) > `PRE_EVENT_HEDGE`.
- **Single-Fire Deduplication**: Any `scenario_code` already persisted in `trigger_events` for the active `playbook_id` is skipped (`suppressed_codes`), preventing repeat alerts while price hovers past a level.
- **Weekend Closure Silence**: Returns `silent=True` automatically during `Saturday 05:00 MYT` – `Monday 05:59 MYT`.

### §4.6 Automated `04:43 MYT` Outcome Grader (`engine/outcome_grader.py`)
- Triggered automatically by `WorkflowScheduler.run_review_job` (`04:43 MYT`), `POST /api/v1/agents/run-review`, and lazily for ungraded past playbooks in `GET /api/v1/analytics/performance`:
  - Finds earliest `Scenario A` / `B` `TriggerEvent`; if none → `NO_TRADE` (`realized_r=None`, excluded from win-rate denominator).
  - Evaluates chronological post-trigger `15m` / `1h` bars up to `cutoff_utc` using a conservative same-bar tie-breaker (`bar.low <= sl` checked before `bar.high >= tp1` on each bar):
    - Reaches `TP2` before `SL` → `WIN` (`tp2_r`)
    - Reaches `TP1` then later drops to `SL` → `WIN` (`tp1_r`)
    - Breaches `SL` before `TP1` → `LOSS` (`-1.00`)
    - Neither hit by `04:43 MYT` cutoff → `EXPIRED` (mark-to-market `R` clamped `>= -1.00`, or `OPEN` `0.00` during backfill without OHLC).
  - Aggregates `winRate` (`1dp`), `netR` (`2dp`), `avgWinR` (`2dp`), `guardrailSaves` (count of `RedTeamReview.REJECTED` + `HEDGE`/`PRE_EVENT_HEDGE`/`C` trigger events), and chronological `equityCurve`.

---

## 5. Shipped REST API Surface (`api/v1/dashboard.py` & `main.py`)

| Method & Path | Response DTO | Description |
| --- | --- | --- |
| `GET /health` | `HealthResponse` | API + async DB connectivity check |
| `GET /api/v1/engine/metrics` | `EngineMetricsResponse` | Spot price, risk budget, MT5 `Lots`/`oz`, `ATR`, cross-assets, `1H`/`4H`/`Daily` summary |
| `POST /api/v1/engine/refresh` | `EngineRefreshResponse` | Fetches 3 base feeds + cross-assets, computes 18-TF matrix + risk, updates DB |
| `GET /api/v1/playbooks/today` | `PlaybookTodayResponse` | Active playbook, `priceLadder` (`stopLoss`, `pullbackLow/High`, `spot`, `breakout`, `tp1`, `tp2`), `highImpactEvents`, scenarios, and per-node JSON payloads |
| `POST /api/v1/bot/notify` | `BotNotifyResponse` | Formats and dispatches Today's Playbook briefing via Telegram HTML |
| `GET /api/v1/lessons` | `list[LessonRuleResponse]` | Active post-mortem `LessonLearnedRule` rows |
| `POST /api/v1/triggers/evaluate` | `TriggerEvaluateResponse` | Runs deterministic 24/7 Trigger Engine against live spot + DXY |
| `GET /api/v1/playbooks/{id}/triggers` | `list[TriggerEventDTO]` | Persisted trigger history for a playbook |
| `GET /api/v1/playbooks/{id}/reviews` | `list[RedTeamReviewDTO]` | Adversarial Red Team audit rounds for a playbook |
| `POST /api/v1/agents/run-premarket` | `PremarketRunResponse` | Runs full pre-market pipeline (Engine → Two-Step Analysts → Red Team Loop → Risk Lock) |
| `POST /api/v1/agents/run-review` | `DailyReviewResponse` | Grades outcome (`outcome`, `realized_r`), runs Reviewer, persists new lessons |
| `GET /api/v1/scheduler/status` | `SchedulerStatusResponse` | Scheduler state, `poll_interval_seconds`, `next_run_label`, `last_poll_display` |
| `GET /api/v1/analytics/performance` | `PerformanceSummaryResponse` | Backfills historical grades and returns KPIs + `equityCurve` |

---

## 6. Playbook State Machine, Telegram HTML Contract & Frontend Map

### §6.1 Daily Playbook State Machine

```mermaid
stateDiagram-v2
    [*] --> DRAFT : Strategist synthesizes reports and lessons
    DRAFT --> RED_TEAM_REVIEW : Submit for adversarial audit

    RED_TEAM_REVIEW --> REJECTED : Red Team finds flaw or missing hedge
    REJECTED --> DRAFT : Strategist rewrites with hedge
    REJECTED --> FAILED : Reached MAX_RED_TEAM_ROUNDS

    RED_TEAM_REVIEW --> RISK_APPROVED : Red Team approves and RiskEngine locks limits
    RISK_APPROVED --> WATCHING : Morning Telegram HTML briefing ready or sent

    WATCHING --> TRIGGERED : 24/7 TriggerWatcher matches rule
    TRIGGERED --> WATCHING : Trigger logged with single-fire dedup
    TRIGGERED --> REVIEWED : 04:43 Reviewer grades WIN/LOSS/EXPIRED
    WATCHING --> REVIEWED : 04:43 Reviewer grades NO_TRADE

    REVIEWED --> [*]
    FAILED --> [*]
```

### §6.2 Telegram HTML Tap-to-Copy Mobile Execution Format (`bot/notifier.py`)
`TelegramNotifier.send_message()` uses `"parse_mode": "HTML"` and `html.escape(..., quote=False)`. Every actionable number is isolated inside standalone `<code>...</code>` tags ordered to match mobile MT5 order entry (`Volume` → `Price` → `Stop Loss` → `TP1` → `TP2`) so single-tapping any pill copies the exact clean value without units.

### §6.3 Frontend Component Map (`frontend/src/`)
- [`App.tsx`](frontend/src/App.tsx) & [`useTradingDashboard.ts`](frontend/src/hooks/useTradingDashboard.ts): Coordinates `Command` vs. `Analytics & Review` workspace modes and parallel API hydration (`/playbooks/today`, `/engine/metrics`, `/scheduler/status`, `/lessons`, `/triggers`, `/reviews`, `/analytics/performance`).
- [`HeaderBar.tsx`](frontend/src/components/HeaderBar.tsx) & [`lib/marketBias.ts`](frontend/src/lib/marketBias.ts): Single-row fixed top bar with `▲ BULLISH BIAS` / `▼ BEARISH BIAS` / `◆ NEUTRAL` directional badge, aligned across modes.
- [`HorizontalPipeline.tsx`](frontend/src/components/HorizontalPipeline.tsx) & [`CompactStatusBar.tsx`](frontend/src/components/CompactStatusBar.tsx): Resizable (`140px`–`360px` `localStorage`) 6-node horizontal pipeline canvas and collapsed directional ribbon (`18-TF: BEAR/BULL (n/18)`, `News: BEAR/BULL`) with single `Hide / Show Pipeline` control.
- [`JsonInspectorDrawer.tsx`](frontend/src/components/JsonInspectorDrawer.tsx): Right-side slide-over drawer (`480px`, `max-width: 92vw`, `Escape`/`X` close) with `[Matrix Table]` and `[Raw JSON]` tabs.
- [`PlaybookWorkspace.tsx`](frontend/src/components/PlaybookWorkspace.tsx) & [`PriceLadder.tsx`](frontend/src/components/PriceLadder.tsx): Dual-column playbook layout with regime bias subtitle (`Bias: Bearish (4H Below EMA52)` / `Bullish (4H Above EMA52)`), 4-tier staggered collision-free ladder, `USD Calendar Guardrail` table, and `Copy MT5` tickets.
- [`AnalyticsReviewView.tsx`](frontend/src/components/AnalyticsReviewView.tsx) & [`PerformanceStrip.tsx`](frontend/src/components/PerformanceStrip.tsx): 4 KPI cards (`Signal Win Rate` SVG gauge, `Cumulative Net R`, `Avg Realized R:R`, `Guardrail Saves`), hoverable SVG `Cumulative Net R Curve` (`[Live DB | Sample Preview]`), 18-TF Resonance Heatmap, and paginated Audit & Trigger logs (`Show More (+N)` / `Show Less`).

---

## 7. Exact Repository Layout (`v1.0`)

```text
src/ai_trading_manager/
  core/config.py                  # pydantic-settings BaseSettings (.env driven)
  db/
    base.py, session.py           # Async SQLAlchemy engine, TimestampMixin, Base
    models/enums.py, workflow.py  # 6 ORM models + PlaybookStatus/PlaybookOutcome enums
    repositories/workflow_repo.py # Async persistence, grading, guardrail & analytics queries
  engine/                         # ZERO LLM, pure decimal.Decimal math only
    correlations.py               # Cross-asset Pearson correlations & co-rally anomalies
    indicators.py                 # 3-base-feed -> 18-TF resampling, 4 tiers, EMA52, MACD, ATR14
    risk_engine.py                # ATR stop floor, event/corr haircuts, MT5 oz_to_lots
    trigger_engine.py             # Single-fire dedup, weekend silence, T-30m / whipsaw lockout
    outcome_grader.py             # 04:43 intraday outcome grading & Net R curve aggregation
  agents/                         # Two-step Gemini grounding + structured JSON outputs
    llm_client.py                 # generate_grounded_news_digest + generate_structured
    news_agent.py, macro_agent.py, sentiment_agent.py
    strategist_agent.py, red_team_agent.py, reviewer_agent.py
    orchestrator.py, scheduler.py # 24h loop & FastAPI lifespan asyncio scheduler
  services/
    market_feed.py                # Twelve Data XAU/USD primary + Yahoo Finance v8 fallback
    economic_calendar.py          # Forex Factory weekly USD XML adapter (6h TTL, MYT)
    dashboard_service.py          # Playbook, metrics, refresh, trigger eval, backfill analytics
  bot/notifier.py                 # Async Telegram HTML Tap-to-Copy formatter & httpx client
  api/v1/dashboard.py             # 12 REST /api/v1/* endpoints
  schemas/                        # Pydantic v2 DTOs (agents, calendar, dashboard, market, scheduler, trigger)
  main.py                         # FastAPI app factory, CORS, lifespan & SQLite backfill check
alembic/versions/                 # 0001_initial_workflow_schema -> 0002_trigger_events -> 0003_playbook_outcomes
frontend/src/                     # Vite + React + Tailwind CSS dual-view workstation
tests/                            # Offline pytest suite (in-memory SQLite + httpx.MockTransport)
```
