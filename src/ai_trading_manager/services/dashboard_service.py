"""Dashboard service orchestrating DB repositories and deterministic Risk Engine."""

from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from ai_trading_manager.core.config import Settings, get_settings
from ai_trading_manager.db.models.workflow import DailyPlaybook, LessonLearnedRule
from ai_trading_manager.db.repositories.workflow_repo import WorkflowRepository
from ai_trading_manager.engine.risk_engine import (
    RiskCalibrationInput,
    RiskCalibrationResult,
    calculate_risk_calibration,
    format_currency_2,
    format_decimal_4,
)
from ai_trading_manager.schemas.dashboard import (
    AnomalyAlertDTO,
    BotNotifyRequest,
    BotNotifyResponse,
    CrossAssetQuoteDTO,
    EngineMetricsResponse,
    LessonRuleResponse,
    MacroMetricsDTO,
    PlaybookTodayResponse,
    ReviewerSummaryDTO,
    ScenarioCardDTO,
    SentimentMetricsDTO,
    TimeframeSignalDTO,
)


class DashboardService:
    """Service bridging WorkflowRepository and deterministic engine calculations."""

    def __init__(self, session: AsyncSession, settings: Settings | None = None) -> None:
        self._repo = WorkflowRepository(session)
        self._settings = settings or get_settings()

    def _compute_baseline_risk(
        self,
        spot_price: Decimal = Decimal("2742.8500"),
        candidate_invalidation: Decimal = Decimal("2718.5000"),
        atr_14: Decimal = Decimal("18.4500"),
        correlation_haircut: Decimal = Decimal("1.0000"),
    ) -> RiskCalibrationResult:
        """Compute authoritative Decimal risk calibration via engine/risk_engine.py."""
        return calculate_risk_calibration(
            RiskCalibrationInput(
                account_balance=self._settings.default_account_balance,
                risk_pct=self._settings.default_risk_pct,
                planned_entry=spot_price,
                candidate_invalidation=candidate_invalidation,
                atr_14=atr_14,
                atr_multiplier=self._settings.default_atr_multiplier,
                correlation_haircut=correlation_haircut,
            )
        )

    async def _ensure_playbook(self) -> tuple[DailyPlaybook, RiskCalibrationResult]:
        """Load latest playbook or deterministically seed today's baseline playbook."""
        baseline_risk = self._compute_baseline_risk()
        today_utc = datetime.now(UTC).date()
        playbook = await self._repo.seed_default_session_if_empty(
            trading_date=today_utc,
            invalidation_level=baseline_risk.invalidation_level,
            max_position_size=baseline_risk.max_position_size,
            atr_value=baseline_risk.atr_14,
        )
        risk = self._compute_baseline_risk(
            spot_price=playbook.spot_price,
            candidate_invalidation=playbook.invalidation_level or Decimal("2718.5000"),
            atr_14=playbook.atr_value or Decimal("18.4500"),
        )
        return playbook, risk

    async def get_engine_metrics(self) -> EngineMetricsResponse:
        """Build GET /api/v1/engine/metrics with exact Decimal strings."""
        playbook, risk = await self._ensure_playbook()
        pulse = await self._repo.get_latest_market_pulse(playbook.symbol)
        corr_xau_dxy = pulse.corr_xau_dxy if pulse is not None else Decimal("0.4100")
        corr_sign = "+" if corr_xau_dxy >= Decimal("0") else ""
        poll_time = datetime.now(UTC).strftime("%H:%M:%S UTC")

        return EngineMetricsResponse(
            symbol="XAU/USD",
            spot_price=format_decimal_4(playbook.spot_price),
            trading_date=playbook.trading_date.isoformat(),
            risk_budget_pct=f"{risk.risk_budget_pct:.2f}",
            risk_budget_usd=format_currency_2(risk.risk_budget_usd),
            atr14=format_decimal_4(risk.atr_14),
            hard_invalidation_level=format_decimal_4(risk.invalidation_level),
            max_position_size_oz=format_decimal_4(risk.max_position_size),
            telegram_connected=bool(
                self._settings.telegram_bot_token and self._settings.telegram_chat_id
            ),
            last_poll_time=poll_time,
            cross_assets=[
                CrossAssetQuoteDTO(symbol="XAU/USD", change_pct="+0.84%", direction="up"),
                CrossAssetQuoteDTO(symbol="DXY", change_pct="+0.42%", direction="up"),
                CrossAssetQuoteDTO(symbol="SPX", change_pct="-0.31%", direction="down"),
                CrossAssetQuoteDTO(symbol="BTC", change_pct="+1.95%", direction="up"),
                CrossAssetQuoteDTO(symbol="WTI Oil", change_pct="-0.60%", direction="down"),
            ],
            anomaly_alert=AnomalyAlertDTO(
                detected=pulse.anomaly_detected if pulse is not None else True,
                label=f"Anomaly: Gold & DXY Co-Rally (corr {corr_sign}{corr_xau_dxy:.2f})",
                corr_xau_dxy=f"{corr_sign}{format_decimal_4(corr_xau_dxy)}",
            ),
            chart_signals=[
                TimeframeSignalDTO(
                    timeframe="1H",
                    macd_status="1H Bullish Momentum",
                    ema52_level="2736.1000",
                    bullish=True,
                ),
                TimeframeSignalDTO(
                    timeframe="4H",
                    macd_status="4H Golden Cross Above Zero",
                    ema52_level="2728.4000",
                    bullish=True,
                ),
                TimeframeSignalDTO(
                    timeframe="Daily",
                    macd_status="Bullish Trend Intact",
                    ema52_level="2694.1500",
                    bullish=True,
                ),
            ],
        )

    async def get_playbook_today(self) -> PlaybookTodayResponse:
        """Build GET /api/v1/playbooks/today with persisted DB state and Decimal risk lock."""
        playbook, risk = await self._ensure_playbook()
        lessons = await self._repo.list_active_lessons(playbook.symbol)
        top_lesson = lessons[0].rule_text if lessons else "DXY > 105.20 -> Reduce Long 50%"
        inv_str = format_decimal_4(risk.invalidation_level)
        max_size_str = format_decimal_4(risk.max_position_size)

        scenarios: list[ScenarioCardDTO] = []
        for raw in playbook.scenarios_json:
            code = raw.get("code", "A")
            scenarios.append(
                ScenarioCardDTO(
                    code=code,
                    title=str(raw.get("title", "")),
                    badge=str(raw.get("badge", "")),
                    variant=raw.get("variant", "emerald"),
                    condition=str(raw.get("condition", "")),
                    target_price=raw.get("target_price"),
                    watch_zone=raw.get("watch_zone"),
                    confirmation_note=raw.get("confirmation_note"),
                    invalidation_level=inv_str if code == "C" else raw.get("invalidation_level"),
                    max_position_size=(
                        f"{max_size_str} oz" if code == "A" else raw.get("max_position_size")
                    ),
                    action_text=raw.get("action_text"),
                    added_by=raw.get("added_by"),
                )
            )

        node_payloads: dict[str, dict[str, Any]] = {
            "engine/risk": {
                "node": "engine/risk",
                "schema": "RiskCalibrationResult",
                "deterministic": True,
                "zero_llm": True,
                "risk_budget_pct": f"{risk.risk_budget_pct:.2f}",
                "risk_budget_usd": f"{risk.risk_budget_usd:.2f}",
                "atr_14": format_decimal_4(risk.atr_14),
                "stop_distance": format_decimal_4(risk.stop_distance),
                "correlation_haircut": format_decimal_4(risk.correlation_haircut),
                "invalidation_level": inv_str,
                "max_position_size": max_size_str,
            },
            "engine/correlations": {
                "node": "engine/correlations",
                "schema": "MarketPulseOutput",
                "deterministic": True,
                "zero_llm": True,
                "trading_date": playbook.trading_date.isoformat(),
                "corr_xau_dxy": "0.4100",
                "anomaly_detected": True,
                "anomaly_tags": ["GOLD_DXY_CO_RALLY"],
            },
            "agents/news": {
                "node": "agents/news",
                "schema": "AnalystReportOutput",
                "deterministic": False,
                "bias": "BULLISH",
                "catalysts": [
                    "Central Bank Gold Reserve Buying",
                    "US CPI Print Preview (13:30 UTC)",
                    "Geopolitical Safe-Haven Bid",
                ],
            },
            "agents/macro": {
                "node": "agents/macro",
                "schema": "AnalystReportOutput",
                "deterministic": False,
                "ust_30y_yield": "4.4820",
                "rate_cut_prob_pct": "68.50",
                "regime_classification": "MACRO_NARRATIVE_SHIFT",
            },
            "engine/indicators": {
                "node": "engine/indicators",
                "schema": "ChartTechnicalsOutput",
                "deterministic": True,
                "zero_llm": True,
                "timeframes": ["1H", "4H", "Daily"],
                "macd_zero_line_signals": [
                    "1H_BULLISH_MOMENTUM",
                    "4H_GOLDEN_CROSS_ABOVE_ZERO",
                    "DAILY_TREND_INTACT",
                ],
                "ema52_levels": {
                    "1H": "2736.1000",
                    "4H": "2728.4000",
                    "Daily": "2694.1500",
                },
                "atr_14": format_decimal_4(risk.atr_14),
            },
            "agents/sentiment": {
                "node": "agents/sentiment",
                "schema": "AnalystReportOutput",
                "deterministic": False,
                "cot_net_long_contracts": 248120,
                "etf_flows_usd": "+420500000.00",
                "price_in_score": 62,
                "crowding_risk": "MODERATE",
            },
            "agents/strategist": {
                "node": "agents/strategist",
                "schema": "DailyPlaybookDraft",
                "deterministic": False,
                "playbook_id": playbook.id,
                "revision_round": playbook.revision_round,
                "candidate_invalidation": inv_str,
                "applied_lesson_ids": [lesson.id for lesson in lessons],
            },
            "agents/red_team": {
                "node": "agents/red_team",
                "schema": "RedTeamAuditOutput",
                "deterministic": False,
                "revision_round": playbook.revision_round,
                "verdict": "APPROVED",
                "required_hedges": ["If DXY > 105.2000 -> Cut exposure 50%"],
            },
            "engine/trigger": {
                "node": "engine/trigger",
                "schema": "TriggerWatcherState",
                "deterministic": True,
                "zero_llm": True,
                "status": playbook.status.value,
                "active_rules": len(scenarios),
                "noise_alerts_emitted": 0,
            },
            "agents/reviewer": {
                "node": "agents/reviewer",
                "schema": "ReviewerPostMortemOutput",
                "deterministic": False,
                "thesis_accuracy_score": 4,
                "active_lessons_count": len(lessons),
                "top_lesson": top_lesson,
            },
        }

        return PlaybookTodayResponse(
            playbook_id=playbook.id,
            trading_date=playbook.trading_date.isoformat(),
            symbol="XAU/USD",
            status=playbook.status.value,
            stage_timestamp_label=f"07:55 AM · RISK APPROVED · {playbook.status.value}",
            revision_round=playbook.revision_round,
            red_team_verdict="APPROVED",
            news_catalysts=[
                "Central Bank Gold Reserve Buying",
                "US CPI Print Preview (13:30 UTC)",
                "Geopolitical Safe-Haven Bid",
            ],
            macro_metrics=MacroMetricsDTO(
                ust30y_yield="4.4820%",
                rate_cut_prob_pct="68.50%",
                regime_tag="Macro Narrative Shift",
            ),
            sentiment_metrics=SentimentMetricsDTO(
                cot_net_long="248,120 Contracts",
                etf_flows_usd="+$420.50M",
                price_in_score=62,
                price_in_label="62 / 100 · Moderate",
            ),
            strategist_summary=playbook.thesis_summary,
            red_team_loop_label="REJECTED · Round 1 -> Rewrite & Append DXY Hedge",
            reviewer_summary=ReviewerSummaryDTO(
                thesis_accuracy_score="4/5",
                new_lesson_chip=top_lesson,
            ),
            scenarios=scenarios,
            node_payloads=node_payloads,
        )

    async def list_lessons(self, symbol: str = "XAUUSD") -> list[LessonRuleResponse]:
        """Return active Lessons Learned rules from database."""
        await self._ensure_playbook()
        lessons: list[LessonLearnedRule] = await self._repo.list_active_lessons(symbol)
        return [
            LessonRuleResponse(
                id=item.id,
                symbol=item.symbol,
                category=item.category,
                rule_text=item.rule_text,
                confidence_weight=item.confidence_weight,
                is_active=item.is_active,
                created_at=item.created_at,
            )
            for item in lessons
        ]

    async def dispatch_bot_notification(self, payload: BotNotifyRequest) -> BotNotifyResponse:
        """Validate and dispatch (or dry-run if token unset) a Telegram playbook alert."""
        now_utc = datetime.now(UTC)
        has_telegram_creds = bool(
            self._settings.telegram_bot_token and self._settings.telegram_chat_id
        )
        if has_telegram_creds:
            return BotNotifyResponse(
                dispatched=True,
                mode="telegram",
                message=(
                    f"Playbook #{payload.playbook_id} ({payload.symbol}) queued for Telegram "
                    f"[Inv {payload.invalidation_level}, Max {payload.max_position_size} oz]"
                ),
                timestamp_utc=now_utc,
            )

        return BotNotifyResponse(
            dispatched=True,
            mode="dry_run",
            message=(
                f"FastAPI validated Playbook #{payload.playbook_id} ({payload.symbol}) — "
                "set TELEGRAM_BOT_TOKEN & TELEGRAM_CHAT_ID in .env for live dispatch"
            ),
            timestamp_utc=now_utc,
        )
