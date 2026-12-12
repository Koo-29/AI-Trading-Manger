# AGENTS.md — AI Trading Manager

Read this file before generating or modifying any code. Keep edits scoped to a single vertical slice.

## 1. Source-of-Truth Documents

- `SRS.md`: Functional/non-functional requirements and domain rules.
- `SDD.md`: Architecture, DB schema, module layout, and API contracts.
- `CONTRIBUTING.md`: Branching (`main` / `develop` / `feat/*`), Conventional Commits, PR/CI flow.
- `docs/PHASE1_VERTICAL_SLICES.md`: Ordered Phase 1 vertical slices and acceptance criteria.

## 2. Tech Stack & Versions

- **Language**: Python `>=3.11` (strict type annotations required)
- **Web API**: FastAPI `>=0.115`, Pydantic v2 (`pydantic-settings`)
- **Database**: SQLAlchemy `2.0` (async), Alembic migrations, SQLite (`aiosqlite`) for local/tests, PostgreSQL (`asyncpg`) for production
- **Bot**: `python-telegram-bot >=21.7` (async)
- **Quality**: `ruff` (lint + format), `mypy` (strict), `pytest` + `pytest-asyncio` + `httpx`

## 3. Repository Layout

```text
src/ai_trading_manager/
  core/          # config (pydantic-settings), logging, exceptions
  db/            # async engine, session factory, Base, ORM models, repositories
  schemas/       # Pydantic v2 request/response DTOs
  services/      # domain logic (position sizing, PnL, journal analytics)
  api/           # FastAPI routers & dependency injection
  bot/           # Telegram Bot handlers & notification dispatchers (Phase 2+)
  engine/        # deterministic quant & rule engines: correlations, MACD/EMA52, risk, 24/7 triggers (Phase 2+, zero LLM)
  agents/        # generative AI reasoning nodes, orchestrator & 24h scheduler (Phase 2+, structured JSON)
alembic/         # database migrations
tests/           # unit & integration tests (in-memory SQLite)
```

## 4. Non-Negotiable Coding & Domain Rules

1. **Money & Prices**: ALWAYS use `decimal.Decimal` (and SQL `Numeric(18, 8)`) for prices, quantities, fees, and PnL. NEVER use `float` for financial calculations.
2. **Timestamps**: Store all timestamps in UTC (`datetime.now(timezone.utc)`).
3. **Async I/O**: Use async SQLAlchemy sessions and async FastAPI endpoints; never block the event loop.
4. **Layering**: `api/` -> `services/` -> `db/repositories/` -> `db/models/`. Routers must not contain raw SQL or business calculations.
5. **Secrets**: Read config strictly from environment variables via `core/config.py`. Never hardcode tokens, API keys, or commit `.env`.
6. **Slice Discipline**: Only create/modify files listed in the active vertical slice. Do not refactor unrelated modules.
7. **Deterministic vs. Generative Separation**: Technical indicators (multi-TF MACD zero-line/divergence, EMA 52, ATR), cross-asset correlations, risk sizing/invalidation formulas, and 24/7 price trigger monitoring MUST run in deterministic `engine/` or `services/` modules with **zero LLM calls**. Generative agents in `agents/` must emit Pydantic v2-validated structured JSON and can never override deterministic Risk Agent limits.

## 5. Exact Verification Commands

Run ALL of the following locally before staging or committing:

```bash
# Lint & formatting
ruff check .
ruff format --check .

# Static type checking
mypy src

# Unit & integration tests
pytest
```

Auto-fix formatting/imports when needed:

```bash
ruff check --fix .
ruff format .
```

Run FastAPI dev server locally:

```bash
uvicorn ai_trading_manager.main:app --reload --host 127.0.0.1 --port 8000
```

Run Alembic migrations (once Alembic slice is initialized):

```bash
alembic upgrade head
```

## 6. Git & Antigravity SDLC Rules

- Never commit directly to `main` or `develop`. Always work on `feat/<issue-id>-<short-slug>` or `fix/<issue-id>-<short-slug>` branched from `develop`.
- Never run a major refactor on top of uncommitted changes; commit or stash first.
- Use Conventional Commits (`feat:`, `fix:`, `docs:`, `refactor:`, `test:`, `chore:`).
- Before opening a PR, audit `git diff` against `SRS.md`, security rules, and edge cases.
- Link every PR to its issue (`Closes #<id>`) targeting `develop` and use **Squash and Merge**.
