# Phase 1 Vertical Slices — AI Trading Manager (MVP)

This document breaks **Phase 1 (Database Schema, Trade Journal & Position Models + FastAPI Backend)** into 6 small, testable vertical slices following `antigravity-github-sdlc`.

> **Workflow Reminder**:
> 1. Log each slice as a GitHub Issue using `.github/ISSUE_TEMPLATE/vertical-slice.yml`.
> 2. Branch from `develop` using `feat/<issue-id>-<short-slug>`.
> 3. Run **one slice per fresh Antigravity session** to avoid context drift.
> 4. Pass `ruff check .`, `ruff format --check .`, `mypy src`, and `pytest` before committing.
> 5. Self-review `git diff`, open PR -> `develop` (`Closes #<id>`), and **Squash & Merge**.

---

## Slice Overview

| # | Slice ID | Branch Name | SDD / SRS Ref | Status |
| --- | --- | --- | --- | --- |
| 1 | `slice-1-core-config-db-engine` | `feat/1-core-config-db-engine` | SRS FR-1.6; SDD §2, §5 | [ ] Pending |
| 2 | `slice-2-db-schema-alembic` | `feat/2-db-schema-alembic` | SRS §2, NFR-1..3; SDD §3.1–§3.4 | [ ] Pending |
| 3 | `slice-3-account-crud-api` | `feat/3-account-crud-api` | SRS FR-1.1; SDD §3.1, §5 | [ ] Pending |
| 4 | `slice-4-position-lifecycle-pnl` | `feat/4-position-lifecycle-pnl` | SRS FR-1.2, FR-1.3; SDD §3.2–§3.3, §4 | [ ] Pending |
| 5 | `slice-5-trade-journal-api` | `feat/5-trade-journal-api` | SRS FR-1.4; SDD §3.4, §5 | [ ] Pending |
| 6 | `slice-6-portfolio-summary-metrics` | `feat/6-portfolio-summary-metrics` | SRS FR-1.5; SDD §4, §5 | [ ] Pending |

---

## Slice 1: Core Config, Async DB Engine & `/health` Endpoint

- **GitHub Issue Title**: `[Slice] Core settings, async SQLAlchemy engine, and /health endpoint`
- **Branch**: `feat/1-core-config-db-engine`
- **SDD / SRS Reference**: SRS FR-1.6, NFR-4; SDD §2, §5
- **Target Files**:
  - `src/ai_trading_manager/core/__init__.py`
  - `src/ai_trading_manager/core/config.py`
  - `src/ai_trading_manager/db/__init__.py`
  - `src/ai_trading_manager/db/base.py`
  - `src/ai_trading_manager/db/session.py`
  - `src/ai_trading_manager/main.py`
  - `tests/conftest.py`
  - `tests/test_health.py`
- **Expected Inputs / Outputs**:
  - `Settings` loaded via `pydantic-settings` from `.env` (no hardcoded secrets).
  - `GET /health` -> `200 OK` with `{"status": "ok", "database": "connected"}`.
- **Acceptance Criteria**:
  - [ ] `get_db_session()` yields an `AsyncSession` and closes cleanly.
  - [ ] `tests/conftest.py` provides an isolated async in-memory SQLite session and FastAPI `AsyncClient` fixture.
  - [ ] `GET /health` passes integration test.
  - [ ] `ruff check .`, `ruff format --check .`, `mypy src`, `pytest` all pass.
- **Scoped Antigravity Prompt**:
  > Read `AGENTS.md` and `SDD.md §2`. Implement Slice 1 (`slice-1-core-config-db-engine`) in the exact target files listed in `docs/PHASE1_VERTICAL_SLICES.md`. Add `tests/conftest.py` and `tests/test_health.py`, then run `ruff check .`, `mypy src`, and `pytest`.

---

## Slice 2: Database Schema (ORM Models) & Initial Alembic Migration

- **GitHub Issue Title**: `[Slice] SQLAlchemy 2.0 ORM models and initial Alembic migration`
- **Branch**: `feat/2-db-schema-alembic`
- **SDD / SRS Reference**: SRS §2, NFR-1, NFR-2, NFR-3; SDD §3.1–§3.4
- **Target Files**:
  - `src/ai_trading_manager/db/models/__init__.py`
  - `src/ai_trading_manager/db/models/enums.py` (`PositionSide`, `PositionStatus`, `ExecutionAction`)
  - `src/ai_trading_manager/db/models/account.py` (`TradingAccount`)
  - `src/ai_trading_manager/db/models/position.py` (`Position`, `TradeExecution`)
  - `src/ai_trading_manager/db/models/journal.py` (`JournalEntry`)
  - `alembic.ini`
  - `alembic/env.py`
  - `alembic/versions/0001_initial_schema.py`
  - `tests/test_models.py`
- **Expected Inputs / Outputs**:
  - Four tables created via ORM & Alembic: `trading_accounts`, `positions`, `trade_executions`, `journal_entries`.
  - All monetary/price/quantity columns use `Numeric(18, 8)` mapped to `decimal.Decimal`.
- **Acceptance Criteria**:
  - [ ] Foreign keys & cascade rules match SDD §3 (`positions -> trading_accounts`, `trade_executions -> positions`, `journal_entries -> trading_accounts / positions`).
  - [ ] `alembic upgrade head` and `alembic downgrade base` succeed cleanly against SQLite.
  - [ ] `tests/test_models.py` verifies table creation, relationships, `Decimal` precision, and UTC timestamps.
  - [ ] `ruff check .`, `ruff format --check .`, `mypy src`, `pytest` all pass.
- **Scoped Antigravity Prompt**:
  > Read `AGENTS.md` and `SDD.md §3`. Implement Slice 2 (`slice-2-db-schema-alembic`): ORM models, enums, Alembic async setup, initial migration, and `tests/test_models.py`. Enforce `Decimal` (`Numeric(18, 8)`) and UTC timestamps. Run all verify commands.

---

## Slice 3: Trading Account CRUD API

- **GitHub Issue Title**: `[Slice] TradingAccount repository, service, schemas, and FastAPI endpoints`
- **Branch**: `feat/3-account-crud-api`
- **SDD / SRS Reference**: SRS FR-1.1; SDD §3.1, §5
- **Target Files**:
  - `src/ai_trading_manager/schemas/account.py`
  - `src/ai_trading_manager/db/repositories/account_repo.py`
  - `src/ai_trading_manager/services/account_service.py`
  - `src/ai_trading_manager/api/v1/accounts.py`
  - `src/ai_trading_manager/main.py` (register router)
  - `tests/test_accounts_api.py`
- **Expected Inputs / Outputs**:
  - `POST /api/v1/accounts` -> `201 Created` (rejects duplicate `name` with `409 Conflict`, negative `initial_balance` with `422`).
  - `GET /api/v1/accounts` -> `200 OK` list of accounts.
  - `GET /api/v1/accounts/{id}` -> `200 OK` or `404 Not Found`.
- **Acceptance Criteria**:
  - [ ] Strict layering (`api -> services -> repositories -> models`).
  - [ ] Duplicate name and invalid balance edge cases covered in `tests/test_accounts_api.py`.
  - [ ] `ruff check .`, `ruff format --check .`, `mypy src`, `pytest` all pass.

---

## Slice 4: Position Lifecycle, Executions & Decimal PnL Engine

- **GitHub Issue Title**: `[Slice] Position lifecycle, trade executions, and Decimal PnL/R-multiple calculations`
- **Branch**: `feat/4-position-lifecycle-pnl`
- **SDD / SRS Reference**: SRS FR-1.2, FR-1.3, NFR-1; SDD §3.2, §3.3, §4, §5
- **Target Files**:
  - `src/ai_trading_manager/schemas/position.py`
  - `src/ai_trading_manager/db/repositories/position_repo.py`
  - `src/ai_trading_manager/services/pnl.py` (pure `Decimal` calculation functions)
  - `src/ai_trading_manager/services/position_service.py`
  - `src/ai_trading_manager/api/v1/positions.py`
  - `src/ai_trading_manager/main.py` (register router)
  - `tests/test_pnl.py`
  - `tests/test_positions_api.py`
- **Expected Inputs / Outputs**:
  - Open position (`POST /api/v1/positions`) creates `Position` + initial `ENTRY` `TradeExecution`.
  - Update SL/TP (`PATCH /api/v1/positions/{id}`).
  - Add execution (`POST /api/v1/positions/{id}/executions`) updates average entry price, remaining quantity, and fees.
  - Close position (`POST /api/v1/positions/{id}/close`) sets `status=CLOSED`, `closed_at`, computes `realized_pnl`, and updates `TradingAccount.current_balance`.
- **Acceptance Criteria**:
  - [ ] Pure unit tests in `tests/test_pnl.py` cover LONG/SHORT PnL, fees, partial exits, R-multiple, and zero-risk division guard.
  - [ ] Closing an already-closed position returns `409 Conflict`.
  - [ ] Zero `float` usage in financial math.
  - [ ] `ruff check .`, `ruff format --check .`, `mypy src`, `pytest` all pass.

---

## Slice 5: Trade Journal CRUD & Filtering

- **GitHub Issue Title**: `[Slice] Structured trade journal CRUD and multi-filter query API`
- **Branch**: `feat/5-trade-journal-api`
- **SDD / SRS Reference**: SRS FR-1.4; SDD §3.4, §5
- **Target Files**:
  - `src/ai_trading_manager/schemas/journal.py`
  - `src/ai_trading_manager/db/repositories/journal_repo.py`
  - `src/ai_trading_manager/services/journal_service.py`
  - `src/ai_trading_manager/api/v1/journal.py`
  - `src/ai_trading_manager/main.py` (register router)
  - `tests/test_journal_api.py`
- **Expected Inputs / Outputs**:
  - `POST /api/v1/journal`, `GET /api/v1/journal?symbol=&strategy_tag=&position_id=&from_date=&to_date=`, `PATCH /api/v1/journal/{id}`, `DELETE /api/v1/journal/{id}`.
  - Validates `adherence_score` is within `1..5` when provided.
- **Acceptance Criteria**:
  - [ ] Linking to a non-existent `account_id` or `position_id` returns `404 Not Found`.
  - [ ] Filtering by symbol, strategy tag, and date range works accurately.
  - [ ] `ruff check .`, `ruff format --check .`, `mypy src`, `pytest` all pass.

---

## Slice 6: Portfolio & Journal Summary Metrics

- **GitHub Issue Title**: `[Slice] Account portfolio & journal analytics summary endpoint`
- **Branch**: `feat/6-portfolio-summary-metrics`
- **SDD / SRS Reference**: SRS FR-1.5; SDD §4, §5
- **Target Files**:
  - `src/ai_trading_manager/schemas/analytics.py`
  - `src/ai_trading_manager/services/analytics_service.py`
  - `src/ai_trading_manager/api/v1/accounts.py` (add `GET /api/v1/accounts/{id}/summary`)
  - `tests/test_analytics_api.py`
- **Expected Inputs / Outputs**:
  - `GET /api/v1/accounts/{id}/summary` returns:
    - `open_positions_count`, `closed_positions_count`, `win_rate` (`Decimal` or `None` if 0 closed trades), `total_realized_pnl`, `total_fees`, `journal_entries_count`.
- **Acceptance Criteria**:
  - [ ] Empty account (0 trades) returns zeros and `win_rate: null` without division-by-zero errors.
  - [ ] Mixed winning/losing closed positions compute exact `Decimal` totals and win rate.
  - [ ] `ruff check .`, `ruff format --check .`, `mypy src`, `pytest` all pass.

---

## Phase 1 → Phase 2+ Interface Handoff Contract

Slices 1–6 establish the clean async persistence, `Decimal` math, and service boundaries consumed by Phase 2–3 `engine/`, `agents/`, and `bot/` without refactoring Phase 1 internals:

| Phase 1 Artifact | Consumed By (Phase 2–3) | Interface Contract |
| --- | --- | --- |
| `services/account_service.py` (`current_balance`) | `engine/risk_engine.py` (Slice 9), `bot/handlers.py` (Slice 7) | Supplies `Decimal` account equity for deterministic ATR/correlation position sizing. |
| `services/position_service.py` & `trade_executions` | `agents/reviewer_agent.py` (Slice 12), `bot/handlers.py` (Slice 7) | Supplies actual fills, entry/exit prices, and realized PnL for next-day execution-deviation audits. |
| `services/journal_service.py` (`thesis`, `mistake_tags`) | `agents/red_team_agent.py` (Slice 10), `agents/reviewer_agent.py` (Slice 12) | Supplies historical trade theses and mistake patterns alongside `lesson_learned_rules`. |
| `services/pnl.py` (pure `Decimal` math pattern) | `engine/` modules (Slices 8, 9, 11) | Establishes the zero-IO, zero-LLM, `Decimal`-only calculation standard with isolated unit tests. |
| `db/base.py` & `alembic/` async setup | Slices 8–12 workflow migrations | Enables additive, reversible Alembic migrations (`0002`..`0006`) on both SQLite and PostgreSQL. |

---

## Phase 2 & Phase 3 Vertical Slices — 24-Hour Closed-Loop Multi-Agent Gold Workflow

After completing Phase 1 (`v0.1.0` MVP), the 24-hour multi-agent gold workflow is delivered in 6 incremental, end-to-end testable vertical slices (Slices 7–12). Each slice ships with isolated `pytest` tests using deterministic fakes/mocks for external APIs, Telegram, and LLM providers.

### Extended Slice Overview

| # | Phase | Slice ID | Branch Name | SDD / SRS Ref | Status |
| --- | --- | --- | --- | --- | --- |
| 7 | Phase 2 | `slice-7-telegram-bot-base` | `feat/7-telegram-bot-base` | SRS FR-2.7; SDD §7 | [ ] Pending |
| 8 | Phase 2 | `slice-8-market-pulse-chart-engine` | `feat/8-market-pulse-chart-engine` | SRS FR-2.1, FR-2.3, NFR-6; SDD §3.5–§3.6, §4.2 | [ ] Pending |
| 9 | Phase 2 | `slice-9-analyst-strategist-briefing` | `feat/9-analyst-strategist-briefing` | SRS FR-2.2, FR-2.4, FR-2.5, FR-2.7; SDD §3.7, §4.2, §6.2 | [ ] Pending |
| 10 | Phase 3 | `slice-10-red-team-feedback-loop` | `feat/10-red-team-feedback-loop` | SRS FR-2.6, NFR-8; SDD §3.8, §6.1–§6.2 | [ ] Pending |
| 11 | Phase 3 | `slice-11-trigger-engine-24x7` | `feat/11-trigger-engine-24x7` | SRS FR-2.8, NFR-6, NFR-7; SDD §3.9, §6.1 | [ ] Pending |
| 12 | Phase 3 | `slice-12-reviewer-lessons-loop` | `feat/12-reviewer-lessons-loop` | SRS FR-2.9, FR-2.10; SDD §3.10, §5.2, §6.1 | [ ] Pending |

---

## Slice 7: Telegram Bot Base & Notification Dispatcher (Phase 2)

- **GitHub Issue Title**: `[Slice] Async Telegram Bot command handlers and structured notification dispatcher`
- **Branch**: `feat/7-telegram-bot-base`
- **SDD / SRS Reference**: SRS FR-2.7, NFR-4; SDD §2, §7
- **Target Files**:
  - `src/ai_trading_manager/core/config.py` (add `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`)
  - `src/ai_trading_manager/bot/__init__.py`
  - `src/ai_trading_manager/bot/notifier.py` (async Morning Briefing & Trade Alert formatters/sender)
  - `src/ai_trading_manager/bot/handlers.py` (`/positions`, `/journal`, `/summary` calling `services/`)
  - `tests/test_bot_notifier.py`
- **Expected Inputs / Outputs**:
  - Telegram commands delegate directly to Phase 1 `services/` (no duplicated SQL or PnL math).
  - `TelegramNotifier.send_morning_briefing(...)` and `send_trade_alert(...)` format clean Markdown messages with injectable transport for offline testing.
- **Acceptance Criteria**:
  - [ ] Bot handlers never import ORM models or write raw SQL directly.
  - [ ] Unit tests verify message formatting and error handling with mocked `python-telegram-bot` client.
  - [ ] `ruff check .`, `ruff format --check .`, `mypy src`, `pytest` all pass.

---

## Slice 8: Deterministic Market Pulse & Multi-Timeframe Chart Engine (Phase 2)

- **GitHub Issue Title**: `[Slice] Deterministic cross-asset Market Pulse scanner and multi-TF MACD/EMA52 Chart Engine`
- **Branch**: `feat/8-market-pulse-chart-engine`
- **SDD / SRS Reference**: SRS FR-2.1, FR-2.3, NFR-1, NFR-6; SDD §3.5–§3.6, §4.2, §5.2
- **Target Files**:
  - `src/ai_trading_manager/db/models/workflow.py` (`MarketPulseSnapshot`, `AgentAnalysisReport`, `AgentType`)
  - `alembic/versions/0002_market_pulse_and_reports.py`
  - `src/ai_trading_manager/schemas/market_pulse.py`
  - `src/ai_trading_manager/engine/__init__.py`
  - `src/ai_trading_manager/engine/market_pulse.py` (cross-asset correlations `XAU×DXY`, `XAU×BTC`, `XAU×Equities` + anomaly detection)
  - `src/ai_trading_manager/engine/chart_indicators.py` (multi-TF MACD zero-line cross/divergence, EMA 52 S/R, ATR)
  - `src/ai_trading_manager/db/repositories/workflow_repo.py`
  - `src/ai_trading_manager/api/v1/market_pulse.py` (`GET /api/v1/market-pulse/latest`)
  - `tests/test_market_pulse.py`
  - `tests/test_chart_indicators.py`
- **Expected Inputs / Outputs**:
  - Given OHLCV candles for `XAUUSD`, `DXY`, `SPX`, `BTCUSD`, `USOIL`, computes deterministic `Decimal` correlations, detects `GOLD_DXY_CO_RALLY` divergence, and persists `MarketPulseSnapshot`.
  - Computes multi-timeframe MACD zero-line crosses/divergences, EMA 52 key levels, and ATR (14) and persists `AgentAnalysisReport(agent_type=CHART, is_deterministic=True)`.
- **Acceptance Criteria**:
  - [ ] Zero LLM calls in `engine/`; 100% deterministic `Decimal` outputs.
  - [ ] Unit tests verify `GOLD_DXY_CO_RALLY` detection, MACD zero-line golden/death cross + divergence detection, and EMA 52 levels.
  - [ ] `alembic upgrade head` and `alembic downgrade -1` succeed cleanly.
  - [ ] `ruff check .`, `ruff format --check .`, `mypy src`, `pytest` all pass.

---

## Slice 9: Parallel Analysts, Strategist Playbook, Deterministic Risk Sizing & 08:00 Briefing (Phase 2)

- **GitHub Issue Title**: `[Slice] News/Macro/Sentiment analysts, Strategist A/B/C playbook, deterministic Risk Agent, and 08:00 Telegram briefing`
- **Branch**: `feat/9-analyst-strategist-briefing`
- **SDD / SRS Reference**: SRS FR-2.2, FR-2.4, FR-2.5, FR-2.7, NFR-6, NFR-8; SDD §3.7, §4.2, §5.2, §6.2
- **Target Files**:
  - `src/ai_trading_manager/db/models/workflow.py` (add `DailyPlaybook`, `PlaybookStatus`)
  - `alembic/versions/0003_daily_playbooks.py`
  - `src/ai_trading_manager/schemas/workflow.py` (`ScenarioBranch`, `DailyPlaybookDraft`, `RiskCalibrationOutput`)
  - `src/ai_trading_manager/engine/risk_engine.py` (account budget + ATR + correlation haircut -> hard invalidation & max size)
  - `src/ai_trading_manager/agents/__init__.py`
  - `src/ai_trading_manager/agents/llm_client.py` (provider-agnostic async structured-JSON client protocol)
  - `src/ai_trading_manager/agents/news_agent.py`
  - `src/ai_trading_manager/agents/macro_agent.py`
  - `src/ai_trading_manager/agents/sentiment_agent.py`
  - `src/ai_trading_manager/agents/strategist_agent.py`
  - `src/ai_trading_manager/agents/orchestrator.py` (unidirectional pipeline -> `RISK_APPROVED` -> `WATCHING` + 08:00 Telegram dispatch)
  - `src/ai_trading_manager/api/v1/playbooks.py` (`GET /api/v1/playbooks`, `GET /api/v1/playbooks/{id}`, `POST /api/v1/playbooks/run`)
  - `tests/test_risk_engine.py`
  - `tests/test_playbook_pipeline.py`
- **Expected Inputs / Outputs**:
  - News & Macro agents run concurrently via `asyncio.gather`; Sentiment agent scores crowding/Price-in; Strategist produces Scenarios A (Breakout), B (Pullback), C (Breakdown).
  - Deterministic `RiskEngine` locks `invalidation_level` and `max_position_size`, transitions playbook to `RISK_APPROVED` → `WATCHING`, and dispatches the 08:00 Telegram *AI Morning Briefing*.
- **Acceptance Criteria**:
  - [ ] End-to-end unidirectional pipeline test passes with mocked LLM client & Telegram notifier.
  - [ ] Deterministic `RiskEngine` unit tests verify ATR/budget formula, correlation haircut, zero-distance guard, and immutability against LLM overrides.
  - [ ] `ruff check .`, `ruff format --check .`, `mypy src`, `pytest` all pass.

---

## Slice 10: Red Team Adversarial Audit & Rejection Feedback Loop (Phase 3)

- **GitHub Issue Title**: `[Slice] Red Team adversarial audit agent and bounded Strategist <-> Red Team rewrite loop`
- **Branch**: `feat/10-red-team-feedback-loop`
- **SDD / SRS Reference**: SRS FR-2.6, NFR-8; SDD §3.8, §5.2, §6.1–§6.2
- **Target Files**:
  - `src/ai_trading_manager/db/models/workflow.py` (add `RedTeamReview`, `RedTeamVerdict`)
  - `alembic/versions/0004_red_team_reviews.py`
  - `src/ai_trading_manager/agents/red_team_agent.py`
  - `src/ai_trading_manager/agents/orchestrator.py` (wire `DRAFT` -> `RED_TEAM_REVIEW` -> `REJECTED` -> `DRAFT` loop with `MAX_RED_TEAM_ROUNDS`)
  - `src/ai_trading_manager/api/v1/playbooks.py` (add `GET /api/v1/playbooks/{id}/reviews`)
  - `tests/test_red_team_loop.py`
- **Expected Inputs / Outputs**:
  - Red Team evaluates `DRAFT` playbook against bear-case counter-narratives and past lessons; returns `APPROVED` or `REJECTED` with `flaws_found` and `required_hedges`.
  - On `REJECTED`, orchestrator increments `revision_round` and invokes Strategist to append hedging branches (e.g., DXY spike size reduction) until `APPROVED` or `MAX_RED_TEAM_ROUNDS` is reached (`FAILED` + escalation alert).
- **Acceptance Criteria**:
  - [ ] Tests verify multi-round rejection → rewrite → approval flow and persistence of all `RedTeamReview` records.
  - [ ] Tests verify loop terminates safely at `MAX_RED_TEAM_ROUNDS` without infinite recursion.
  - [ ] `ruff check .`, `ruff format --check .`, `mypy src`, `pytest` all pass.

---

## Slice 11: 24/7 Zero-LLM Deterministic Trigger Engine (Phase 3)

- **GitHub Issue Title**: `[Slice] 24/7 deterministic silent Trigger Agent and real-time Telegram trade recommendations`
- **Branch**: `feat/11-trigger-engine-24x7`
- **SDD / SRS Reference**: SRS FR-2.8, NFR-6, NFR-7; SDD §3.9, §5.2, §6.1
- **Target Files**:
  - `src/ai_trading_manager/db/models/workflow.py` (add `TriggerEvent`)
  - `alembic/versions/0005_trigger_events.py`
  - `src/ai_trading_manager/engine/trigger_engine.py` (deterministic Scenario A/B/C & invalidation evaluator with cooldown/dedup)
  - `src/ai_trading_manager/api/v1/playbooks.py` (add `GET /api/v1/playbooks/{id}/triggers`)
  - `tests/test_trigger_engine.py`
- **Expected Inputs / Outputs**:
  - Evaluates live tick/candle quotes against active `WATCHING` playbooks with **zero LLM calls**.
  - Emits zero notifications when no rule matches; on match, transitions playbook to `TRIGGERED`, persists `TriggerEvent`, and pushes a Telegram *Trade Recommendation* with direction, hard invalidation level, and max position cap.
- **Acceptance Criteria**:
  - [ ] Silent-by-default test confirms zero Telegram dispatches for non-matching ticks.
  - [ ] Deduplication/cooldown test confirms repeated ticks above the same breakout level do not spam duplicate alerts.
  - [ ] `ruff check .`, `ruff format --check .`, `mypy src`, `pytest` all pass.

---

## Slice 12: Next-Day Reviewer Agent, Cross-Day Lessons DB & 24h Scheduler (Phase 3)

- **GitHub Issue Title**: `[Slice] Post-mortem Reviewer Agent, persistent Lessons Learned knowledge base, and 24h workflow scheduler`
- **Branch**: `feat/12-reviewer-lessons-loop`
- **SDD / SRS Reference**: SRS FR-2.9, FR-2.10, NFR-2; SDD §3.10, §5.2, §6.1–§6.2
- **Target Files**:
  - `src/ai_trading_manager/db/models/workflow.py` (add `LessonLearnedRule`)
  - `alembic/versions/0006_lesson_learned_rules.py`
  - `src/ai_trading_manager/agents/reviewer_agent.py`
  - `src/ai_trading_manager/agents/orchestrator.py` (inject active `LessonLearnedRule` rows into Strategist & Red Team prompts)
  - `src/ai_trading_manager/agents/scheduler.py` (idempotent 24h window scheduler covering 04:43 Reviewer through 08:00 Briefing + 24/7 Trigger loop)
  - `src/ai_trading_manager/api/v1/lessons.py` (`GET /api/v1/lessons`, `PATCH /api/v1/lessons/{id}`)
  - `tests/test_reviewer_lessons_loop.py`
- **Expected Inputs / Outputs**:
  - Reviewer audits prior day's playbook against actual market OHLC and logged `TradeExecution` records, transitions playbook to `REVIEWED`, and persists distilled `LessonLearnedRule` entries.
  - Next day's Strategist and Red Team automatically receive active lessons in their structured context.
- **Acceptance Criteria**:
  - [ ] Integration test verifies full cross-day closed loop: Day 1 playbook → `REVIEWED` → new `LessonLearnedRule` persisted → Day 2 Strategist & Red Team receive that rule ID.
  - [ ] Scheduler idempotency test verifies duplicate triggers for the same `(trading_date, symbol)` do not duplicate playbooks or briefings.
  - [ ] `ruff check .`, `ruff format --check .`, `mypy src`, `pytest` all pass.
