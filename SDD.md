# Software Design Document (SDD) — AI Trading Manager

**Version**: 0.2.0 (Phase 1 MVP + 24h Closed-Loop Multi-Agent Gold Workflow Architecture)  
**Architecture Style**: Modular Layered Async Backend (FastAPI + SQLAlchemy 2.0 + Deterministic Quantitative Engine + Structured Multi-Agent Pipeline)

## 1. High-Level Architecture

### 1.1 Layered Core Architecture (Phase 1)

```text
[Client / Telegram Bot / Future Web UI]
                 │
                 ▼
       [FastAPI Routers (api/)]        <-- Pydantic v2 Schemas (schemas/)
                 │
                 ▼
      [Domain Services (services/)]    <-- PnL, Risk/R-Multiple, Position Lifecycle
                 │
                 ▼
     [Repositories (db/repositories/)] <-- Async SQLAlchemy 2.0 Queries
                 │
                 ▼
      [ORM Models (db/models/)]        <-- Alembic Migrations -> SQLite / PostgreSQL
```

### 1.2 24-Hour Closed-Loop Multi-Agent Gold Workflow (Phase 2–3)

The system strictly separates **deterministic calculation & rule engines** (zero LLM cost, `Decimal` math) from **generative AI reasoning nodes** (Pydantic-validated structured JSON outputs).

```mermaid
flowchart TD
    subgraph DeterministicEngine["Deterministic Quantitative & Rule Engine (Zero LLM)"]
        MP["1. Market Pulse Agent<br/>~05:00-05:25<br/>XAU, DXY, Equities, BTC, Oil<br/>Cross-Asset Correlations & Anomalies"]
        CH["3. Chart Agent<br/>~06:23<br/>Multi-TF MACD Zero-Line/Divergence<br/>EMA 52 S/R & ATR"]
        RK["7. Risk Agent<br/>~07:53-08:00<br/>Account Budget + ATR + Correlation<br/>Hard Invalidation & Max Size"]
        TR["8a. Trigger Agent (24/7)<br/>Live Price Watcher<br/>Silent When Unmet"]
    end

    subgraph GenerativeAgents["Generative AI Reasoning Nodes (Structured JSON)"]
        NW["2a. News Agent<br/>~05:33-05:48<br/>Headlines, Calendar, Central Banks"]
        MC["2b. Macro Agent<br/>~05:33-05:48<br/>30Y UST, Rate Futures, DXY"]
        SN["4. Sentiment Agent<br/>~06:34<br/>Discussion, COT, ETF Flows, Price-in"]
        ST["5. Strategist Agent<br/>~06:53-07:00<br/>Today's Playbook (Scenarios A/B/C)"]
        RT["6. Red Team Agent<br/>~07:24-07:42<br/>Bear Case + Past Thesis Audit"]
        RV["8b. Reviewer Agent<br/>Next Day ~04:43-04:52<br/>Post-Mortem Thesis & Execution Audit"]
    end

    KB[("Lesson Learned Rules DB<br/>(lesson_learned_rules)")]
    TG_AM["Telegram Bot (08:00)<br/>AI Morning Briefing"]
    TG_AL["Telegram Bot (Real-Time)<br/>Trade Recommendation Alert"]

    MP -->|"Wake-up + Snapshot"| NW
    MP -->|"Wake-up + Snapshot"| MC
    MP --> CH
    NW --> ST
    MC --> ST
    CH --> ST
    CH --> SN
    SN --> ST

    KB -.->|"Inject Active Rules"| ST
    KB -.->|"Inject Past Thesis / Rules"| RT

    ST -->|"DRAFT -> RED_TEAM_REVIEW"| RT
    RT -->|"REJECTED: Missing Hedge / Logic Flaw<br/>(Loop <= max_rounds)"| ST
    RT -->|"APPROVED"| RK

    RK -->|"RISK_APPROVED -> WATCHING"| TG_AM
    RK -->|"Activate Scenarios A/B/C + Hard Limits"| TR

    TR -->|"Condition Hit -> TRIGGERED"| TG_AL
    TR -->|"No Match -> Stay Silent"| TR

    TG_AL -.->|"Logged Executions & Actuals"| RV
    TR -.->|"End-of-Day Outcome"| RV
    RV -->|"Distill New Rules -> REVIEWED"| KB
    RV -->|"Next Cycle Ready"| MP
```

## 2. Configuration & Database Engine (§2)

- **`src/ai_trading_manager/core/config.py`**: Uses `pydantic_settings.BaseSettings` (`Settings`) loaded from `.env` with sensible local defaults (`DATABASE_URL=sqlite+aiosqlite:///./data/trading_manager.db`, plus Phase 2–3 settings for `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`, `LLM_API_KEY`, `LLM_MODEL`, `WORKFLOW_TIMEZONE=Asia/Shanghai`, `MAX_RED_TEAM_ROUNDS=3`, `DEFAULT_RISK_PCT=0.01`).
- **`src/ai_trading_manager/db/session.py`**: Exposes `create_async_engine`, `async_sessionmaker[AsyncSession]`, and FastAPI dependency `get_db_session()`.
- **`src/ai_trading_manager/db/base.py`**: Declarative `Base` with common `TimestampMixin` (`created_at`, `updated_at` in UTC).

## 3. Database Schema (§3)

### §3.1 `trading_accounts`
| Column | Type | Constraints |
| --- | --- | --- |
| `id` | `Integer` | PK, autoincrement |
| `name` | `String(100)` | Unique, Not Null |
| `broker` | `String(100)` | Not Null (e.g., `Binance`, `IBKR`, `Paper`) |
| `currency` | `String(10)` | Not Null, default `"USD"` |
| `initial_balance` | `Numeric(18, 8)` | Not Null, `>= 0` |
| `current_balance` | `Numeric(18, 8)` | Not Null |
| `is_active` | `Boolean` | Not Null, default `True` |
| `created_at` / `updated_at` | `DateTime(timezone=True)` | Not Null, UTC |

### §3.2 `positions`
| Column | Type | Constraints |
| --- | --- | --- |
| `id` | `Integer` | PK, autoincrement |
| `account_id` | `Integer` | FK -> `trading_accounts.id` (CASCADE), indexed |
| `symbol` | `String(32)` | Not Null, uppercase, indexed |
| `side` | `Enum(PositionSide)` | `LONG` \| `SHORT`, Not Null |
| `status` | `Enum(PositionStatus)` | `OPEN` \| `CLOSED`, Not Null, default `OPEN`, indexed |
| `quantity` | `Numeric(18, 8)` | Not Null, `> 0` |
| `avg_entry_price` | `Numeric(18, 8)` | Not Null, `> 0` |
| `exit_price` | `Numeric(18, 8)` | Nullable |
| `stop_loss` | `Numeric(18, 8)` | Nullable |
| `take_profit` | `Numeric(18, 8)` | Nullable |
| `realized_pnl` | `Numeric(18, 8)` | Not Null, default `0` |
| `total_fees` | `Numeric(18, 8)` | Not Null, default `0` |
| `opened_at` | `DateTime(timezone=True)` | Not Null, UTC |
| `closed_at` | `DateTime(timezone=True)` | Nullable, UTC |

### §3.3 `trade_executions`
| Column | Type | Constraints |
| --- | --- | --- |
| `id` | `Integer` | PK, autoincrement |
| `position_id` | `Integer` | FK -> `positions.id` (CASCADE), indexed |
| `action` | `Enum(ExecutionAction)` | `ENTRY` \| `SCALE_IN` \| `PARTIAL_EXIT` \| `EXIT` |
| `price` | `Numeric(18, 8)` | Not Null, `> 0` |
| `quantity` | `Numeric(18, 8)` | Not Null, `> 0` |
| `fee` | `Numeric(18, 8)` | Not Null, default `0` |
| `executed_at` | `DateTime(timezone=True)` | Not Null, UTC |
| `notes` | `Text` | Nullable |

### §3.4 `journal_entries`
| Column | Type | Constraints |
| --- | --- | --- |
| `id` | `Integer` | PK, autoincrement |
| `account_id` | `Integer` | FK -> `trading_accounts.id` (CASCADE), indexed |
| `position_id` | `Integer` | FK -> `positions.id` (SET NULL), Nullable, indexed |
| `symbol` | `String(32)` | Not Null, uppercase, indexed |
| `strategy_tag` | `String(64)` | Nullable, indexed |
| `market_regime` | `String(32)` | Nullable (e.g., `TRENDING`, `RANGING`, `VOLATILE`) |
| `thesis` | `Text` | Not Null |
| `review` | `Text` | Nullable |
| `emotion` | `String(32)` | Nullable |
| `adherence_score` | `Integer` | Nullable (`1..5`) |
| `mistake_tags` | `JSON` | List of strings, default `[]` |
| `created_at` / `updated_at` | `DateTime(timezone=True)` | Not Null, UTC |

### §3.5 `market_pulse_snapshots` (Phase 2)
| Column | Type | Constraints |
| --- | --- | --- |
| `id` | `Integer` | PK, autoincrement |
| `trading_date` | `Date` | Not Null, indexed |
| `symbol` | `String(32)` | Not Null, default `"XAUUSD"`, indexed |
| `asset_prices` | `JSON` | Decimal-serialized map (`XAUUSD`, `DXY`, `SPX`, `BTCUSD`, `USOIL`) |
| `corr_xau_dxy` | `Numeric(18, 8)` | Not Null (`-1..1`) |
| `corr_xau_btc` | `Numeric(18, 8)` | Not Null (`-1..1`) |
| `corr_xau_equities` | `Numeric(18, 8)` | Not Null (`-1..1`) |
| `anomaly_detected` | `Boolean` | Not Null, default `False` |
| `anomaly_tags` | `JSON` | List of strings (e.g., `["GOLD_DXY_CO_RALLY"]`), default `[]` |
| `scanned_at` | `DateTime(timezone=True)` | Not Null, UTC |

### §3.6 `agent_analysis_reports` (Phase 2)
| Column | Type | Constraints |
| --- | --- | --- |
| `id` | `Integer` | PK, autoincrement |
| `trading_date` | `Date` | Not Null, indexed |
| `symbol` | `String(32)` | Not Null, default `"XAUUSD"`, indexed |
| `agent_type` | `Enum(AgentType)` | `NEWS` \| `MACRO` \| `CHART` \| `SENTIMENT`, Not Null, indexed |
| `summary` | `Text` | Not Null |
| `bias` | `String(16)` | Not Null (`BULLISH` \| `BEARISH` \| `NEUTRAL`) |
| `payload` | `JSON` | Validated agent-specific structured JSON (e.g., MACD/EMA52 levels, Price-in score) |
| `is_deterministic` | `Boolean` | Not Null (`True` for `CHART`, `False` for LLM analysts) |
| `created_at` | `DateTime(timezone=True)` | Not Null, UTC |

### §3.7 `daily_playbooks` (Phase 2–3)
| Column | Type | Constraints |
| --- | --- | --- |
| `id` | `Integer` | PK, autoincrement |
| `account_id` | `Integer` | FK -> `trading_accounts.id` (CASCADE), indexed |
| `trading_date` | `Date` | Not Null, indexed (unique with `account_id`, `symbol`) |
| `symbol` | `String(32)` | Not Null, default `"XAUUSD"`, indexed |
| `status` | `Enum(PlaybookStatus)` | `DRAFT` \| `RED_TEAM_REVIEW` \| `REJECTED` \| `RISK_APPROVED` \| `WATCHING` \| `TRIGGERED` \| `REVIEWED` \| `FAILED`, Not Null, indexed |
| `revision_round` | `Integer` | Not Null, default `1` |
| `thesis_summary` | `Text` | Not Null |
| `scenarios_json` | `JSON` | Structured Scenario A (Breakout), B (Pullback), C (Breakdown) & hedging branches |
| `invalidation_level` | `Numeric(18, 8)` | Nullable until `RISK_APPROVED` |
| `max_position_size` | `Numeric(18, 8)` | Nullable until `RISK_APPROVED` |
| `atr_value` | `Numeric(18, 8)` | Nullable until `RISK_APPROVED` |
| `briefing_sent_at` | `DateTime(timezone=True)` | Nullable, UTC |
| `created_at` / `updated_at` | `DateTime(timezone=True)` | Not Null, UTC |

### §3.8 `red_team_reviews` (Phase 3)
| Column | Type | Constraints |
| --- | --- | --- |
| `id` | `Integer` | PK, autoincrement |
| `playbook_id` | `Integer` | FK -> `daily_playbooks.id` (CASCADE), indexed |
| `revision_round` | `Integer` | Not Null |
| `verdict` | `Enum(RedTeamVerdict)` | `APPROVED` \| `REJECTED`, Not Null |
| `bear_case_summary` | `Text` | Not Null |
| `flaws_found` | `JSON` | List of identified vulnerabilities/blind spots |
| `required_hedges` | `JSON` | List of mandatory hedge/branch additions (e.g., DXY spike rule) |
| `referenced_lesson_ids` | `JSON` | List of `lesson_learned_rules.id` referenced during audit |
| `created_at` | `DateTime(timezone=True)` | Not Null, UTC |

### §3.9 `trigger_events` (Phase 3)
| Column | Type | Constraints |
| --- | --- | --- |
| `id` | `Integer` | PK, autoincrement |
| `playbook_id` | `Integer` | FK -> `daily_playbooks.id` (CASCADE), indexed |
| `scenario_code` | `String(16)` | Not Null (`A` \| `B` \| `C` \| `HEDGE` \| `INVALIDATION`) |
| `direction` | `String(16)` | Not Null (`LONG` \| `SHORT` \| `REDUCE` \| `FLAT`) |
| `trigger_price` | `Numeric(18, 8)` | Not Null |
| `invalidation_level` | `Numeric(18, 8)` | Not Null |
| `max_position_size` | `Numeric(18, 8)` | Not Null |
| `rule_matched` | `String(255)` | Not Null (deterministic rule expression that fired) |
| `notified_at` | `DateTime(timezone=True)` | Nullable, UTC |
| `triggered_at` | `DateTime(timezone=True)` | Not Null, UTC |

### §3.10 `lesson_learned_rules` (Phase 3)
| Column | Type | Constraints |
| --- | --- | --- |
| `id` | `Integer` | PK, autoincrement |
| `source_playbook_id` | `Integer` | FK -> `daily_playbooks.id` (SET NULL), Nullable, indexed |
| `symbol` | `String(32)` | Not Null, default `"XAUUSD"`, indexed |
| `category` | `String(32)` | Not Null (`THESIS` \| `TIMING` \| `SIZING` \| `EXECUTION` \| `MACRO`) |
| `rule_text` | `Text` | Not Null (concise directive injected into Strategist & Red Team) |
| `confidence_weight` | `Integer` | Not Null, default `1` (`1..5`) |
| `is_active` | `Boolean` | Not Null, default `True`, indexed |
| `created_at` / `updated_at` | `DateTime(timezone=True)` | Not Null, UTC |

## 4. Domain Calculation Rules (§4)

### §4.1 PnL & Portfolio Metrics (Phase 1)
- **Long Realized PnL**: `(exit_price - avg_entry_price) * closed_qty - total_fees`
- **Short Realized PnL**: `(avg_entry_price - exit_price) * closed_qty - total_fees`
- **R-Multiple (when `stop_loss` is set)**:
  - Risk per unit = `abs(avg_entry_price - stop_loss)`
  - `R = realized_pnl / (risk_per_unit * total_qty)` (guard against division by zero)
- **Win Rate**: `winning_closed_positions / total_closed_positions` (`realized_pnl > 0`).

### §4.2 Deterministic Quantitative, Technical & Risk Rules (Phase 2–3)
All rules below run in deterministic Python modules (`engine/`) with **zero LLM involvement** and `Decimal` outputs:
- **Cross-Asset Correlation & Anomaly Detection (Market Pulse)**:
  - Compute rolling Pearson correlation over configurable window (e.g., 20-day / 24h intraday returns) for `XAU×DXY`, `XAU×BTC`, `XAU×SPX`.
  - Flag `GOLD_DXY_CO_RALLY` when both `XAUUSD` and `DXY` exceed positive return thresholds or rolling `corr_xau_dxy > +0.35` (inverse regime break).
- **Multi-Timeframe Technicals (Chart Agent)**:
  - Compute indicators across configured timeframes (e.g., `15m`, `1H`, `4H`, `1D`):
    - **MACD (12, 26, 9)**: Detect zero-line golden/death crosses (`macd_line` crossing `signal_line` near/above/below zero) and regular/hidden bullish/bearish divergences against swing highs/lows.
    - **EMA 52**: Compute EMA 52 per timeframe as dynamic key support/resistance and trend regime anchor (`price > EMA52` bullish structure; `price < EMA52` bearish structure).
    - **ATR (14)**: Volatility baseline for stop-loss and position sizing.
- **Deterministic Risk Sizing (Risk Agent)**:
  - `risk_budget = account.current_balance * risk_pct`
  - `stop_distance = max(abs(planned_entry - invalidation_level), atr_multiplier * atr_14)`
  - `raw_max_size = risk_budget / stop_distance` (guard against division by zero)
  - `max_position_size = raw_max_size * correlation_haircut` (where `correlation_haircut` reduces sizing, e.g., `0.70`, if anomaly/crowding flags are active).
  - Hard invariant: LLM agents may propose candidate levels, but `RiskAgent` deterministically computes and locks `invalidation_level` and `max_position_size`.

## 5. API Surface (§5)

### §5.1 Phase 1 Core Endpoints
- `GET /health` — App & DB health check
- `POST /api/v1/accounts`, `GET /api/v1/accounts`, `GET /api/v1/accounts/{id}`
- `POST /api/v1/positions`, `GET /api/v1/positions`, `GET /api/v1/positions/{id}`, `PATCH /api/v1/positions/{id}`, `POST /api/v1/positions/{id}/close`
- `POST /api/v1/positions/{id}/executions`, `GET /api/v1/positions/{id}/executions`
- `POST /api/v1/journal`, `GET /api/v1/journal`, `PATCH /api/v1/journal/{id}`, `DELETE /api/v1/journal/{id}`
- `GET /api/v1/accounts/{id}/summary` — Portfolio & journal summary metrics

### §5.2 Phase 2–3 Multi-Agent Workflow Endpoints
- `GET /api/v1/playbooks`, `GET /api/v1/playbooks/{id}`, `POST /api/v1/playbooks/run` (manual trigger for testing/ops)
- `GET /api/v1/playbooks/{id}/reviews` — Red Team audit history & rejection rounds
- `GET /api/v1/playbooks/{id}/triggers` — Triggered 24/7 rule events
- `GET /api/v1/market-pulse/latest` — Latest cross-asset correlation & anomaly snapshot
- `GET /api/v1/lessons`, `PATCH /api/v1/lessons/{id}` (enable/disable or tune confidence weight)

## 6. Daily Playbook State Machine & Structured Agent Contracts (§6)

### §6.1 Daily Playbook State Machine

```mermaid
stateDiagram-v2
    [*] --> DRAFT : Strategist synthesizes reports + active lessons
    DRAFT --> RED_TEAM_REVIEW : Submit for adversarial audit

    RED_TEAM_REVIEW --> REJECTED : Red Team finds logic/hedge flaw
    REJECTED --> DRAFT : Strategist rewrites & appends hedge (round < max_rounds)
    REJECTED --> FAILED : Exceeds max_rounds (escalate alert)

    RED_TEAM_REVIEW --> RISK_APPROVED : Red Team approves + Risk Agent locks limits
    RISK_APPROVED --> WATCHING : 08:00 Telegram Morning Briefing dispatched

    WATCHING --> TRIGGERED : 24/7 Trigger Engine hits Scenario A/B/C or Risk rule
    TRIGGERED --> WATCHING : Partial/hedge trigger (playbook still active)
    TRIGGERED --> REVIEWED : Next-day Reviewer audits & updates Lessons DB
    WATCHING --> REVIEWED : No scenario triggered; Reviewer logs EOD audit

    REVIEWED --> [*]
    FAILED --> [*]
```

### §6.2 Core Structured JSON Contracts (Pydantic v2 DTOs)

All deterministic engine outputs and generative agent outputs must use strictly typed Pydantic v2 models (`mypy --strict` compliant, `Decimal` for all prices/levels/sizes, zero untyped `dict[str, Any]` across boundaries):

```python
# Conceptual schema contracts in src/ai_trading_manager/schemas/workflow.py

class MarketPulseOutput(BaseModel):
    trading_date: date
    symbol: str = "XAUUSD"
    asset_prices: dict[str, Decimal]   # XAUUSD, DXY, SPX, BTCUSD, USOIL
    corr_xau_dxy: Decimal
    corr_xau_btc: Decimal
    corr_xau_equities: Decimal
    anomaly_detected: bool
    anomaly_tags: list[str]            # e.g., ["GOLD_DXY_CO_RALLY"]

class ChartTechnicalsOutput(BaseModel):
    symbol: str = "XAUUSD"
    timeframes: list[str]              # e.g., ["15m", "1H", "4H", "1D"]
    macd_zero_line_signals: list[str]  # golden/death cross & divergences
    ema52_levels: dict[str, Decimal]   # timeframe -> EMA 52 price level
    key_support: list[Decimal]
    key_resistance: list[Decimal]
    atr_14: Decimal

class AnalystReportOutput(BaseModel):
    agent_type: Literal["NEWS", "MACRO", "CHART", "SENTIMENT"]
    summary: str
    bias: Literal["BULLISH", "BEARISH", "NEUTRAL"]
    catalysts: list[str] = []
    price_in_score: int | None = None  # 1..100 for SENTIMENT crowding risk
    is_deterministic: bool

class ScenarioBranch(BaseModel):
    code: Literal["A", "B", "C", "HEDGE"]
    name: str                          # e.g., "Breakout", "Pullback", "Breakdown"
    condition_expr: str                # Machine-evaluable rule, e.g., "XAUUSD >= 2745.00"
    action: Literal["LONG", "SHORT", "WAIT_CONFIRM", "REDUCE", "FLAT"]
    trigger_price: Decimal
    confirmation_note: str
    hedge_rule: str | None = None      # e.g., "If DXY > 105.20 -> reduce size 50%"

class DailyPlaybookDraft(BaseModel):
    trading_date: date
    symbol: str = "XAUUSD"
    thesis_summary: str
    scenarios: list[ScenarioBranch]    # Must include A, B, and C
    candidate_invalidation: Decimal
    applied_lesson_ids: list[int]

class RedTeamAuditOutput(BaseModel):
    verdict: Literal["APPROVED", "REJECTED"]
    bear_case_summary: str
    flaws_found: list[str]
    required_hedges: list[str]
    referenced_lesson_ids: list[int]

class RiskCalibrationOutput(BaseModel):
    invalidation_level: Decimal        # Deterministic hard stop / invalidation
    max_position_size: Decimal         # Deterministic cap in symbol units
    atr_value: Decimal
    correlation_haircut: Decimal       # 0 < haircut <= 1

class TriggerAlertPayload(BaseModel):
    playbook_id: int
    scenario_code: Literal["A", "B", "C", "HEDGE", "INVALIDATION"]
    direction: Literal["LONG", "SHORT", "REDUCE", "FLAT"]
    trigger_price: Decimal
    invalidation_level: Decimal
    max_position_size: Decimal
    rule_matched: str

class LessonCandidate(BaseModel):
    category: Literal["THESIS", "TIMING", "SIZING", "EXECUTION", "MACRO"]
    rule_text: str
    confidence_weight: int = Field(default=1, ge=1, le=5)

class ReviewerPostMortemOutput(BaseModel):
    thesis_accuracy_score: int = Field(ge=1, le=5)
    timing_assessment: str
    sizing_assessment: str
    execution_deviation: str
    new_lessons: list[LessonCandidate]
```

## 7. Module Layout & Dependency Boundaries (§7 — Phase 2+)

To preserve strict Phase 1 layering (`api -> services -> repositories -> models`) and prevent circular imports:

- `src/ai_trading_manager/engine/`: Pure deterministic quantitative & rule modules (**zero LLM calls, zero ORM/DB imports**, `Decimal` math only; depends solely on `schemas/` and stdlib):
  - `market_pulse.py`: Cross-asset data fetch adapter, rolling correlations, and anomaly detector.
  - `chart_indicators.py`: Multi-timeframe MACD (zero-line cross/divergence), EMA 52, and ATR calculations.
  - `risk_engine.py`: Account budget, ATR, and correlation-adjusted sizing + hard invalidation lock.
  - `trigger_engine.py`: 24/7 silent price watcher evaluating `WATCHING` playbook Scenario A/B/C rules with cooldown/deduplication.
- `src/ai_trading_manager/agents/`: Generative AI reasoning nodes behind a provider-agnostic async structured-JSON LLM client (`llm_client.py`):
  - `news_agent.py`, `macro_agent.py`, `sentiment_agent.py`
  - `strategist_agent.py`, `red_team_agent.py`, `reviewer_agent.py`
  - `orchestrator.py`: Playbook state machine coordinator calling `engine/` for deterministic math, `services/` for Phase 1 account/position/journal state, and `db/repositories/workflow_repo.py` for persistence.
  - `scheduler.py`: Async cron/window scheduler driving the 24-hour timeline.
- `src/ai_trading_manager/bot/`: Async Telegram Bot command handlers (`/positions`, `/journal`, `/summary`) and notification dispatchers (08:00 Morning Briefing & real-time Trigger Trade Alerts) calling `services/` directly (never raw SQL or ORM models).
