# AI Trading Manager

AI-assisted trading journal, position management, and notification backend built with **FastAPI**, **SQLAlchemy 2.0 (SQLite / PostgreSQL)**, and **Telegram Bot**, developed using the **Antigravity + GitHub SDLC** workflow.

## Source-of-Truth Documents

| Document | Purpose |
| --- | --- |
| [`AGENTS.md`](AGENTS.md) | Concise rules, tech stack, and exact verify commands for Antigravity agents |
| [`SRS.md`](SRS.md) | Software Requirements Specification (functional, non-functional, data rules) |
| [`SDD.md`](SDD.md) | Software Design Document (architecture, schema, module boundaries) |
| [`CONTRIBUTING.md`](CONTRIBUTING.md) | Git branching, Conventional Commits, PR, CI, Phase 2–3 slice rules, and release/hotfix flow |
| [`RUNBOOK.md`](RUNBOOK.md) | Operational runbook for the 24-hour multi-agent gold workflow, schedule, and incident recovery |
| [`CHANGELOG.md`](CHANGELOG.md) | Release history and upcoming vertical slice roadmap (Keep a Changelog / SemVer) |
| [`SECURITY.md`](SECURITY.md) | Secret management, deterministic risk-control integrity, and vulnerability reporting |
| [`docs/PHASE1_VERTICAL_SLICES.md`](docs/PHASE1_VERTICAL_SLICES.md) | Phase 1–3 Vertical Slices & GitHub Issue specifications |

## Quick Start

```bash
python -m venv .venv
# Windows (PowerShell)
.venv\Scripts\Activate.ps1
# Install package + dev tools
pip install -e ".[dev]"

# Copy environment template
cp .env.example .env

# Verify lint, types, and tests
ruff check .
mypy src
pytest
```

## Branching Model

- `main`: Protected production branch. Receives merges only via Release PRs from `develop` or `hotfix/*`.
- `develop`: Integration branch for completed vertical slices.
- `feat/<issue-id>-<short-slug>` / `fix/<issue-id>-<short-slug>`: Feature/bugfix branches off `develop`.
