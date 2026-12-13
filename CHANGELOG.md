# Changelog

All notable changes to **AI Trading Manager** will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added
- **Documentation & Architecture (`v0.2.0` Spec)**:
  - Integrated the **24-hour closed-loop multi-agent gold (`XAUUSD`) workflow** into `SRS.md` and `SDD.md`, covering Market Pulse, parallel News/Macro Analysts, multi-TF MACD & EMA 52 Chart Engine, Sentiment/Price-in Analyst, Strategist (Scenarios A/B/C), Red Team adversarial rejection loop, deterministic Risk Agent + 08:00 Telegram Briefing, 24/7 zero-LLM Trigger Engine, and next-day Reviewer Agent with persistent `lesson_learned_rules`.
  - Expanded `docs/PHASE1_VERTICAL_SLICES.md` with Phase 2 & Phase 3 vertical slices (Slices 7–12) while keeping Phase 1 MVP (Slices 1–6) intact.
  - Added `RUNBOOK.md`, `SECURITY.md`, and `CHANGELOG.md`.
  - Updated `AGENTS.md` and `CONTRIBUTING.md` with deterministic (`engine/`) vs. generative (`agents/`) separation rules.

### Planned
- **Phase 1 (`v0.1.0` — MVP)**:
  - Slice 1: Core settings, async SQLAlchemy engine, and `/health` endpoint
  - Slice 2: ORM models (`trading_accounts`, `positions`, `trade_executions`, `journal_entries`) and initial Alembic migration
  - Slice 3: Trading Account CRUD API
  - Slice 4: Position lifecycle, trade executions, and `Decimal` PnL/R-multiple engine
  - Slice 5: Structured trade journal CRUD & filtering API
  - Slice 6: Account portfolio & journal analytics summary endpoint
- **Phase 2 (`v0.2.0` — Morning Briefing Pipeline)**: Slices 7–9 (Telegram Bot, Market Pulse & Chart Engine, Analysts/Strategist/Risk & 08:00 Briefing)
- **Phase 3 (`v0.3.0` — Closed-Loop Execution & Self-Evolution)**: Slices 10–12 (Red Team Loop, 24/7 Trigger Engine, Next-Day Reviewer & Lessons DB)

## [0.0.1] - 2026-12-07

### Added
- Initial repository scaffolding, `pyproject.toml`, `AGENTS.md`, `SRS.md`, `SDD.md`, `CONTRIBUTING.md`, and Phase 1 vertical slice specifications.
