# Software Design Document (SDD) — AI Trading Manager

**Version**: 0.1.0 (Phase 1 MVP)  
**Architecture Style**: Modular Layered Async Backend (FastAPI + SQLAlchemy 2.0)

## 1. High-Level Architecture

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

## 2. Configuration & Database Engine (§2)

- **`src/ai_trading_manager/core/config.py`**: Uses `pydantic_settings.BaseSettings` (`Settings`) loaded from `.env` with sensible local defaults (`DATABASE_URL=sqlite+aiosqlite:///./data/trading_manager.db`).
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

## 4. Domain Calculation Rules (§4)

- **Long Realized PnL**: `(exit_price - avg_entry_price) * closed_qty - total_fees`
- **Short Realized PnL**: `(avg_entry_price - exit_price) * closed_qty - total_fees`
- **R-Multiple (when `stop_loss` is set)**:
  - Risk per unit = `abs(avg_entry_price - stop_loss)`
  - `R = realized_pnl / (risk_per_unit * total_qty)` (guard against division by zero)
- **Win Rate**: `winning_closed_positions / total_closed_positions` (`realized_pnl > 0`).

## 5. API Surface (§5 — Phase 1)

- `GET /health` — App & DB health check
- `POST /api/v1/accounts`, `GET /api/v1/accounts`, `GET /api/v1/accounts/{id}`
- `POST /api/v1/positions`, `GET /api/v1/positions`, `GET /api/v1/positions/{id}`, `PATCH /api/v1/positions/{id}`, `POST /api/v1/positions/{id}/close`
- `POST /api/v1/positions/{id}/executions`, `GET /api/v1/positions/{id}/executions`
- `POST /api/v1/journal`, `GET /api/v1/journal`, `PATCH /api/v1/journal/{id}`, `DELETE /api/v1/journal/{id}`
- `GET /api/v1/accounts/{id}/summary` — Portfolio & journal summary metrics

## 6. Future Extension Points (§6 — Phase 2+)

- `src/ai_trading_manager/bot/`: Telegram Bot command handlers calling `services/` directly (no duplicate business logic).
- `src/ai_trading_manager/scanner/`: Scheduled market data & technical indicator scanner.
- `src/ai_trading_manager/ai/`: AI trade journal reviewer & risk-rule evaluator.
