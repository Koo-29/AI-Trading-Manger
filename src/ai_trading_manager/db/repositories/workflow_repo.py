"""Repository for DailyPlaybook, RedTeamReview, and LessonLearnedRule persistence."""

from datetime import date
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from ai_trading_manager.db.models.enums import PlaybookStatus, RedTeamVerdict
from ai_trading_manager.db.models.workflow import (
    DailyPlaybook,
    LessonLearnedRule,
    MarketPulseSnapshot,
    RedTeamReview,
)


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
