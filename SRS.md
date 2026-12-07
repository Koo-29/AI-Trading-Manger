# Software Requirements Specification (SRS) — AI Trading Manager

**Version**: 0.1.0 (Phase 1 MVP)  
**Status**: Baseline  

## 1. Purpose & Scope

**AI Trading Manager** is a backend system that helps traders systematically record trades, track open and closed positions, enforce risk discipline, maintain a structured trading journal, and (in later phases) receive AI-assisted reviews and Telegram notifications.

### Phase Roadmap
- **Phase 1 (Current MVP)**: Database Schema, Trade Journal & Position Models, Repository/Service Layer, and FastAPI CRUD/Analytics API.
- **Phase 2**: Market Data & Technical Indicator Scanner + Telegram Bot notifications/commands.
- **Phase 3**: AI Trade Review & Risk Guard Engine.

## 2. Core Domain Entities (Phase 1)

1. **TradingAccount (`trading_accounts`)**: Represents a broker/exchange or paper trading account (name, broker, currency, initial balance, current balance, active status).
2. **Position (`positions`)**: Represents a directional market exposure (`LONG` / `SHORT`) on a symbol (e.g., `BTCUSDT`, `XAUUSD`, `AAPL`) with status (`OPEN`, `CLOSED`), entry price, stop-loss, take-profit, quantity, realized PnL, and timestamps.
3. **TradeExecution (`trade_executions`)**: Individual fill/order records linked to a position (`ENTRY`, `SCALE_IN`, `PARTIAL_EXIT`, `EXIT`), including execution price, quantity, fee, and executed timestamp.
4. **JournalEntry (`journal_entries`)**: Structured trading journal linked optionally to a position, capturing setup/strategy tag, market regime, pre-trade thesis, post-trade review, emotional state, adherence score (1–5), and mistake tags.

## 3. Functional Requirements (Phase 1)

- **FR-1.1 Account Management**: Create, list, retrieve, and update trading accounts; prevent duplicate account names.
- **FR-1.2 Position Lifecycle**: Open a position with symbol, side (`LONG`/`SHORT`), quantity, entry price, optional stop-loss/take-profit; update SL/TP; close a position and compute realized PnL automatically.
- **FR-1.3 Execution Logging**: Record individual trade fills against a position and recalculate average entry price, remaining quantity, total fees, and realized PnL.
- **FR-1.4 Trading Journal**: Create, update, filter (by symbol, strategy tag, date range, position), and delete journal entries.
- **FR-1.5 Portfolio & Journal Summary**: Compute basic metrics per account: open position count, closed trade count, win rate, total realized PnL, and total fees.
- **FR-1.6 Health & Configuration**: Expose `/health` endpoint verifying API and database connectivity.

## 4. Non-Functional Requirements

- **NFR-1 Financial Precision**: All monetary values, prices, quantities, and fees must use `Decimal` (`Numeric(18, 8)`) — never binary floating-point (`float`).
- **NFR-2 Timezone Consistency**: All timestamps must be stored and returned in UTC ISO-8601 format.
- **NFR-3 Database Portability**: Must run seamlessly on SQLite (`aiosqlite`) for local dev/CI and PostgreSQL (`asyncpg`) for production via SQLAlchemy 2.0 + Alembic.
- **NFR-4 Security**: Zero hardcoded secrets; environment-driven configuration via `.env` (gitignored).
- **NFR-5 Testability**: Every vertical slice must ship with automated `pytest` unit/integration tests running against an isolated in-memory SQLite database.
