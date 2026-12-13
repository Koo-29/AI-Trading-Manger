"""24-Hour Multi-Agent Orchestrator & Authoritative RiskEngine Guardrails."""

from __future__ import annotations

import asyncio
from collections.abc import Sequence
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from ai_trading_manager.agents.llm_client import GeminiStructuredClient
from ai_trading_manager.agents.macro_agent import run_macro_agent
from ai_trading_manager.agents.news_agent import run_news_agent
from ai_trading_manager.agents.red_team_agent import run_red_team_agent
from ai_trading_manager.agents.reviewer_agent import run_reviewer_agent
from ai_trading_manager.agents.sentiment_agent import run_sentiment_agent
from ai_trading_manager.agents.strategist_agent import run_strategist_agent
from ai_trading_manager.bot.notifier import TelegramNotifier, format_playbook_briefing_message
from ai_trading_manager.core.config import Settings, get_settings
from ai_trading_manager.db.models.enums import AgentType, PlaybookStatus
from ai_trading_manager.db.repositories.workflow_repo import WorkflowRepository
from ai_trading_manager.engine.correlations import analyze_market_pulse
from ai_trading_manager.engine.indicators import analyze_multi_timeframe_chart
from ai_trading_manager.engine.outcome_grader import (
    OutcomeGradeInput,
    grade_playbook_outcome,
)
from ai_trading_manager.engine.risk_engine import (
    RiskCalibrationInput,
    RiskCalibrationResult,
    calculate_risk_calibration,
    format_decimal_4,
)
from ai_trading_manager.schemas.agents import (
    DailyReviewRequest,
    DailyReviewResponse,
    LlmMode,
    PremarketRunRequest,
    PremarketRunResponse,
    RedTeamAuditOutput,
    StrategistPlaybookOutput,
)
from ai_trading_manager.schemas.market import OHLCVBar
from ai_trading_manager.services.economic_calendar import (
    EconomicCalendarClient,
    format_events_for_prompt,
)
from ai_trading_manager.services.market_feed import MarketFeedClient, build_fallback_bundle

ZERO = Decimal("0")


def enforce_risk_guardrails(
    deterministic_risk: RiskCalibrationResult,
    draft: StrategistPlaybookOutput,
    spot_price: Decimal,
) -> tuple[Decimal, Decimal, list[str]]:
    """Enforce AGENTS.md Rule 7: LLM agents can NEVER weaken RiskEngine hard limits."""
    overrides: list[str] = []

    locked_invalidation = deterministic_risk.invalidation_level
    if draft.proposed_invalidation_level != deterministic_risk.invalidation_level:
        if draft.proposed_invalidation_level >= spot_price:
            overrides.append(
                f"Overrode invalid LLM stop ({draft.proposed_invalidation_level:.4f} >= spot "
                f"{spot_price:.4f}) to RiskEngine floor "
                f"({deterministic_risk.invalidation_level:.4f})"
            )
        elif draft.proposed_invalidation_level < deterministic_risk.invalidation_level:
            overrides.append(
                f"Clamped looser LLM invalidation ({draft.proposed_invalidation_level:.4f}) "
                f"to RiskEngine floor ({deterministic_risk.invalidation_level:.4f})"
            )
        else:
            overrides.append(
                f"Normalized LLM invalidation ({draft.proposed_invalidation_level:.4f}) "
                f"to RiskEngine ATR floor ({deterministic_risk.invalidation_level:.4f})"
            )

    locked_max_size = deterministic_risk.max_position_size
    if draft.proposed_max_position_size <= ZERO:
        overrides.append(
            f"Replaced non-positive LLM size ({draft.proposed_max_position_size:.4f}) "
            f"with RiskEngine cap ({deterministic_risk.max_position_size:.4f} oz)"
        )
    elif draft.proposed_max_position_size > deterministic_risk.max_position_size:
        overrides.append(
            f"Clamped LLM proposed_max_position_size ({draft.proposed_max_position_size:.4f} oz) "
            f"to RiskEngine hard cap ({deterministic_risk.max_position_size:.4f} oz)"
        )
    else:
        locked_max_size = draft.proposed_max_position_size

    return locked_invalidation, locked_max_size, overrides


def _build_scenarios_json(
    draft: StrategistPlaybookOutput,
    locked_invalidation: Decimal,
    pullback_low: Decimal,
    pullback_high: Decimal,
) -> list[dict[str, Any]]:
    """Convert StrategistScenario list into UI-ready Playbook scenarios JSON."""
    items: list[dict[str, Any]] = []
    for scenario in draft.scenarios:
        if scenario.code == "A":
            items.append(
                {
                    "code": "A",
                    "title": scenario.title,
                    "badge": "PRIMARY",
                    "variant": "emerald",
                    "condition": scenario.condition,
                    "target_price": format_decimal_4(
                        scenario.target_price or (scenario.trigger_price + Decimal("20.0"))
                    ),
                }
            )
        elif scenario.code == "B":
            items.append(
                {
                    "code": "B",
                    "title": scenario.title,
                    "badge": "WATCHING",
                    "variant": "cyan",
                    "condition": scenario.condition,
                    "watch_zone": f"{pullback_low:.4f} – {pullback_high:.4f}",
                    "confirmation_note": scenario.confirmation_note or "1H close above EMA 52",
                }
            )
        elif scenario.code == "C":
            items.append(
                {
                    "code": "C",
                    "title": scenario.title,
                    "badge": "HARD LOCK",
                    "variant": "coral",
                    "condition": (
                        f"Break below RiskEngine invalidation ({locked_invalidation:.4f})"
                    ),
                    "action_text": scenario.confirmation_note or "No Trade / Exit All Longs",
                }
            )
        else:
            items.append(
                {
                    "code": "HEDGE",
                    "title": scenario.title,
                    "badge": "RED TEAM",
                    "variant": "amber",
                    "condition": scenario.condition,
                    "added_by": scenario.added_by or "Added by Red Team Loop",
                }
            )
    return items


class AgentOrchestrator:
    """Coordinates deterministic engines, Gemini agents, Red Team loop, and Reviewer loop."""

    def __init__(
        self,
        session: AsyncSession,
        settings: Settings | None = None,
        llm_client: GeminiStructuredClient | None = None,
        feed_client: MarketFeedClient | None = None,
        notifier: TelegramNotifier | None = None,
        calendar_client: EconomicCalendarClient | None = None,
    ) -> None:
        self._repo = WorkflowRepository(session)
        self._settings = settings or get_settings()
        self._llm = llm_client or GeminiStructuredClient(
            api_key=self._settings.resolved_gemini_api_key,
            model=self._settings.resolved_gemini_model,
        )
        self._feed = feed_client or MarketFeedClient()
        self._notifier = notifier or TelegramNotifier(
            bot_token=self._settings.telegram_bot_token,
            chat_id=self._settings.telegram_chat_id,
        )
        self._calendar = calendar_client or EconomicCalendarClient(settings=self._settings)

    async def run_premarket_pipeline(
        self,
        request: PremarketRunRequest,
    ) -> PremarketRunResponse:
        """Execute full pre-market pipeline: Engine -> Analysts -> Strategist<->RedTeam -> Risk."""
        existing = await self._repo.get_latest_playbook("XAUUSD")
        anchor_price = existing.spot_price if existing is not None else None

        if request.use_live_feed:
            bundle = await self._feed.fetch_market_bundle(fallback_anchor_gold=anchor_price)
        else:
            bundle = build_fallback_bundle(
                reason="Offline pipeline run requested (use_live_feed=false)",
                anchor_gold_price=anchor_price,
            )

        today_utc = datetime.now(UTC).date()
        pulse = analyze_market_pulse(trading_date=today_utc, bundle=bundle)
        chart = analyze_multi_timeframe_chart(
            bars_1h=bundle.gold_1h_bars,
            bars_4h=bundle.gold_4h_bars,
            bars_1d=bundle.gold_1d_bars,
            bars_15m=bundle.gold_15m_bars,
        )
        spot_price = pulse.asset_prices.get("XAUUSD", chart.timeframes["4H"].latest_close)
        today_events = await self._calendar.fetch_today_usd_events()
        high_impact_events = [event for event in today_events if event.impact == "High"]
        event_haircut = Decimal("0.50") if high_impact_events else Decimal("1.00")

        risk = calculate_risk_calibration(
            RiskCalibrationInput(
                account_balance=self._settings.default_account_balance,
                risk_pct=self._settings.default_risk_pct,
                planned_entry=spot_price,
                candidate_invalidation=chart.candidate_invalidation,
                atr_14=chart.primary_atr_14,
                atr_multiplier=self._settings.default_atr_multiplier,
                correlation_haircut=pulse.correlation_haircut,
                event_risk_haircut=event_haircut,
            )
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
        await self._repo.clear_red_team_reviews(playbook.id)

        active_lessons = await self._repo.list_active_lessons("XAUUSD")
        live_news_digest: str | None = None
        if (
            self._settings.enable_news_grounding
            and self._llm.mode == "gemini"
            and request.use_live_feed
        ):
            calendar_ctx = format_events_for_prompt(today_events) if today_events else ""
            live_news_digest = await self._llm.generate_grounded_news_digest(
                trading_date=today_utc.isoformat(),
                spot_price=format_decimal_4(spot_price),
                calendar_context=calendar_ctx,
            )

        (
            (news_out, news_mode),
            (macro_out, macro_mode),
            (sentiment_out, sent_mode),
        ) = await asyncio.gather(
            run_news_agent(
                self._llm,
                pulse,
                live_news_digest=live_news_digest,
                economic_events=today_events,
            ),
            run_macro_agent(
                self._llm,
                pulse,
                us30y_yield=us30y_yield,
                live_news_digest=live_news_digest,
                economic_events=today_events,
            ),
            run_sentiment_agent(self._llm, pulse, chart),
        )

        await self._repo.save_agent_report(
            trading_date=today_utc,
            agent_type=AgentType.NEWS,
            summary=news_out.summary,
            bias=news_out.bias,
            payload={
                "node": "agents/news",
                "schema": "NewsAnalystOutput",
                "deterministic": False,
                "llm_mode": news_mode,
                "bias": news_out.bias,
                "catalysts": news_out.catalysts,
            },
            is_deterministic=False,
        )
        await self._repo.save_agent_report(
            trading_date=today_utc,
            agent_type=AgentType.MACRO,
            summary=macro_out.summary,
            bias=macro_out.bias,
            payload={
                "node": "agents/macro",
                "schema": "MacroAnalystOutput",
                "deterministic": False,
                "llm_mode": macro_mode,
                "ust_30y_yield": macro_out.ust_30y_yield_pct,
                "rate_cut_prob_pct": macro_out.rate_cut_prob_pct,
                "regime_tag": macro_out.regime_tag,
            },
            is_deterministic=False,
        )
        await self._repo.save_agent_report(
            trading_date=today_utc,
            agent_type=AgentType.SENTIMENT,
            summary=sentiment_out.summary,
            bias=sentiment_out.bias,
            payload={
                "node": "agents/sentiment",
                "schema": "SentimentAnalystOutput",
                "deterministic": False,
                "llm_mode": sent_mode,
                "cot_net_long": sentiment_out.cot_net_long,
                "etf_flows_usd": sentiment_out.etf_flows_usd,
                "price_in_score": sentiment_out.price_in_score,
                "price_in_label": sentiment_out.price_in_label,
                "candle_sentiment": sentiment_out.candle_sentiment,
            },
            is_deterministic=False,
        )

        # Bounded Strategist <-> Red Team adversarial feedback loop
        red_team_feedback: RedTeamAuditOutput | None = None
        final_draft: StrategistPlaybookOutput | None = None
        final_audit: RedTeamAuditOutput | None = None
        final_mode: LlmMode = news_mode
        revision_round = 1

        for round_num in range(1, request.max_red_team_rounds + 1):
            revision_round = round_num
            draft, strat_mode = await run_strategist_agent(
                llm=self._llm,
                pulse=pulse,
                chart=chart,
                risk=risk,
                news=news_out,
                macro=macro_out,
                sentiment=sentiment_out,
                active_lessons=active_lessons,
                red_team_feedback=red_team_feedback,
                revision_round=round_num,
                live_news_digest=live_news_digest,
                economic_events=today_events,
            )
            final_draft = draft
            final_mode = strat_mode

            await self._repo.save_agent_report(
                trading_date=today_utc,
                agent_type=AgentType.STRATEGIST,
                summary=draft.thesis_summary,
                bias=news_out.bias,
                payload={
                    "node": "agents/strategist",
                    "schema": "StrategistPlaybookOutput",
                    "deterministic": False,
                    "llm_mode": strat_mode,
                    "playbook_id": playbook.id,
                    "revision_round": round_num,
                    "hedge_rules": draft.hedge_rules,
                    "applied_lesson_ids": draft.applied_lesson_ids,
                },
                is_deterministic=False,
            )

            audit, rt_mode = await run_red_team_agent(
                llm=self._llm,
                draft=draft,
                pulse=pulse,
                chart=chart,
                active_lessons=active_lessons,
                revision_round=round_num,
            )
            final_audit = audit
            final_mode = rt_mode

            await self._repo.save_red_team_review(
                playbook_id=playbook.id,
                revision_round=round_num,
                audit=audit,
            )
            await self._repo.save_agent_report(
                trading_date=today_utc,
                agent_type=AgentType.RED_TEAM,
                summary=audit.bear_case_summary,
                bias="BEARISH",
                payload={
                    "node": "agents/red_team",
                    "schema": "RedTeamAuditOutput",
                    "deterministic": False,
                    "llm_mode": rt_mode,
                    "revision_round": round_num,
                    "verdict": audit.verdict,
                    "flaws": audit.flaws,
                    "required_hedges": audit.required_hedges,
                    "referenced_lesson_ids": audit.referenced_lesson_ids,
                },
                is_deterministic=False,
            )

            if audit.verdict == "APPROVED":
                break
            await self._repo.update_playbook_status(playbook, PlaybookStatus.REJECTED)
            red_team_feedback = audit

        assert final_draft is not None and final_audit is not None

        locked_inv, locked_size, overrides = enforce_risk_guardrails(
            deterministic_risk=risk,
            draft=final_draft,
            spot_price=spot_price,
        )

        final_status = (
            PlaybookStatus.WATCHING if final_audit.verdict == "APPROVED" else PlaybookStatus.FAILED
        )

        playbook.status = final_status
        playbook.revision_round = revision_round
        playbook.thesis_summary = final_draft.thesis_summary
        playbook.invalidation_level = locked_inv
        playbook.max_position_size = locked_size
        playbook.scenarios_json = _build_scenarios_json(
            draft=final_draft,
            locked_invalidation=locked_inv,
            pullback_low=chart.pullback_low,
            pullback_high=chart.pullback_high,
        )

        telegram_dispatched = False
        if request.dispatch_telegram and final_status == PlaybookStatus.WATCHING:
            msg = format_playbook_briefing_message(
                playbook_id=playbook.id,
                symbol="XAU/USD",
                status=final_status.value,
                invalidation_level=format_decimal_4(locked_inv),
                max_position_size=format_decimal_4(locked_size),
                spot_price=format_decimal_4(spot_price),
                breakout_price=format_decimal_4(playbook.breakout_price),
                target_price=format_decimal_4(playbook.target_price),
                pullback_low=format_decimal_4(chart.pullback_low),
                pullback_high=format_decimal_4(chart.pullback_high),
                dxy_hedge_threshold=format_decimal_4(self._settings.default_dxy_hedge_threshold),
                high_impact_events=high_impact_events,
            )
            tg_res = await self._notifier.send_message(msg)
            telegram_dispatched = tg_res.dispatched
            if tg_res.dispatched:
                playbook.briefing_sent_at = tg_res.sent_at_utc

        await self._repo.save_playbook(playbook)

        return PremarketRunResponse(
            playbook_id=playbook.id,
            trading_date=playbook.trading_date.isoformat(),
            status=final_status.value,
            revision_round=revision_round,
            red_team_verdict=final_audit.verdict,
            llm_mode=final_mode,
            spot_price=format_decimal_4(spot_price),
            invalidation_level=format_decimal_4(locked_inv),
            max_position_size_oz=format_decimal_4(locked_size),
            guardrail_overrides=overrides,
            applied_lesson_ids=final_draft.applied_lesson_ids,
            telegram_dispatched=telegram_dispatched,
        )

    async def run_daily_review(
        self,
        request: DailyReviewRequest,
        intraday_bars: Sequence[OHLCVBar] = (),
    ) -> DailyReviewResponse:
        """Execute next-day Reviewer post-mortem, grade outcome, and mark REVIEWED."""
        playbook = (
            await self._repo.get_playbook_by_id(request.playbook_id)
            if request.playbook_id is not None
            else await self._repo.get_latest_playbook("XAUUSD")
        )
        if playbook is None:
            baseline_risk = calculate_risk_calibration(
                RiskCalibrationInput(
                    account_balance=self._settings.default_account_balance,
                    risk_pct=self._settings.default_risk_pct,
                    planned_entry=Decimal("2742.8500"),
                    candidate_invalidation=Decimal("2718.5000"),
                    atr_14=Decimal("18.4500"),
                    atr_multiplier=self._settings.default_atr_multiplier,
                )
            )
            playbook = await self._repo.seed_default_session_if_empty(
                trading_date=datetime.now(UTC).date(),
                invalidation_level=baseline_risk.invalidation_level,
                max_position_size=baseline_risk.max_position_size,
                atr_value=baseline_risk.atr_14,
            )

        trigger_events = await self._repo.list_trigger_events(playbook.id)
        invalidation = playbook.invalidation_level or (
            playbook.spot_price - (playbook.atr_value or Decimal("18.4500"))
        )
        grade_result = grade_playbook_outcome(
            OutcomeGradeInput(
                breakout_price=playbook.breakout_price,
                target_price=playbook.target_price,
                invalidation_level=invalidation,
                triggers=trigger_events,
                intraday_bars=intraday_bars,
                actual_high=request.actual_high,
                actual_low=request.actual_low,
                actual_close=request.actual_close,
            )
        )
        await self._repo.save_playbook_grade(
            playbook=playbook,
            outcome=grade_result.outcome,
            realized_r=grade_result.realized_r,
            graded_at=grade_result.graded_at,
        )
        realized_r_str = (
            f"{grade_result.realized_r:.2f}" if grade_result.realized_r is not None else None
        )

        review_out, llm_mode = await run_reviewer_agent(
            llm=self._llm,
            playbook=playbook,
            trigger_events=trigger_events,
            actual_open=request.actual_open,
            actual_high=request.actual_high,
            actual_low=request.actual_low,
            actual_close=request.actual_close,
            notes=request.notes,
        )

        created_rules = await self._repo.create_lesson_rules(
            source_playbook_id=playbook.id,
            lessons=review_out.new_lessons,
            symbol=playbook.symbol,
        )

        await self._repo.save_agent_report(
            trading_date=playbook.trading_date,
            agent_type=AgentType.REVIEWER,
            summary=review_out.summary,
            bias="NEUTRAL",
            payload={
                "node": "agents/reviewer",
                "schema": "ReviewerPostMortemOutput",
                "deterministic": False,
                "llm_mode": llm_mode,
                "thesis_accuracy_score": review_out.thesis_accuracy_score,
                "timing_assessment": review_out.timing_assessment,
                "sizing_assessment": review_out.sizing_assessment,
                "execution_deviation": review_out.execution_deviation,
                "psychological_biases": review_out.psychological_biases,
                "outcome": grade_result.outcome.value,
                "realized_r": realized_r_str,
                "created_lesson_ids": [rule.id for rule in created_rules],
                "top_lesson": created_rules[0].rule_text if created_rules else "",
            },
            is_deterministic=False,
        )

        await self._repo.update_playbook_status(playbook, PlaybookStatus.REVIEWED)

        return DailyReviewResponse(
            playbook_id=playbook.id,
            status=playbook.status.value,
            llm_mode=llm_mode,
            thesis_accuracy_score=review_out.thesis_accuracy_score,
            psychological_biases=review_out.psychological_biases,
            lessons_created=review_out.new_lessons,
            created_lesson_ids=[rule.id for rule in created_rules],
            outcome=grade_result.outcome.value,
            realized_r=realized_r_str,
        )
