"""Dashboard service orchestrating DB repositories and deterministic Risk/Market engines."""

from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Literal, cast

from sqlalchemy.ext.asyncio import AsyncSession

from ai_trading_manager.bot.notifier import (
    TelegramNotifier,
    format_playbook_briefing_message,
    format_trigger_alert_message,
)
from ai_trading_manager.core.config import Settings, get_settings
from ai_trading_manager.db.models.enums import AgentType, PlaybookStatus
from ai_trading_manager.db.models.workflow import (
    AgentAnalysisReport,
    DailyPlaybook,
    LessonLearnedRule,
    MarketPulseSnapshot,
    TriggerEvent,
)
from ai_trading_manager.db.repositories.workflow_repo import WorkflowRepository
from ai_trading_manager.engine.correlations import analyze_market_pulse
from ai_trading_manager.engine.indicators import analyze_multi_timeframe_chart
from ai_trading_manager.engine.outcome_grader import (
    OutcomeGradeInput,
    aggregate_performance_metrics,
    grade_playbook_outcome,
)
from ai_trading_manager.engine.risk_engine import (
    RiskCalibrationInput,
    RiskCalibrationResult,
    calculate_risk_calibration,
    format_currency_2,
    format_decimal_4,
    format_lots,
)
from ai_trading_manager.engine.trigger_engine import evaluate_trigger_rules
from ai_trading_manager.schemas.agents import RedTeamReviewDTO
from ai_trading_manager.schemas.calendar import EconomicEvent
from ai_trading_manager.schemas.dashboard import (
    AnomalyAlertDTO,
    BotNotifyRequest,
    BotNotifyResponse,
    CrossAssetQuoteDTO,
    EngineMetricsResponse,
    EquityCurvePointDTO,
    LessonRuleResponse,
    MacroMetricsDTO,
    PerformanceSummaryResponse,
    PlaybookTodayResponse,
    PriceLadderDTO,
    ReviewerSummaryDTO,
    ScenarioCardDTO,
    SentimentMetricsDTO,
    TimeframeSignalDTO,
)
from ai_trading_manager.schemas.market import EngineRefreshResponse, TimeframeKey
from ai_trading_manager.schemas.trigger import (
    TriggerEvaluateRequest,
    TriggerEvaluateResponse,
    TriggerEvaluationInput,
    TriggerEventDTO,
)
from ai_trading_manager.services.economic_calendar import EconomicCalendarClient
from ai_trading_manager.services.market_feed import MarketFeedClient


def _change_direction(change_str: str) -> Literal["up", "down", "flat"]:
    """Derive directional tag from signed percentage string."""
    if change_str.startswith("-"):
        return "down"
    if change_str in {"0.00%", "+0.00%"}:
        return "flat"
    return "up"


class DashboardService:
    """Service bridging WorkflowRepository and deterministic engine calculations."""

    def __init__(
        self,
        session: AsyncSession,
        settings: Settings | None = None,
        calendar_client: EconomicCalendarClient | None = None,
    ) -> None:
        self._repo = WorkflowRepository(session)
        self._settings = settings or get_settings()
        self._calendar = calendar_client or EconomicCalendarClient(settings=self._settings)

    async def _today_high_impact_events(
        self,
        now_utc: datetime | None = None,
    ) -> list[EconomicEvent]:
        """Return today's USD High-impact releases in Asia/Kuala_Lumpur (UTC+8)."""
        return await self._calendar.fetch_today_usd_events(
            now_utc=now_utc,
            high_impact_only=True,
        )

    def _compute_baseline_risk(
        self,
        spot_price: Decimal = Decimal("2742.8500"),
        candidate_invalidation: Decimal = Decimal("2718.5000"),
        atr_14: Decimal = Decimal("18.4500"),
        correlation_haircut: Decimal = Decimal("1.0000"),
        event_risk_haircut: Decimal = Decimal("1.0000"),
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
                event_risk_haircut=event_risk_haircut,
            )
        )

    async def _ensure_playbook(
        self,
        chart_report: AgentAnalysisReport | None = None,
        event_risk_haircut: Decimal = Decimal("1.0000"),
    ) -> tuple[DailyPlaybook, RiskCalibrationResult]:
        """Load latest playbook or deterministically seed today's baseline playbook."""
        baseline_risk = self._compute_baseline_risk(event_risk_haircut=event_risk_haircut)
        today_utc = datetime.now(UTC).date()
        playbook = await self._repo.seed_default_session_if_empty(
            trading_date=today_utc,
            invalidation_level=baseline_risk.invalidation_level,
            max_position_size=baseline_risk.max_position_size,
            atr_value=baseline_risk.atr_14,
        )
        haircut = Decimal("1.0000")
        if chart_report is not None and "correlation_haircut" in chart_report.payload:
            haircut = Decimal(str(chart_report.payload["correlation_haircut"]))

        risk = self._compute_baseline_risk(
            spot_price=playbook.spot_price,
            candidate_invalidation=playbook.invalidation_level or Decimal("2718.5000"),
            atr_14=playbook.atr_value or Decimal("18.4500"),
            correlation_haircut=haircut,
            event_risk_haircut=event_risk_haircut,
        )
        return playbook, risk

    async def refresh_engine(
        self,
        feed_client: MarketFeedClient | None = None,
    ) -> EngineRefreshResponse:
        """Fetch live cross-asset quotes & Gold bars, recompute indicators/risk, and persist."""
        existing = await self._repo.get_latest_playbook("XAUUSD")
        anchor_price = existing.spot_price if existing is not None else None

        client = feed_client or MarketFeedClient()
        bundle = await client.fetch_market_bundle(fallback_anchor_gold=anchor_price)

        today_utc = datetime.now(UTC).date()
        pulse = analyze_market_pulse(trading_date=today_utc, bundle=bundle)
        chart = analyze_multi_timeframe_chart(
            bars_1h=bundle.gold_1h_bars,
            bars_4h=bundle.gold_4h_bars,
            bars_1d=bundle.gold_1d_bars,
            bars_15m=bundle.gold_15m_bars,
        )

        today_high_events = await self._today_high_impact_events()
        event_haircut = Decimal("0.50") if today_high_events else Decimal("1.00")
        spot_price = pulse.asset_prices.get("XAUUSD", chart.timeframes["4H"].latest_close)
        risk = self._compute_baseline_risk(
            spot_price=spot_price,
            candidate_invalidation=chart.candidate_invalidation,
            atr_14=chart.primary_atr_14,
            correlation_haircut=pulse.correlation_haircut,
            event_risk_haircut=event_haircut,
        )
        us30y_yield = pulse.asset_prices.get("US30Y")

        playbook = await self._repo.save_engine_refresh(
            trading_date=today_utc,
            spot_price=spot_price,
            pulse=pulse,
            chart=chart,
            risk=risk,
            fallback_reason=bundle.fallback_reason,
            us30y_yield=us30y_yield,
        )

        return EngineRefreshResponse(
            refreshed_at_utc=datetime.now(UTC),
            source_status=bundle.source_status,
            fallback_reason=bundle.fallback_reason,
            playbook_id=playbook.id,
            spot_price=format_decimal_4(spot_price),
            atr_14=format_decimal_4(risk.atr_14),
            invalidation_level=format_decimal_4(risk.invalidation_level),
            max_position_size_oz=format_decimal_4(risk.max_position_size),
            anomaly_detected=pulse.anomaly_detected,
            anomaly_tags=pulse.anomaly_tags,
        )

    def _build_cross_assets(
        self,
        chart_report: AgentAnalysisReport | None,
    ) -> list[CrossAssetQuoteDTO]:
        """Build cross-asset change list from latest refresh report or baseline."""
        if chart_report is not None and "asset_changes_pct" in chart_report.payload:
            changes = cast(dict[str, str], chart_report.payload["asset_changes_pct"])
            mapping = [
                ("XAUUSD", "XAU/USD"),
                ("DXY", "DXY"),
                ("SPX", "SPX"),
                ("BTCUSD", "BTC"),
                ("USOIL", "WTI Oil"),
            ]
            items: list[CrossAssetQuoteDTO] = []
            for key, display in mapping:
                pct = changes.get(key, "0.00%")
                items.append(
                    CrossAssetQuoteDTO(
                        symbol=display,
                        change_pct=pct,
                        direction=_change_direction(pct),
                    )
                )
            return items

        return [
            CrossAssetQuoteDTO(symbol="XAU/USD", change_pct="+0.84%", direction="up"),
            CrossAssetQuoteDTO(symbol="DXY", change_pct="+0.42%", direction="up"),
            CrossAssetQuoteDTO(symbol="SPX", change_pct="-0.31%", direction="down"),
            CrossAssetQuoteDTO(symbol="BTC", change_pct="+1.95%", direction="up"),
            CrossAssetQuoteDTO(symbol="WTI Oil", change_pct="-0.60%", direction="down"),
        ]

    def _build_chart_signals(
        self,
        chart_report: AgentAnalysisReport | None,
    ) -> list[TimeframeSignalDTO]:
        """Build 1H / 4H / Daily chart signal rows from latest report or baseline."""
        if chart_report is not None and "timeframes" in chart_report.payload:
            tf_map = cast(dict[str, dict[str, Any]], chart_report.payload["timeframes"])
            rows: list[TimeframeSignalDTO] = []
            ordered: tuple[TimeframeKey, ...] = ("1H", "4H", "Daily")
            for tf in ordered:
                tf_data = tf_map.get(tf)
                if tf_data is not None:
                    rows.append(
                        TimeframeSignalDTO(
                            timeframe=tf,
                            macd_status=str(tf_data["macd_summary"]),
                            ema52_level=str(tf_data["ema_52"]),
                            bullish=bool(tf_data["bullish"]),
                        )
                    )
            if rows:
                return rows

        return [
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
        ]

    async def get_engine_metrics(self) -> EngineMetricsResponse:
        """Build GET /api/v1/engine/metrics with exact Decimal strings."""
        chart_report = await self._repo.get_latest_chart_report("XAUUSD")
        today_high_events = await self._today_high_impact_events()
        event_haircut = Decimal("0.50") if today_high_events else Decimal("1.00")
        playbook, risk = await self._ensure_playbook(
            chart_report=chart_report,
            event_risk_haircut=event_haircut,
        )
        pulse: MarketPulseSnapshot | None = await self._repo.get_latest_market_pulse(
            playbook.symbol
        )

        corr_xau_dxy = pulse.corr_xau_dxy if pulse is not None else Decimal("0.4100")
        corr_sign = "+" if corr_xau_dxy >= Decimal("0") else ""
        poll_time = (
            pulse.scanned_at.strftime("%H:%M:%S UTC")
            if pulse is not None
            else datetime.now(UTC).strftime("%H:%M:%S UTC")
        )
        anomaly_label = (
            str(chart_report.payload["anomaly_label"])
            if chart_report is not None and "anomaly_label" in chart_report.payload
            else f"Anomaly: Gold & DXY Co-Rally (corr {corr_sign}{corr_xau_dxy:.2f})"
        )

        return EngineMetricsResponse(
            symbol="XAU/USD",
            spot_price=format_decimal_4(playbook.spot_price),
            trading_date=playbook.trading_date.isoformat(),
            risk_budget_pct=f"{risk.risk_budget_pct:.2f}",
            risk_budget_usd=format_currency_2(risk.risk_budget_usd),
            atr14=format_decimal_4(risk.atr_14),
            hard_invalidation_level=format_decimal_4(risk.invalidation_level),
            max_position_size_oz=format_decimal_4(risk.max_position_size),
            max_position_size_lots=format_lots(risk.max_position_size),
            telegram_connected=bool(
                self._settings.telegram_bot_token and self._settings.telegram_chat_id
            ),
            last_poll_time=poll_time,
            cross_assets=self._build_cross_assets(chart_report),
            anomaly_alert=AnomalyAlertDTO(
                detected=pulse.anomaly_detected if pulse is not None else True,
                label=anomaly_label,
                corr_xau_dxy=f"{corr_sign}{format_decimal_4(corr_xau_dxy)}",
            ),
            chart_signals=self._build_chart_signals(chart_report),
        )

    async def get_playbook_today(self) -> PlaybookTodayResponse:
        """Build GET /api/v1/playbooks/today with persisted DB state and Decimal risk lock."""
        chart_report = await self._repo.get_latest_chart_report("XAUUSD")
        today_high_events = await self._today_high_impact_events()
        event_haircut = Decimal("0.50") if today_high_events else Decimal("1.00")
        playbook, risk = await self._ensure_playbook(
            chart_report=chart_report,
            event_risk_haircut=event_haircut,
        )
        pulse = await self._repo.get_latest_market_pulse(playbook.symbol)
        lessons = await self._repo.list_active_lessons(playbook.symbol)
        trigger_events = await self._repo.list_trigger_events(playbook.id)
        reviews = await self._repo.list_red_team_reviews(playbook.id)
        news_report = await self._repo.get_latest_agent_report(AgentType.NEWS, playbook.symbol)
        macro_report = await self._repo.get_latest_agent_report(AgentType.MACRO, playbook.symbol)
        sentiment_report = await self._repo.get_latest_agent_report(
            AgentType.SENTIMENT, playbook.symbol
        )
        strategist_report = await self._repo.get_latest_agent_report(
            AgentType.STRATEGIST, playbook.symbol
        )
        red_team_report = await self._repo.get_latest_agent_report(
            AgentType.RED_TEAM, playbook.symbol
        )
        reviewer_report = await self._repo.get_latest_agent_report(
            AgentType.REVIEWER, playbook.symbol
        )

        top_lesson = lessons[0].rule_text if lessons else "DXY > 105.20 -> Reduce Long 50%"
        inv_str = format_decimal_4(risk.invalidation_level)
        max_size_str = format_decimal_4(risk.max_position_size)
        max_lots_str = format_lots(risk.max_position_size)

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

        price_ladder = self._build_price_ladder(playbook, chart_report, inv_str)

        us30y_yield_str = (
            str(chart_report.payload["us30y_yield"])
            if chart_report is not None and "us30y_yield" in chart_report.payload
            else "4.4820%"
        )

        correlations_payload: dict[str, Any] = {
            "node": "engine/correlations",
            "schema": "CorrelationPulseOutput",
            "deterministic": True,
            "zero_llm": True,
            "trading_date": playbook.trading_date.isoformat(),
            "source_status": (
                str(chart_report.payload.get("source_status", "SEED"))
                if chart_report is not None
                else "SEED"
            ),
            "corr_xau_dxy": format_decimal_4(pulse.corr_xau_dxy) if pulse else "0.4100",
            "corr_xau_btc": format_decimal_4(pulse.corr_xau_btc) if pulse else "0.5200",
            "corr_xau_equities": (
                format_decimal_4(pulse.corr_xau_equities) if pulse else "-0.1800"
            ),
            "anomaly_detected": pulse.anomaly_detected if pulse else True,
            "anomaly_tags": pulse.anomaly_tags if pulse else ["GOLD_DXY_CO_RALLY"],
        }

        if chart_report is not None and "timeframes" in chart_report.payload:
            indicators_payload: dict[str, Any] = {
                "node": "engine/indicators",
                "schema": "MultiTimeframeChartOutput",
                "deterministic": True,
                "zero_llm": True,
                "atr_14": format_decimal_4(risk.atr_14),
                "breakout_level": chart_report.payload.get("breakout_level"),
                "pullback_zone": (
                    f"{chart_report.payload.get('pullback_low')} – "
                    f"{chart_report.payload.get('pullback_high')}"
                ),
                "target_level": chart_report.payload.get("target_level"),
                "confluence_summary": chart_report.payload.get("confluence_summary", ""),
                "tiers": chart_report.payload.get("tiers", []),
                "matrix": chart_report.payload.get("matrix", []),
                "timeframes": chart_report.payload["timeframes"],
            }
        else:
            indicators_payload = {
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
            }

        news_payload: dict[str, Any] = (
            news_report.payload
            if news_report is not None
            else {
                "node": "agents/news",
                "schema": "AnalystReportOutput",
                "deterministic": False,
                "bias": "BULLISH",
                "catalysts": [
                    "Central Bank Gold Reserve Buying",
                    "US CPI Print Preview (13:30 UTC)",
                    "Geopolitical Safe-Haven Bid",
                ],
            }
        )
        macro_payload: dict[str, Any] = (
            macro_report.payload
            if macro_report is not None
            else {
                "node": "agents/macro",
                "schema": "AnalystReportOutput",
                "deterministic": False,
                "ust_30y_yield": us30y_yield_str.rstrip("%"),
                "rate_cut_prob_pct": "68.50",
                "regime_classification": "MACRO_NARRATIVE_SHIFT",
            }
        )
        sentiment_payload: dict[str, Any] = (
            sentiment_report.payload
            if sentiment_report is not None
            else {
                "node": "agents/sentiment",
                "schema": "AnalystReportOutput",
                "deterministic": False,
                "cot_net_long_contracts": 248120,
                "etf_flows_usd": "+420500000.00",
                "price_in_score": 62,
                "crowding_risk": "MODERATE",
            }
        )
        strategist_payload: dict[str, Any] = (
            strategist_report.payload
            if strategist_report is not None
            else {
                "node": "agents/strategist",
                "schema": "DailyPlaybookDraft",
                "deterministic": False,
                "playbook_id": playbook.id,
                "revision_round": playbook.revision_round,
                "candidate_invalidation": inv_str,
                "applied_lesson_ids": [lesson.id for lesson in lessons],
            }
        )
        red_team_payload: dict[str, Any] = (
            red_team_report.payload
            if red_team_report is not None
            else {
                "node": "agents/red_team",
                "schema": "RedTeamAuditOutput",
                "deterministic": False,
                "revision_round": playbook.revision_round,
                "verdict": "APPROVED",
                "required_hedges": ["If DXY > 105.2000 -> Cut exposure 50%"],
            }
        )
        reviewer_payload: dict[str, Any] = (
            reviewer_report.payload
            if reviewer_report is not None
            else {
                "node": "agents/reviewer",
                "schema": "ReviewerPostMortemOutput",
                "deterministic": False,
                "thesis_accuracy_score": 4,
                "active_lessons_count": len(lessons),
                "top_lesson": top_lesson,
            }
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
                "event_risk_haircut": format_decimal_4(risk.event_risk_haircut),
                "high_impact_events": [e.model_dump(mode="json") for e in today_high_events],
                "invalidation_level": inv_str,
                "max_position_size": max_size_str,
                "max_position_size_lots": max_lots_str,
            },
            "engine/correlations": correlations_payload,
            "agents/news": news_payload,
            "agents/macro": macro_payload,
            "engine/indicators": indicators_payload,
            "agents/sentiment": sentiment_payload,
            "agents/strategist": strategist_payload,
            "agents/red_team": red_team_payload,
            "engine/trigger": {
                "node": "engine/trigger",
                "schema": "TriggerWatcherState",
                "deterministic": True,
                "zero_llm": True,
                "status": playbook.status.value,
                "active_rules": len(scenarios),
                "triggered_events_count": len(trigger_events),
                "noise_alerts_emitted": 0,
            },
            "agents/reviewer": reviewer_payload,
        }

        news_catalysts = [str(item) for item in news_payload.get("catalysts", [])]
        macro_yield = str(macro_payload.get("ust_30y_yield", us30y_yield_str))
        if not macro_yield.endswith("%"):
            macro_yield = f"{macro_yield}%"
        macro_cut_prob = str(macro_payload.get("rate_cut_prob_pct", "68.50%"))
        if not macro_cut_prob.endswith("%"):
            macro_cut_prob = f"{macro_cut_prob}%"
        macro_regime = str(macro_payload.get("regime_tag", "Macro Narrative Shift"))

        cot_net_long = str(sentiment_payload.get("cot_net_long", "248,120 Contracts"))
        etf_flows_usd = str(sentiment_payload.get("etf_flows_usd", "+$420.50M"))
        price_in_score = int(sentiment_payload.get("price_in_score", 62))
        price_in_label = str(
            sentiment_payload.get("price_in_label", f"{price_in_score} / 100 · Moderate")
        )

        verdict_raw = str(red_team_payload.get("verdict", "APPROVED"))
        verdict: Literal["APPROVED", "REJECTED"] = (
            "REJECTED" if verdict_raw == "REJECTED" else "APPROVED"
        )
        if len(reviews) >= 2 and verdict == "APPROVED":
            loop_label = f"REJECTED · Round 1 -> Rewrite & Approved Round {len(reviews)}"
        elif verdict == "REJECTED":
            loop_label = f"REJECTED · Round {playbook.revision_round}"
        else:
            loop_label = "REJECTED · Round 1 -> Rewrite & Append DXY Hedge"

        reviewer_score = int(reviewer_payload.get("thesis_accuracy_score", 4))

        return PlaybookTodayResponse(
            playbook_id=playbook.id,
            trading_date=playbook.trading_date.isoformat(),
            symbol="XAU/USD",
            status=playbook.status.value,
            stage_timestamp_label=f"07:55 AM · RISK APPROVED · {playbook.status.value}",
            revision_round=playbook.revision_round,
            red_team_verdict=verdict,
            news_catalysts=news_catalysts,
            macro_metrics=MacroMetricsDTO(
                ust30y_yield=macro_yield,
                rate_cut_prob_pct=macro_cut_prob,
                regime_tag=macro_regime,
            ),
            sentiment_metrics=SentimentMetricsDTO(
                cot_net_long=cot_net_long,
                etf_flows_usd=etf_flows_usd,
                price_in_score=price_in_score,
                price_in_label=price_in_label,
            ),
            strategist_summary=playbook.thesis_summary,
            red_team_loop_label=loop_label,
            reviewer_summary=ReviewerSummaryDTO(
                thesis_accuracy_score=f"{reviewer_score}/5",
                new_lesson_chip=top_lesson,
            ),
            max_position_size_oz=max_size_str,
            max_position_size_lots=max_lots_str,
            high_impact_events=today_high_events,
            price_ladder=price_ladder,
            scenarios=scenarios,
            node_payloads=node_payloads,
        )

    @staticmethod
    def _build_price_ladder(
        playbook: DailyPlaybook,
        chart_report: AgentAnalysisReport | None,
        stop_loss_str: str,
    ) -> PriceLadderDTO:
        """Assemble deterministic Decimal ladder levels (TP1 = midpoint of breakout & TP2)."""
        pullback_low = "2728.4000"
        pullback_high = "2732.0000"
        if chart_report is not None:
            if "pullback_low" in chart_report.payload:
                pullback_low = str(chart_report.payload["pullback_low"])
            if "pullback_high" in chart_report.payload:
                pullback_high = str(chart_report.payload["pullback_high"])
        breakout = Decimal(playbook.breakout_price)
        tp2 = Decimal(playbook.target_price)
        tp1 = ((breakout + tp2) / Decimal("2")).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
        return PriceLadderDTO(
            stop_loss=stop_loss_str,
            pullback_low=pullback_low,
            pullback_high=pullback_high,
            spot=format_decimal_4(playbook.spot_price),
            breakout=format_decimal_4(breakout),
            tp1=format_decimal_4(tp1),
            tp2=format_decimal_4(tp2),
        )

    async def list_red_team_reviews(self, playbook_id: int) -> list[RedTeamReviewDTO]:
        """Return persisted RedTeamReview audit rounds for a DailyPlaybook."""
        reviews = await self._repo.list_red_team_reviews(playbook_id)
        return [
            RedTeamReviewDTO(
                id=item.id,
                playbook_id=item.playbook_id,
                revision_round=item.revision_round,
                verdict=item.verdict.value,
                bear_case_summary=item.bear_case_summary,
                flaws_found=item.flaws_found,
                required_hedges=item.required_hedges,
                referenced_lesson_ids=item.referenced_lesson_ids,
                created_at=item.created_at,
            )
            for item in reviews
        ]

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

    async def dispatch_bot_notification(
        self,
        payload: BotNotifyRequest,
        notifier: TelegramNotifier | None = None,
    ) -> BotNotifyResponse:
        """Format and dispatch Today's Playbook alert via TelegramNotifier."""
        playbook = await self._repo.get_latest_playbook("XAUUSD")
        chart_report = await self._repo.get_latest_chart_report("XAUUSD")
        today_high_events = await self._today_high_impact_events()
        spot_str = format_decimal_4(playbook.spot_price) if playbook is not None else None
        breakout_str = format_decimal_4(playbook.breakout_price) if playbook is not None else None
        target_str = format_decimal_4(playbook.target_price) if playbook is not None else None
        pb_low_str: str | None = "2728.4000" if playbook is not None else None
        pb_high_str: str | None = "2732.0000" if playbook is not None else None
        if chart_report is not None:
            if "pullback_low" in chart_report.payload:
                pb_low_str = str(chart_report.payload["pullback_low"])
            if "pullback_high" in chart_report.payload:
                pb_high_str = str(chart_report.payload["pullback_high"])

        text = format_playbook_briefing_message(
            playbook_id=payload.playbook_id,
            symbol=payload.symbol,
            status=payload.status,
            invalidation_level=payload.invalidation_level,
            max_position_size=payload.max_position_size,
            spot_price=spot_str,
            breakout_price=breakout_str,
            target_price=target_str,
            pullback_low=pb_low_str,
            pullback_high=pb_high_str,
            dxy_hedge_threshold=format_decimal_4(self._settings.default_dxy_hedge_threshold),
            high_impact_events=today_high_events,
        )

        tg_notifier = notifier or TelegramNotifier(
            bot_token=self._settings.telegram_bot_token,
            chat_id=self._settings.telegram_chat_id,
        )
        result = await tg_notifier.send_message(text)
        if result.dispatched and playbook is not None:
            await self._repo.mark_briefing_sent(playbook, result.sent_at_utc)

        lots_str = format_lots(Decimal(payload.max_position_size))
        if result.mode == "telegram":
            msg = (
                f"Playbook #{payload.playbook_id} ({payload.symbol}): {result.detail} "
                f"[SL {payload.invalidation_level}, Max {lots_str} Lots "
                f"({payload.max_position_size} oz)]"
            )
        else:
            msg = (
                f"FastAPI validated Playbook #{payload.playbook_id} ({payload.symbol}) — "
                "set TELEGRAM_BOT_TOKEN & TELEGRAM_CHAT_ID in .env for live dispatch"
            )

        return BotNotifyResponse(
            dispatched=result.dispatched,
            mode=result.mode,
            message=msg,
            timestamp_utc=result.sent_at_utc,
        )

    @staticmethod
    def _to_trigger_dto(event: TriggerEvent) -> TriggerEventDTO:
        """Convert TriggerEvent ORM model to exact Decimal-string DTO."""
        return TriggerEventDTO(
            id=event.id,
            playbook_id=event.playbook_id,
            scenario_code=event.scenario_code,
            direction=event.direction,
            trigger_price=format_decimal_4(event.trigger_price),
            invalidation_level=format_decimal_4(event.invalidation_level),
            max_position_size=format_decimal_4(event.max_position_size),
            max_position_size_lots=format_lots(event.max_position_size),
            rule_matched=event.rule_matched,
            notified_at=event.notified_at,
            triggered_at=event.triggered_at,
        )

    async def list_trigger_events(self, playbook_id: int) -> list[TriggerEventDTO]:
        """Return persisted TriggerEvent records for a given playbook."""
        events = await self._repo.list_trigger_events(playbook_id)
        return [self._to_trigger_dto(item) for item in events]

    async def evaluate_triggers(
        self,
        request: TriggerEvaluateRequest,
        notifier: TelegramNotifier | None = None,
    ) -> TriggerEvaluateResponse:
        """Run deterministic 24/7 Trigger Watcher against active playbook rules."""
        now_utc = request.evaluated_at_utc or datetime.now(UTC)
        today_high_events = await self._today_high_impact_events(now_utc=now_utc)
        event_haircut = Decimal("0.50") if today_high_events else Decimal("1.00")

        chart_report = await self._repo.get_latest_chart_report("XAUUSD")
        playbook, risk = await self._ensure_playbook(
            chart_report=chart_report,
            event_risk_haircut=event_haircut,
        )
        pulse = await self._repo.get_latest_market_pulse(playbook.symbol)

        current_price = (
            request.current_price if request.current_price is not None else playbook.spot_price
        )
        dxy_price = request.dxy_price
        if dxy_price is None and pulse is not None and "DXY" in pulse.asset_prices:
            dxy_price = Decimal(str(pulse.asset_prices["DXY"]))

        pullback_low = Decimal("2728.4000")
        pullback_high = Decimal("2732.0000")
        if chart_report is not None:
            if "pullback_low" in chart_report.payload:
                pullback_low = Decimal(str(chart_report.payload["pullback_low"]))
            if "pullback_high" in chart_report.payload:
                pullback_high = Decimal(str(chart_report.payload["pullback_high"]))

        prior_events = await self._repo.list_trigger_events(playbook.id)
        already_alerted_codes = {
            event.scenario_code for event in prior_events if event.notified_at is not None
        }
        last_triggered_by_code: dict[str, datetime] = {}
        for event in prior_events:
            if (event.notified_at is None or not request.dispatch_telegram) and (
                event.scenario_code not in last_triggered_by_code
            ):
                last_triggered_by_code[event.scenario_code] = event.triggered_at

        eval_result = evaluate_trigger_rules(
            TriggerEvaluationInput(
                playbook_id=playbook.id,
                symbol=playbook.symbol,
                playbook_status=playbook.status.value,
                current_price=current_price,
                dxy_price=dxy_price,
                breakout_price=playbook.breakout_price,
                pullback_low=pullback_low,
                pullback_high=pullback_high,
                invalidation_level=risk.invalidation_level,
                max_position_size=risk.max_position_size,
                dxy_hedge_threshold=self._settings.default_dxy_hedge_threshold,
                already_alerted_codes=already_alerted_codes,
                last_triggered_at_by_code=last_triggered_by_code,
                cooldown_seconds=self._settings.trigger_cooldown_seconds,
                single_fire_per_playbook=not request.dispatch_telegram,
                respect_weekend_closure=request.respect_weekend_closure,
                upcoming_high_impact_events=today_high_events,
                pre_event_alert_minutes=self._settings.pre_event_alert_minutes,
                whipsaw_lockout_before_minutes=self._settings.whipsaw_lockout_before_minutes,
                whipsaw_lockout_after_minutes=self._settings.whipsaw_lockout_after_minutes,
                evaluated_at=now_utc,
            )
        )

        if eval_result.silent:
            return TriggerEvaluateResponse(
                evaluated_at_utc=eval_result.evaluated_at,
                playbook_id=playbook.id,
                playbook_status=playbook.status.value,
                current_price=format_decimal_4(current_price),
                silent=True,
                triggered_count=0,
                suppressed_codes=eval_result.suppressed_codes,
                events=[],
                telegram_dispatched=False,
                telegram_mode="silent",
            )

        telegram_dispatched = False
        telegram_mode: Literal["telegram", "dry_run", "silent"] = "silent"
        notified_at: datetime | None = None

        if request.dispatch_telegram:
            tg_notifier = notifier or TelegramNotifier(
                bot_token=self._settings.telegram_bot_token,
                chat_id=self._settings.telegram_chat_id,
            )
            all_sent = True
            for match in eval_result.matches:
                msg_text = format_trigger_alert_message(playbook.symbol, match)
                dispatch_res = await tg_notifier.send_message(msg_text)
                telegram_mode = dispatch_res.mode
                if not dispatch_res.dispatched:
                    all_sent = False
            telegram_dispatched = all_sent
            if all_sent:
                notified_at = eval_result.evaluated_at

        saved_events = await self._repo.record_trigger_events(
            playbook=playbook,
            matches=eval_result.matches,
            notified_at=notified_at,
        )

        return TriggerEvaluateResponse(
            evaluated_at_utc=eval_result.evaluated_at,
            playbook_id=playbook.id,
            playbook_status=playbook.status.value,
            current_price=format_decimal_4(current_price),
            silent=False,
            triggered_count=len(saved_events),
            suppressed_codes=eval_result.suppressed_codes,
            events=[self._to_trigger_dto(item) for item in saved_events],
            telegram_dispatched=telegram_dispatched,
            telegram_mode=telegram_mode,
        )

    async def get_performance_analytics(self, symbol: str = "XAUUSD") -> PerformanceSummaryResponse:
        """Backfill ungraded historical playbooks and return deterministic R performance."""
        now_utc = datetime.now(UTC)
        today_utc = now_utc.date()
        playbooks = await self._repo.list_playbooks_for_analytics(symbol=symbol)

        for pb in playbooks:
            should_backfill = pb.outcome is None and (
                pb.status == PlaybookStatus.REVIEWED or pb.trading_date < today_utc
            )
            if not should_backfill:
                continue
            invalidation = pb.invalidation_level or (
                pb.spot_price - (pb.atr_value or Decimal("18.4500"))
            )
            grade = grade_playbook_outcome(
                OutcomeGradeInput(
                    breakout_price=pb.breakout_price,
                    target_price=pb.target_price,
                    invalidation_level=invalidation,
                    triggers=pb.triggers,
                ),
                now_utc=now_utc,
            )
            await self._repo.save_playbook_grade(
                playbook=pb,
                outcome=grade.outcome,
                realized_r=grade.realized_r,
                graded_at=grade.graded_at,
            )

        guardrail_saves = await self._repo.count_guardrail_saves(symbol=symbol)
        agg = aggregate_performance_metrics(
            playbooks=playbooks,
            guardrail_saves=guardrail_saves,
            symbol="XAU/USD" if symbol == "XAUUSD" else symbol,
        )
        return PerformanceSummaryResponse(
            symbol=agg.symbol,
            win_rate=agg.win_rate,
            total_triggered=agg.total_triggered,
            wins=agg.wins,
            losses=agg.losses,
            open_or_expired=agg.open_or_expired,
            no_trade_count=agg.no_trade_count,
            net_r=agg.net_r,
            avg_win_r=agg.avg_win_r,
            guardrail_saves=agg.guardrail_saves,
            equity_curve=[
                EquityCurvePointDTO(
                    date=pt.trading_date,
                    playbook_id=pt.playbook_id,
                    outcome=pt.outcome,
                    trade_r=pt.trade_r,
                    cumulative_r=pt.cumulative_r,
                )
                for pt in agg.equity_curve
            ],
        )
