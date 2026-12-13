# Security Policy

## 1. Secret & Credential Management

- **Zero Hardcoded Secrets**: Never commit API keys, bot tokens, database passwords, or `.env` files to Git.
- **Environment-Only Configuration**: All sensitive values (`DATABASE_URL`, `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`, `LLM_API_KEY`, market-data API keys) must be loaded exclusively via `src/ai_trading_manager/core/config.py` (`pydantic-settings`) from local `.env` or secret managers.
- **Key Rotation**: If any Telegram token, LLM key, or exchange/broker API key is accidentally exposed in logs, chat, or commit history, revoke and rotate it immediately.

## 2. Financial & Risk-Control Integrity

- **Authoritative Deterministic Risk Engine**: Position sizing (`max_position_size`), hard invalidation levels (`invalidation_level`), and PnL/R-multiple calculations MUST execute in deterministic Python code using `decimal.Decimal`.
- **Prompt Injection Defense**: External news headlines, social sentiment text, and market commentary ingested by generative agents (`agents/`) are untrusted inputs. Generative agents must emit strictly validated Pydantic v2 structured JSON and **can never override** deterministic Risk Agent caps or execute unapproved trades.
- **No Unattended Order Execution by Default**: The 24/7 Trigger Agent emits *Trade Recommendations* via Telegram; any future broker execution adapter must require explicit opt-in configuration, hard risk-gate verification, and kill-switch support.

## 3. Dependency & Code Hygiene

- Run `ruff check .`, `mypy src`, and `pytest` on every PR.
- Keep third-party dependencies pinned to maintained, patched releases in `pyproject.toml`.
- Never log raw API keys, bearer tokens, or full authorization headers.

## 4. Reporting a Vulnerability

If you discover a security issue in this repository:

1. **Do not** open a public GitHub issue containing exploit details or exposed credentials.
2. Report the issue privately to the repository maintainer via GitHub Security Advisories (or direct private contact) with:
   - Affected file(s) and endpoint(s)
   - Reproduction steps or proof of concept
   - Suggested remediation (if available)
3. Rotate any potentially impacted credentials immediately.
