# Operational Runbook — 24-Hour Multi-Agent Gold Pipeline

This runbook documents how to operate, monitor, manually trigger, and troubleshoot the **24-hour closed-loop multi-agent gold (`XAUUSD`) workflow** defined in [`SRS.md`](SRS.md) and [`SDD.md`](SDD.md).

## 1. Daily 24-Hour Execution Timeline

All scheduled windows below follow `WORKFLOW_TIMEZONE` (default `Asia/Shanghai`, UTC+8, aligned to post-US-close preparation). All persisted timestamps in the database are **UTC**.

| Window (UTC+8) | Node | Execution Mode | Expected Output & State Transition |
| --- | --- | --- | --- |
| `04:43 – 04:52` | **Reviewer Agent** | Generative (JSON) | Audits prior day's playbook vs. actual OHLC & executions; transitions prior playbook → `REVIEWED`; writes `lesson_learned_rules`. |
| `05:00 – 05:25` | **Market Pulse Agent** | Deterministic (Zero LLM) | Scans `XAUUSD`, `DXY`, US equities, `BTCUSD`, Crude Oil; computes rolling correlations (`XAU×DXY`, `XAU×BTC`, `XAU×Equities`); flags anomalies (e.g., `GOLD_DXY_CO_RALLY`). |
| `05:33 – 05:48` | **News & Macro Analysts** | Generative (Parallel JSON) | News extracts catalysts/calendar/central banks; Macro evaluates 30Y UST, rate futures, and DXY regime concurrently. |
| `06:23` | **Chart Agent** | Deterministic (Zero LLM) | Computes multi-TF MACD (zero-line cross & divergence), EMA 52 key S/R, and ATR (14). |
| `06:34` | **Sentiment Agent** | Generative (JSON) | Scores social/media crowding, COT positioning, ETF flows, and candlestick sentiment (*Price-in* risk). |
| `06:53 – 07:00` | **Strategist Agent** | Generative (JSON) | Synthesizes all reports + active `lesson_learned_rules` into `DailyPlaybook` (`DRAFT`) with Scenarios A (Breakout), B (Pullback), C (Breakdown). |
| `07:24 – 07:42` | **Red Team Agent** | Generative (JSON Loop) | Adversarial bear-case + past-thesis audit (`RED_TEAM_REVIEW`). Rejects (`REJECTED`) back to Strategist to append hedges until `APPROVED` (capped at `MAX_RED_TEAM_ROUNDS`). |
| `07:53 – 08:00` | **Risk Agent & Briefing** | Deterministic + Telegram | Locks hard `invalidation_level` & `max_position_size` (`RISK_APPROVED` → `WATCHING`); dispatches 08:00 *AI Morning Briefing* via Telegram. |
| `24/7 Continuous` | **Trigger Agent** | Deterministic (Zero LLM) | Silently monitors live price feeds against active `WATCHING` playbook. Zero alerts when unmet; on match → `TRIGGERED` + instant Telegram *Trade Recommendation*. |

---

## 2. Pre-Flight & Health Verification

Before relying on a live schedule, verify:

1. **API & DB Health**:
   ```bash
   curl -s http://127.0.0.1:8000/health
   # Expected: {"status": "ok", "database": "connected"}
   ```
2. **Environment Configuration** (`.env`, never committed):
   - `DATABASE_URL` (SQLite for local/dev, PostgreSQL `asyncpg` for production)
   - `TELEGRAM_BOT_TOKEN` & `TELEGRAM_CHAT_ID`
   - `LLM_API_KEY` & `LLM_MODEL`
   - `WORKFLOW_TIMEZONE=Asia/Shanghai`
   - `MAX_RED_TEAM_ROUNDS=3`
   - `DEFAULT_RISK_PCT=0.01`
3. **Database Migrations**:
   ```bash
   alembic upgrade head
   ```

---

## 3. Manual Operations & Overrides

- **Manually trigger a playbook run (ops/testing)**:
  ```bash
  curl -X POST http://127.0.0.1:8000/api/v1/playbooks/run
  ```
- **Inspect latest cross-asset snapshot**:
  ```bash
  curl -s http://127.0.0.1:8000/api/v1/market-pulse/latest
  ```
- **Inspect Red Team audit rounds for a playbook**:
  ```bash
  curl -s http://127.0.0.1:8000/api/v1/playbooks/{id}/reviews
  ```
- **Inspect triggered 24/7 events**:
  ```bash
  curl -s http://127.0.0.1:8000/api/v1/playbooks/{id}/triggers
  ```
- **Disable a noisy or outdated Lesson Learned rule**:
  ```bash
  curl -X PATCH http://127.0.0.1:8000/api/v1/lessons/{id} \
    -H "Content-Type: application/json" \
    -d '{"is_active": false}'
  ```

---

## 4. Incident & Failure Playbooks

### 4.1 Playbook Ends in `FAILED` (Red Team Loop Exhausted)
- **Cause**: Red Team rejected `MAX_RED_TEAM_ROUNDS` consecutive drafts (default `3`), blocking promotion before the 08:00 briefing.
- **Action**:
  1. Query `GET /api/v1/playbooks/{id}/reviews` to inspect `flaws_found` and `required_hedges`.
  2. Verify whether conflicting active rules in `GET /api/v1/lessons` caused contradictory instructions.
  3. Disable stale conflicting lessons if needed, then re-run via `POST /api/v1/playbooks/run` or stand aside for the session (safe default: **no trade**).

### 4.2 Missed 08:00 Telegram Morning Briefing
- **Cause**: Upstream market data timeout, LLM provider rate limit, or Telegram API error.
- **Action**:
  1. Check `daily_playbooks.status` and `briefing_sent_at`.
  2. Scheduler runs are idempotent per `(trading_date, symbol)`; re-triggering safely resumes without duplicating playbooks or alerts.

### 4.3 Trigger Alert Storm or Silent Failure
- **Cause**: Misconfigured cooldown window or disconnected live quote feed.
- **Action**:
  1. Confirm the active playbook is in `WATCHING` (or `TRIGGERED` with active hedge branches) and `invalidation_level` / `max_position_size` are non-null.
  2. Verify Trigger Agent runs strictly in `engine/trigger_engine.py` with **zero LLM calls** and deduplication enabled per `(playbook_id, scenario_code)`.

### 4.4 Risk Limit Integrity Check
- **Hard Invariant**: Deterministic `engine/risk_engine.py` always owns `invalidation_level` and `max_position_size`. If an LLM output attempts to propose a wider size or remove an invalidation level, the deterministic calculation overrides it automatically.
