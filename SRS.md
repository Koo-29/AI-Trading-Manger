# Software Requirements Specification (SRS) — AI Trading Manager

**Version**: 0.2.0 (Phase 1 MVP + 24h Closed-Loop Multi-Agent Gold Workflow Specification)  
**Status**: Active Baseline  

## 1. Purpose & Scope

**AI Trading Manager** is a backend system that helps traders systematically record trades, track open and closed positions, enforce risk discipline, maintain a structured trading journal, and run a **24-hour closed-loop multi-agent automated gold (`XAUUSD`) analysis, risk-gating, silent execution monitoring, and self-evolving post-mortem workflow** delivered via Telegram Bot.

### Phase Roadmap
- **Phase 1 (Current MVP)**: Core Database Schema, Trade Journal & Position Models, Repository/Service Layer, and FastAPI CRUD/Analytics API.
- **Phase 2**: Telegram Bot Integration + Deterministic Market Pulse & Chart Engine (`XAUUSD` cross-asset correlations, multi-timeframe MACD & EMA 52) + News/Macro/Sentiment Analysts, Strategist Playbook Synthesis, Deterministic Risk Sizing, and 08:00 Morning Briefing dispatch.
- **Phase 3**: Adversarial Red Team Rejection Loop (`Strategist <-> Red Team`), 24/7 Zero-LLM Deterministic Trigger Engine (silent monitoring + instant trade recommendations), and Next-Day Post-Mortem Reviewer Agent with Cross-Day Lessons Learned knowledge base.

## 2. Core Domain Entities

### Phase 1 — Core Trading & Journal Entities
1. **TradingAccount (`trading_accounts`)**: Represents a broker/exchange or paper trading account (name, broker, currency, initial balance, current balance, active status).
2. **Position (`positions`)**: Represents a directional market exposure (`LONG` / `SHORT`) on a symbol (e.g., `BTCUSDT`, `XAUUSD`, `AAPL`) with status (`OPEN`, `CLOSED`), entry price, stop-loss, take-profit, quantity, realized PnL, and timestamps.
3. **TradeExecution (`trade_executions`)**: Individual fill/order records linked to a position (`ENTRY`, `SCALE_IN`, `PARTIAL_EXIT`, `EXIT`), including execution price, quantity, fee, and executed timestamp.
4. **JournalEntry (`journal_entries`)**: Structured trading journal linked optionally to a position, capturing setup/strategy tag, market regime, pre-trade thesis, post-trade review, emotional state, adherence score (1–5), and mistake tags.

### Phase 2–3 — 24-Hour Multi-Agent Gold Workflow Entities
5. **MarketPulseSnapshot (`market_pulse_snapshots`)**: Post-US-close cross-asset market snapshot covering Gold (`XAUUSD`), US Dollar Index (`DXY`), US equities (e.g., `SPX` / `NDX`), `BTCUSD`, and Crude Oil (`USOIL`), storing rolling cross-asset correlations (`XAU×DXY`, `XAU×BTC`, `XAU×Equities`), anomaly resonance/divergence flags, and downstream wake-up status.
6. **AgentAnalysisReport (`agent_analysis_reports`)**: Structured JSON report produced by an analyst node (`NEWS`, `MACRO`, `CHART`, `SENTIMENT`) for a given trading date and symbol, including metadata, confidence/regime classification, and typed payload.
7. **DailyPlaybook (`daily_playbooks`)**: The daily gold trading playbook (*"Today's Playbook · Gold"*) tracking lifecycle state (`DRAFT` → `RED_TEAM_REVIEW` → `REJECTED` → `RISK_APPROVED` → `WATCHING` → `TRIGGERED` → `REVIEWED`), Scenarios A/B/C If-Then branches, hedging amendments, hard invalidation level, max recommended position size, and revision count.
8. **RedTeamReview (`red_team_reviews`)**: Adversarial audit record capturing the bear-case counter-narrative, referenced historical thesis/post-mortems, detected logical flaws, required hedging amendments, revision round, and verdict (`APPROVED` / `REJECTED`).
9. **TriggerEvent (`trigger_events`)**: Deterministic 24/7 rule-engine alert emitted when live price action hits Scenario A, B, C, or a hard risk invalidation condition, recording matched scenario, direction, trigger price, invalidation level, max position size, and Telegram delivery status.
10. **LessonLearnedRule (`lesson_learned_rules`)**: Persistent, versioned trading rule distilled by the next-day Reviewer Agent from post-mortem audits (thesis accuracy, entry timing, sizing exposure, execution deviation), automatically injected into subsequent Strategist and Red Team contexts.

## 3. Functional Requirements

### Phase 1 — Core Account, Position & Journal API
- **FR-1.1 Account Management**: Create, list, retrieve, and update trading accounts; prevent duplicate account names.
- **FR-1.2 Position Lifecycle**: Open a position with symbol, side (`LONG`/`SHORT`), quantity, entry price, optional stop-loss/take-profit; update SL/TP; close a position and compute realized PnL automatically.
- **FR-1.3 Execution Logging**: Record individual trade fills against a position and recalculate average entry price, remaining quantity, total fees, and realized PnL.
- **FR-1.4 Trading Journal**: Create, update, filter (by symbol, strategy tag, date range, position), and delete journal entries.
- **FR-1.5 Portfolio & Journal Summary**: Compute basic metrics per account: open position count, closed trade count, win rate, total realized PnL, and total fees.
- **FR-1.6 Health & Configuration**: Expose `/health` endpoint verifying API and database connectivity.

### Phase 2–3 — 24-Hour Closed-Loop Multi-Agent Gold Workflow
All scheduled windows below are expressed in the configured trading-session reference clock (default `Asia/Shanghai`, UTC+8, aligned to post-US-close pre-market preparation) while all persisted timestamps remain UTC.

- **FR-2.1 Market Pulse Agent — Pre-Market Cross-Asset Scan (~05:00–05:25)**:
  - Periodically scan Gold (`XAUUSD`), US Dollar Index (`DXY`), US equities, `BTCUSD`, and Crude Oil after the US session close.
  - Deterministically compute cross-asset correlations (`XAU×DXY`, `XAU×BTC`, `XAU×Equities`) and detect abnormal resonance or divergence (e.g., Gold and DXY rallying simultaneously).
  - Emit anomaly alerts and wake downstream analysis nodes when scan completes.
- **FR-2.2 Dual-Track Parallel Attribution — News & Macro Analysts (~05:33–05:48)**:
  - **News Agent**: Fetch market headlines, economic calendar events, and central bank announcements; distill core catalysts into structured JSON.
  - **Macro Agent**: Analyze 30-year US Treasury yields, interest-rate futures implied hike/cut probabilities, and DXY trend structure to classify whether price action is a short-term safe-haven impulse or a macro narrative regime shift.
  - Both agents execute concurrently without blocking each other.
- **FR-2.3 Chart Agent — Multi-Timeframe Technicals & Key Levels (~06:23)**:
  - Deterministically compute multi-timeframe technical indicators; in addition to standard trend/momentum/ATR metrics, **must support multi-timeframe MACD zero-line golden/death crosses and divergences** as well as the **EMA 52 key support/resistance framework**.
  - Output structured key support/resistance levels, trendline geometry, and invalidation candidates.
- **FR-2.4 Sentiment Agent — Crowding & Price-in Assessment (~06:34)**:
  - Aggregate social/news discussion intensity, COT positioning reports, Gold ETF fund flows, and candlestick pattern sentiment.
  - Evaluate whether the current move is overly crowded or already *priced in*, outputting a structured crowding score and risk bias.
- **FR-2.5 Strategist Agent — Daily Playbook Synthesis (~06:53–07:00)**:
  - Aggregate all upstream reports (`MarketPulse`, `News`, `Macro`, `Chart`, `Sentiment`) together with active `LessonLearnedRule` entries from prior post-mortems.
  - Generate *"Today's Playbook · Gold"* (`DailyPlaybook` in `DRAFT` state) containing explicit If-Then conditional branches:
    - **Scenario A (Breakout)**: Hold firmly above key resistance → trend-following Long.
    - **Scenario B (Pullback)**: Retest key support without breaking → await confirmation signal.
    - **Scenario C (Breakdown / Invalidation)**: Break below invalidation level → stand aside / no trade.
- **FR-2.6 Red Team Agent — Adversarial Audit & Rejection Loop (~07:24–07:42)**:
  - Force an adversarial/bearish persona to stress-test the `DRAFT` playbook using counter-narratives (**Bear Case**) and the historical post-mortem archive (**Past Thesis**).
  - Identify blind spots and missing contingency rules (e.g., lack of a hedging branch if DXY reverses sharply upward).
  - **Feedback Loop**: When logical flaws are detected, transition the playbook to `REJECTED` and route it back to the Strategist to rewrite and append hedging conditions (e.g., *"DXY turns strong → reduce position size"*), repeating until `APPROVED` (subject to a bounded maximum revision count).
- **FR-2.7 Risk Agent & Morning Briefing Dispatch (~07:53–08:00)**:
  - Deterministically combine account risk budget, ATR volatility, and cross-asset correlation to compute the hard **Invalidation Level** and **Max Recommended Position Size**.
  - Transition the playbook to `RISK_APPROVED` and then `WATCHING`, and deliver the structured *AI Morning Briefing* via Telegram Bot at 08:00.
- **FR-2.8 Trigger Agent — 24/7 Deterministic Silent Watcher**:
  - Continuously monitor real-time market data using a **deterministic, zero-LLM rule engine** against the active `WATCHING` playbook's Scenarios A/B/C and risk conditions.
  - Remain strictly silent while no trigger condition is met.
  - Immediately upon a condition match (e.g., during the US session), transition the playbook to `TRIGGERED`, persist a `TriggerEvent`, and push a structured *Trade Recommendation* via Telegram containing direction, invalidation level, and max position size cap.
- **FR-2.9 Reviewer Agent — Next-Day Post-Mortem & Self-Evolution (~04:43–04:52)**:
  - Execute prior to the next morning's Market Pulse scan to review the previous day's playbook against actual market price action and logged executions.
  - Audit thesis accuracy, entry timing, sizing exposure, and execution deviation; transition the playbook to `REVIEWED`.
  - Distill actionable **Lessons Learned** (`LessonLearnedRule`) into persistent storage and inject active rules into next-day Strategist and Red Team prompts to form a cross-day learning loop.
- **FR-2.10 Workflow Scheduling, Idempotency & State Audit**:
  - Orchestrate all timed windows via an async scheduler with idempotency per `(trading_date, symbol)` so duplicate runs do not create conflicting playbooks or duplicate Telegram broadcasts.
  - Persist every playbook state transition with timestamps and actor metadata for full auditability.

## 4. Non-Functional Requirements

- **NFR-1 Financial Precision**: All monetary values, prices, quantities, fees, technical price levels, ATR values, and position sizes must use `Decimal` (`Numeric(18, 8)`) — never binary floating-point (`float`).
- **NFR-2 Timezone Consistency**: All timestamps must be stored and returned in UTC ISO-8601 format; scheduled market windows convert explicitly from the configured session timezone to UTC.
- **NFR-3 Database Portability**: Must run seamlessly on SQLite (`aiosqlite`) for local dev/CI and PostgreSQL (`asyncpg`) for production via SQLAlchemy 2.0 + Alembic.
- **NFR-4 Security**: Zero hardcoded secrets; environment-driven configuration via `.env` (gitignored) for database URLs, Telegram tokens, market data keys, and LLM provider keys.
- **NFR-5 Testability**: Every vertical slice must ship with automated `pytest` unit/integration tests running against an isolated in-memory SQLite database, with deterministic mocks/fakes for external market data, Telegram, and LLM providers.
- **NFR-6 Deterministic vs. Generative Separation**: Strictly isolate **deterministic computation & rule engines** (technical indicators, MACD/EMA 52, rolling correlations, ATR position sizing, 24/7 price trigger matching — zero LLM cost, 100% reproducible) from **generative AI reasoning** (news/macro/sentiment attribution, playbook synthesis, red-team critique, post-mortem reflection — strict Pydantic v2 structured JSON output).
- **NFR-7 Silent-by-Default Noise Suppression**: The 24/7 Trigger Agent must produce zero notifications when no playbook or risk condition is met and enforce per-scenario deduplication/cooldown windows to prevent alert fatigue.
- **NFR-8 Hard Risk Guardrails & Bounded Loops**: Deterministic Risk Agent outputs (hard invalidation level, max position size, max account risk %) are authoritative and cannot be relaxed or overridden by LLM agents. The `Strategist <-> Red Team` rejection loop must enforce a hard retry cap (`MAX_RED_TEAM_ROUNDS`, default `3`) with graceful fallback/alerting so the 08:00 briefing deadline is never blocked indefinitely.
