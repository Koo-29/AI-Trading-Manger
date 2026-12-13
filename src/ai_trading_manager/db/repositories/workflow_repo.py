"""Repository for DailyPlaybook, RedTeamReview, and LessonLearnedRule persistence."""

from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from ai_trading_manager.db.models.enums import (
    AgentType,
    PlaybookOutcome,
    PlaybookStatus,
    RedTeamVerdict,
)
from ai_trading_manager.db.models.workflow import (
    AgentAnalysisReport,
    DailyPlaybook,
    LessonLearnedRule,
    MarketPulseSnapshot,
    RedTeamReview,
    TriggerEvent,
)
from ai_trading_manager.engine.risk_engine import RiskCalibrationResult, format_decimal_4
from ai_trading_manager.schemas.agents import LessonCandidateDTO, RedTeamAuditOutput
from ai_trading_manager.schemas.market import CorrelationPulseOutput, MultiTimeframeChartOutput
from ai_trading_manager.schemas.trigger import TriggerMatch


class WorkflowRepository:
    """Async data-access layer for daily playbooks, pulse snapshots, and lessons."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_playbook_by_date(
        self, trading_date: date, symbol: str = "XAUUSD"
    ) -> DailyPlaybook | None:
        """Fetch a playbook for the given trading date and symbol."""
        stmt = select(DailyPlaybook).where(
            DailyPlaybook.trading_date == trading_date,
            DailyPlaybook.symbol == symbol,
        )
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_latest_playbook(self, symbol: str = "XAUUSD") -> DailyPlaybook | None:
        """Fetch the most recent playbook for a symbol."""
        stmt = (
            select(DailyPlaybook)
            .where(DailyPlaybook.symbol == symbol)
            .order_by(DailyPlaybook.trading_date.desc(), DailyPlaybook.id.desc())
            .limit(1)
        )
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_active_lessons(self, symbol: str = "XAUUSD") -> list[LessonLearnedRule]:
        """Return all active Lessons Learned rules ordered by confidence weight."""
        stmt = (
            select(LessonLearnedRule)
            .where(LessonLearnedRule.symbol == symbol, LessonLearnedRule.is_active.is_(True))
            .order_by(LessonLearnedRule.confidence_weight.desc(), LessonLearnedRule.id.desc())
        )
        result = await self._session.execute(stmt)
        return list(result.scalars().all())

    async def get_latest_market_pulse(self, symbol: str = "XAUUSD") -> MarketPulseSnapshot | None:
        """Fetch the latest cross-asset Market Pulse snapshot."""
        stmt = (
            select(MarketPulseSnapshot)
            .where(MarketPulseSnapshot.symbol == symbol)
            .order_by(MarketPulseSnapshot.scanned_at.desc(), MarketPulseSnapshot.id.desc())
            .limit(1)
        )
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_latest_chart_report(self, symbol: str = "XAUUSD") -> AgentAnalysisReport | None:
        """Fetch the latest deterministic multi-timeframe Chart Engine report."""
        stmt = (
            select(AgentAnalysisReport)
            .where(
                AgentAnalysisReport.symbol == symbol,
                AgentAnalysisReport.agent_type == AgentType.CHART,
            )
            .order_by(AgentAnalysisReport.created_at.desc(), AgentAnalysisReport.id.desc())
            .limit(1)
        )
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def save_engine_refresh(
        self,
        trading_date: date,
        spot_price: Decimal,
        pulse: CorrelationPulseOutput,
        chart: MultiTimeframeChartOutput,
        risk: RiskCalibrationResult,
        fallback_reason: str | None,
        us30y_yield: Decimal | None,
    ) -> DailyPlaybook:
        """Persist latest Market Pulse, Chart indicators, and Risk-locked DailyPlaybook."""
        playbook = await self.get_latest_playbook("XAUUSD")
        if playbook is None:
            playbook = await self.seed_default_session_if_empty(
                trading_date=trading_date,
                invalidation_level=risk.invalidation_level,
                max_position_size=risk.max_position_size,
                atr_value=risk.atr_14,
            )

        breakout_str = format_decimal_4(chart.breakout_level)
        target_str = format_decimal_4(chart.target_level)
        pb_low_str = format_decimal_4(chart.pullback_low)
        pb_high_str = format_decimal_4(chart.pullback_high)
        tf_4h = chart.timeframes["4H"]
        label_4h = tf_4h.macd.summary_label
        formatted_4h = label_4h if label_4h.startswith("4H") else f"4H {label_4h}"

        playbook.spot_price = spot_price
        playbook.breakout_price = chart.breakout_level
        playbook.target_price = chart.target_level
        playbook.invalidation_level = risk.invalidation_level
        playbook.max_position_size = risk.max_position_size
        playbook.atr_value = risk.atr_14
        playbook.scenarios_json = [
            {
                "code": "A",
                "title": "[A] Breakout — Hold Key Level -> Trend Long",
                "badge": "PRIMARY",
                "variant": "emerald",
                "condition": f"XAU/USD >= {breakout_str} ({formatted_4h})",
                "target_price": target_str,
            },
            {
                "code": "B",
                "title": "[B] Pullback — Hold Support -> Wait Confirmation",
                "badge": "WATCHING",
                "variant": "cyan",
                "condition": "Retest EMA 52 dynamic support without closing below",
                "watch_zone": f"{pb_low_str} – {pb_high_str}",
                "confirmation_note": (
                    f"1H close vs EMA 52 ({format_decimal_4(chart.timeframes['1H'].ema_52)})"
                ),
            },
            {
                "code": "C",
                "title": "[C] Breakdown — Break Invalidation -> Stand Aside",
                "badge": "HARD LOCK",
                "variant": "coral",
                "condition": "Break below deterministic Risk Engine invalidation floor",
                "action_text": "No Trade / Exit All Longs",
            },
            {
                "code": "HEDGE",
                "title": "[+] Hedge Patch — DXY Strength -> Reduce Size 50%",
                "badge": "RED TEAM",
                "variant": "amber",
                "condition": "If DXY > 105.2000 -> Cut exposure 50%",
                "added_by": "Added by Red Team Loop · Round 1",
            },
        ]

        snapshot = MarketPulseSnapshot(
            trading_date=trading_date,
            symbol="XAUUSD",
            asset_prices={k: format_decimal_4(v) for k, v in pulse.asset_prices.items()},
            corr_xau_dxy=pulse.corr_xau_dxy,
            corr_xau_btc=pulse.corr_xau_btc,
            corr_xau_equities=pulse.corr_xau_equities,
            anomaly_detected=pulse.anomaly_detected,
            anomaly_tags=pulse.anomaly_tags,
        )

        tf_payload: dict[str, dict[str, Any]] = {}
        for tf_name, tf_data in chart.timeframes.items():
            tf_payload[tf_name] = {
                "latest_close": format_decimal_4(tf_data.latest_close),
                "ema_52": format_decimal_4(tf_data.ema_52),
                "ema_52_bias": tf_data.ema_52_bias,
                "ema_52_deviation_pct": f"{tf_data.ema_52_deviation_pct:.2f}",
                "atr_14": format_decimal_4(tf_data.atr_14),
                "macd_line": format_decimal_4(tf_data.macd.macd_line),
                "signal_line": format_decimal_4(tf_data.macd.signal_line),
                "histogram": format_decimal_4(tf_data.macd.histogram),
                "cross_state": tf_data.macd.cross_state,
                "divergence": tf_data.macd.divergence,
                "macd_summary": tf_data.macd.summary_label,
                "bullish": tf_data.bullish,
            }

        matrix_payload: list[dict[str, Any]] = [
            {
                "timeframe": row.timeframe,
                "tier": row.tier,
                "bar_count": row.bar_count,
                "latest_close": format_decimal_4(row.latest_close),
                "ema_52": format_decimal_4(row.ema_52),
                "ema_52_bias": row.ema_52_bias,
                "ema_52_deviation_pct": f"{row.ema_52_deviation_pct:.2f}",
                "atr_14": format_decimal_4(row.atr_14),
                "macd_line": format_decimal_4(row.macd.macd_line),
                "signal_line": format_decimal_4(row.macd.signal_line),
                "histogram": format_decimal_4(row.macd.histogram),
                "cross_state": row.macd.cross_state,
                "divergence": row.macd.divergence,
                "macd_summary": row.macd.summary_label,
                "bullish": row.bullish,
            }
            for row in chart.matrix
        ]
        tiers_payload: list[dict[str, Any]] = [
            {
                "tier": tier_row.tier,
                "label": tier_row.label,
                "timeframes": list(tier_row.timeframes),
                "total_count": tier_row.total_count,
                "bullish_count": tier_row.bullish_count,
                "bearish_count": tier_row.bearish_count,
                "alignment_label": tier_row.alignment_label,
                "active_divergences": list(tier_row.active_divergences),
            }
            for tier_row in chart.tiers
        ]

        changes_str: dict[str, str] = {}
        for sym, chg in pulse.asset_changes_pct.items():
            sign = "+" if chg > Decimal("0") else ""
            changes_str[sym] = f"{sign}{chg:.2f}%"

        report = AgentAnalysisReport(
            trading_date=trading_date,
            symbol="XAUUSD",
            agent_type=AgentType.CHART,
            summary=f"{tf_4h.macd.summary_label} · 4H EMA 52 {format_decimal_4(tf_4h.ema_52)}",
            bias="BULLISH" if tf_4h.bullish else "BEARISH",
            is_deterministic=True,
            payload={
                "source_status": pulse.source_status,
                "fallback_reason": fallback_reason,
                "asset_prices": {k: format_decimal_4(v) for k, v in pulse.asset_prices.items()},
                "asset_changes_pct": changes_str,
                "anomaly_label": pulse.anomaly_label,
                "anomaly_tags": pulse.anomaly_tags,
                "correlation_haircut": format_decimal_4(risk.correlation_haircut),
                "us30y_yield": f"{us30y_yield:.4f}%" if us30y_yield is not None else "4.4820%",
                "timeframes": tf_payload,
                "confluence_summary": chart.confluence_summary,
                "tiers": tiers_payload,
                "matrix": matrix_payload,
                "pullback_low": pb_low_str,
                "pullback_high": pb_high_str,
                "breakout_level": breakout_str,
                "target_level": target_str,
            },
        )

        self._session.add_all([snapshot, report])
        await self._session.commit()
        await self._session.refresh(playbook)
        return playbook

    async def seed_default_session_if_empty(
        self,
        trading_date: date,
        invalidation_level: Decimal,
        max_position_size: Decimal,
        atr_value: Decimal,
    ) -> DailyPlaybook:
        """Seed an initial deterministic XAUUSD session playbook if DB has no playbook yet."""
        existing = await self.get_latest_playbook("XAUUSD")
        if existing is not None:
            return existing

        playbook = DailyPlaybook(
            trading_date=trading_date,
            symbol="XAUUSD",
            status=PlaybookStatus.WATCHING,
            revision_round=2,
            thesis_summary=(
                "Synthesizes 4H MACD zero-line confluence, macro narrative shift, "
                "and moderate crowding into conditional If-Then playbook."
            ),
            scenarios_json=[
                {
                    "code": "A",
                    "title": "[A] Breakout — Hold Key Level -> Trend Long",
                    "badge": "PRIMARY",
                    "variant": "emerald",
                    "condition": "XAU/USD >= 2748.0000 (4H MACD + EMA 52 Confluence)",
                    "target_price": "2775.0000",
                },
                {
                    "code": "B",
                    "title": "[B] Pullback — Hold Support -> Wait Confirmation",
                    "badge": "WATCHING",
                    "variant": "cyan",
                    "condition": "Retest EMA 52 dynamic support without closing below",
                    "watch_zone": "2728.4000 – 2732.0000",
                    "confirmation_note": "1H bullish close above EMA 52",
                },
                {
                    "code": "C",
                    "title": "[C] Breakdown — Break Invalidation -> Stand Aside",
                    "badge": "HARD LOCK",
                    "variant": "coral",
                    "condition": "Break below deterministic Risk Engine invalidation floor",
                    "action_text": "No Trade / Exit All Longs",
                },
                {
                    "code": "HEDGE",
                    "title": "[+] Hedge Patch — DXY Strength -> Reduce Size 50%",
                    "badge": "RED TEAM",
                    "variant": "amber",
                    "condition": "If DXY > 105.2000 -> Cut exposure 50%",
                    "added_by": "Added by Red Team Loop · Round 1",
                },
            ],
            spot_price=Decimal("2742.85000000"),
            breakout_price=Decimal("2748.00000000"),
            target_price=Decimal("2775.00000000"),
            invalidation_level=invalidation_level,
            max_position_size=max_position_size,
            atr_value=atr_value,
        )
        self._session.add(playbook)
        try:
            await self._session.flush()

            review = RedTeamReview(
                playbook_id=playbook.id,
                revision_round=2,
                verdict=RedTeamVerdict.APPROVED,
                bear_case_summary=(
                    "Gold & DXY co-rally increases reversal risk if DXY breaks 105.20."
                ),
                flaws_found=["Round 1 lacked explicit DXY spike size reduction branch"],
                required_hedges=["If DXY > 105.2000 -> Cut exposure 50%"],
                referenced_lesson_ids=[],
            )
            lesson = LessonLearnedRule(
                source_playbook_id=playbook.id,
                symbol="XAUUSD",
                category="MACRO",
                rule_text="DXY > 105.20 -> Reduce Long 50%",
                confidence_weight=4,
                is_active=True,
            )
            pulse = MarketPulseSnapshot(
                trading_date=trading_date,
                symbol="XAUUSD",
                asset_prices={
                    "XAUUSD": "2742.85000000",
                    "DXY": "104.88000000",
                    "SPX": "6042.15000000",
                    "BTCUSD": "98420.50000000",
                    "USOIL": "70.12000000",
                },
                corr_xau_dxy=Decimal("0.41000000"),
                corr_xau_btc=Decimal("0.52000000"),
                corr_xau_equities=Decimal("-0.18000000"),
                anomaly_detected=True,
                anomaly_tags=["GOLD_DXY_CO_RALLY"],
            )
            self._session.add_all([review, lesson, pulse])
            await self._session.commit()
            await self._session.refresh(playbook)
            return playbook
        except IntegrityError as exc:
            await self._session.rollback()
            existing = await self.get_latest_playbook("XAUUSD")
            if existing is not None:
                return existing
            raise RuntimeError("Failed to seed or retrieve default playbook") from exc

    async def list_trigger_events(self, playbook_id: int) -> list[TriggerEvent]:
        """Return persisted TriggerEvent rows for a playbook ordered newest first."""
        stmt = (
            select(TriggerEvent)
            .where(TriggerEvent.playbook_id == playbook_id)
            .order_by(TriggerEvent.triggered_at.desc(), TriggerEvent.id.desc())
        )
        result = await self._session.execute(stmt)
        return list(result.scalars().all())

    async def record_trigger_events(
        self,
        playbook: DailyPlaybook,
        matches: list[TriggerMatch],
        notified_at: datetime | None,
    ) -> list[TriggerEvent]:
        """Persist matched TriggerEvent rows and transition playbook status to TRIGGERED."""
        events: list[TriggerEvent] = []
        for match in matches:
            event = TriggerEvent(
                playbook_id=playbook.id,
                scenario_code=match.scenario_code,
                direction=match.direction,
                trigger_price=match.trigger_price,
                invalidation_level=match.invalidation_level,
                max_position_size=match.max_position_size,
                rule_matched=match.rule_matched,
                notified_at=notified_at,
            )
            self._session.add(event)
            events.append(event)

        if events:
            playbook.status = PlaybookStatus.TRIGGERED

        await self._session.commit()
        for event in events:
            await self._session.refresh(event)
        await self._session.refresh(playbook)
        return events

    async def mark_briefing_sent(
        self,
        playbook: DailyPlaybook,
        sent_at: datetime,
    ) -> DailyPlaybook:
        """Record Telegram briefing dispatch timestamp on a DailyPlaybook."""
        playbook.briefing_sent_at = sent_at
        await self._session.commit()
        await self._session.refresh(playbook)
        return playbook

    async def get_playbook_by_id(self, playbook_id: int) -> DailyPlaybook | None:
        """Fetch a DailyPlaybook by primary key."""
        stmt = select(DailyPlaybook).where(DailyPlaybook.id == playbook_id)
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def save_playbook(self, playbook: DailyPlaybook) -> DailyPlaybook:
        """Commit mutations on a DailyPlaybook and refresh from DB."""
        await self._session.commit()
        await self._session.refresh(playbook)
        return playbook

    async def update_playbook_status(
        self,
        playbook: DailyPlaybook,
        status: PlaybookStatus,
    ) -> DailyPlaybook:
        """Transition a DailyPlaybook to a new PlaybookStatus."""
        playbook.status = status
        await self._session.commit()
        await self._session.refresh(playbook)
        return playbook

    async def get_latest_agent_report(
        self,
        agent_type: AgentType,
        symbol: str = "XAUUSD",
    ) -> AgentAnalysisReport | None:
        """Fetch the latest AgentAnalysisReport for a specific agent type."""
        stmt = (
            select(AgentAnalysisReport)
            .where(
                AgentAnalysisReport.symbol == symbol,
                AgentAnalysisReport.agent_type == agent_type,
            )
            .order_by(AgentAnalysisReport.created_at.desc(), AgentAnalysisReport.id.desc())
            .limit(1)
        )
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def save_agent_report(
        self,
        trading_date: date,
        agent_type: AgentType,
        summary: str,
        bias: str,
        payload: dict[str, Any],
        is_deterministic: bool,
        symbol: str = "XAUUSD",
    ) -> AgentAnalysisReport:
        """Persist an AgentAnalysisReport row for any deterministic or generative node."""
        report = AgentAnalysisReport(
            trading_date=trading_date,
            symbol=symbol,
            agent_type=agent_type,
            summary=summary,
            bias=bias,
            payload=payload,
            is_deterministic=is_deterministic,
        )
        self._session.add(report)
        await self._session.commit()
        await self._session.refresh(report)
        return report

    async def clear_red_team_reviews(self, playbook_id: int) -> None:
        """Delete existing RedTeamReview rows before starting a fresh pre-market audit loop."""
        stmt = delete(RedTeamReview).where(RedTeamReview.playbook_id == playbook_id)
        await self._session.execute(stmt)
        await self._session.commit()

    async def save_red_team_review(
        self,
        playbook_id: int,
        revision_round: int,
        audit: RedTeamAuditOutput,
    ) -> RedTeamReview:
        """Persist a RedTeamReview audit round for a DailyPlaybook."""
        verdict_enum = (
            RedTeamVerdict.APPROVED if audit.verdict == "APPROVED" else RedTeamVerdict.REJECTED
        )
        review = RedTeamReview(
            playbook_id=playbook_id,
            revision_round=revision_round,
            verdict=verdict_enum,
            bear_case_summary=audit.bear_case_summary,
            flaws_found=audit.flaws,
            required_hedges=audit.required_hedges,
            referenced_lesson_ids=audit.referenced_lesson_ids,
        )
        self._session.add(review)
        await self._session.commit()
        await self._session.refresh(review)
        return review

    async def list_red_team_reviews(self, playbook_id: int) -> list[RedTeamReview]:
        """List all RedTeamReview rounds for a playbook ordered by revision_round."""
        stmt = (
            select(RedTeamReview)
            .where(RedTeamReview.playbook_id == playbook_id)
            .order_by(RedTeamReview.revision_round.asc(), RedTeamReview.id.asc())
        )
        result = await self._session.execute(stmt)
        return list(result.scalars().all())

    async def create_lesson_rules(
        self,
        source_playbook_id: int,
        lessons: list[LessonCandidateDTO],
        symbol: str = "XAUUSD",
    ) -> list[LessonLearnedRule]:
        """Persist newly distilled LessonLearnedRule entries from post-mortem review."""
        created: list[LessonLearnedRule] = []
        for item in lessons:
            rule = LessonLearnedRule(
                source_playbook_id=source_playbook_id,
                symbol=symbol,
                category=item.category,
                rule_text=item.rule_text,
                confidence_weight=item.confidence_weight,
                is_active=True,
            )
            self._session.add(rule)
            created.append(rule)
        await self._session.commit()
        for rule in created:
            await self._session.refresh(rule)
        return created

    async def save_playbook_grade(
        self,
        playbook: DailyPlaybook,
        outcome: PlaybookOutcome,
        realized_r: Decimal | None,
        graded_at: datetime,
    ) -> DailyPlaybook:
        """Persist deterministic graded outcome, realized R, and graded timestamp."""
        playbook.outcome = outcome.value
        playbook.realized_r = realized_r
        playbook.graded_at = graded_at
        await self._session.commit()
        await self._session.refresh(playbook)
        return playbook

    async def list_playbooks_for_analytics(self, symbol: str = "XAUUSD") -> list[DailyPlaybook]:
        """List all playbooks chronologically with eager-loaded triggers."""
        stmt = (
            select(DailyPlaybook)
            .where(DailyPlaybook.symbol == symbol)
            .options(selectinload(DailyPlaybook.triggers))
            .order_by(DailyPlaybook.trading_date.asc(), DailyPlaybook.id.asc())
        )
        result = await self._session.execute(stmt)
        return list(result.scalars().all())

    async def count_guardrail_saves(self, symbol: str = "XAUUSD") -> int:
        """Count Red Team rejections + risk-reduction/invalidation guardrail triggers."""
        rejected_stmt = (
            select(func.count(RedTeamReview.id))
            .join(DailyPlaybook, RedTeamReview.playbook_id == DailyPlaybook.id)
            .where(
                DailyPlaybook.symbol == symbol,
                RedTeamReview.verdict == RedTeamVerdict.REJECTED,
            )
        )
        guardrail_trigger_stmt = (
            select(func.count(TriggerEvent.id))
            .join(DailyPlaybook, TriggerEvent.playbook_id == DailyPlaybook.id)
            .where(
                DailyPlaybook.symbol == symbol,
                TriggerEvent.scenario_code.in_(("HEDGE", "PRE_EVENT_HEDGE", "C")),
            )
        )
        rejected_count = int((await self._session.execute(rejected_stmt)).scalar_one() or 0)
        trigger_count = int((await self._session.execute(guardrail_trigger_stmt)).scalar_one() or 0)
        return rejected_count + trigger_count
