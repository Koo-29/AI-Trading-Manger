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

## Next Phase Preview (After Phase 1 Release `v0.1.0`)

- **Phase 2 (`v0.2.0`)**:
  - `slice-7-telegram-bot-base`: Async Telegram Bot webhook/polling + `/positions`, `/journal`, `/summary` commands calling Phase 1 `services/`.
  - `slice-8-market-indicator-scanner`: Scheduled market data fetcher + indicator alert notifications via Telegram.
- **Phase 3 (`v0.3.0`)**:
  - `slice-9-ai-journal-reviewer`: AI-assisted trade review & risk-rule violation alerts.
