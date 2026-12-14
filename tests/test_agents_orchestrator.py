"""Offline unit & integration tests for Gemini agents, Red Team loop, and Reviewer."""

import json
from decimal import Decimal
from typing import Any

import httpx
import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ai_trading_manager.agents.llm_client import (
    GeminiStructuredClient,
    _sanitize_schema_for_gemini,
)
from ai_trading_manager.agents.orchestrator import AgentOrchestrator
from ai_trading_manager.core.config import _REPO_ROOT_ENV, Settings
from ai_trading_manager.db.models.enums import AgentType
from ai_trading_manager.db.models.workflow import AgentAnalysisReport, RedTeamReview
from ai_trading_manager.schemas.agents import (
    DailyReviewRequest,
    MacroAnalystOutput,
    PremarketRunRequest,
    StrategistPlaybookOutput,
)


def _gemini_json_response(payload_dict: dict[str, Any]) -> httpx.Response:
    """Wrap structured JSON inside a standard Gemini REST generateContent envelope."""
    return httpx.Response(
        200,
        json={
            "candidates": [
                {
                    "content": {
                        "parts": [{"text": json.dumps(payload_dict)}],
                    }
                }
            ]
        },
    )


def _build_gemini_mock_transport(
    *,
    proposed_size: str = "15.0000",
    proposed_invalidation: str = "2700.0000",
) -> httpx.MockTransport:
    """Return deterministic MockTransport dispatching per-agent Gemini JSON responses."""
    strategist_calls = 0
    red_team_calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal strategist_calls, red_team_calls
        body = json.loads(request.content.decode("utf-8"))
        user_text = str(body["contents"][0]["parts"][0]["text"])
        system_text = str(body["systemInstruction"]["parts"][0]["text"])

        if "News Analyst" in system_text:
            return _gemini_json_response(
                {
                    "summary": "Central bank demand and CPI anticipation lift safe-haven flows.",
                    "bias": "BULLISH",
                    "catalysts": ["Central Bank Buying", "US CPI Print", "Geopolitical Bid"],
                }
            )
        if "Macro Strategist" in system_text:
            return _gemini_json_response(
                {
                    "summary": "30Y UST steady while cut odds hold; Macro Narrative Shift.",
                    "bias": "BULLISH",
                    "ust_30y_yield_pct": "4.4820%",
                    "rate_cut_prob_pct": "70.00%",
                    "regime_tag": "Macro Narrative Shift",
                }
            )
        if "Market Sentiment" in system_text:
            return _gemini_json_response(
                {
                    "summary": "COT positioning elevated; ETF inflows remain constructive.",
                    "bias": "BULLISH",
                    "cot_net_long": "251,000 Contracts",
                    "etf_flows_usd": "+$510.00M",
                    "price_in_score": 64,
                    "price_in_label": "64 / 100 · Moderate",
                    "candle_sentiment": "4H Bullish Above Zero",
                }
            )
        if "Lead XAU/USD Strategist" in system_text:
            strategist_calls += 1
            scenarios: list[dict[str, Any]] = [
                {
                    "code": "A",
                    "title": "[A] Breakout — Trend Long",
                    "condition": "XAU/USD >= 2765.0000",
                    "action": "LONG",
                    "trigger_price": "2765.0000",
                    "target_price": "2795.0000",
                    "confirmation_note": "4H close above breakout",
                },
                {
                    "code": "B",
                    "title": "[B] Pullback — Wait Confirm",
                    "condition": "Retest 4H EMA 52 zone",
                    "action": "WAIT_CONFIRM",
                    "trigger_price": "2735.0000",
                    "confirmation_note": "1H bullish close above EMA 52",
                },
                {
                    "code": "C",
                    "title": "[C] Breakdown — Stand Aside",
                    "condition": "Break invalidation floor",
                    "action": "FLAT",
                    "trigger_price": proposed_invalidation,
                    "confirmation_note": "No Trade",
                },
            ]
            hedge_rules: list[str] = []
            if strategist_calls >= 2 or "Required Hedges:" in user_text:
                hedge_rules = ["If DXY > 105.2000 -> Cut exposure 50%"]
                scenarios.append(
                    {
                        "code": "HEDGE",
                        "title": "[+] Hedge Patch — DXY Spike Cut 50%",
                        "condition": "If DXY > 105.2000 -> Cut exposure 50%",
                        "action": "REDUCE",
                        "trigger_price": "105.2000",
                        "confirmation_note": "Added after Red Team rejection",
                        "added_by": "Added by Red Team Loop · Round 1",
                    }
                )
            return _gemini_json_response(
                {
                    "thesis_summary": "4H MACD & EMA 52 bullish alignment with conditional hedge.",
                    "scenarios": scenarios,
                    "proposed_invalidation_level": proposed_invalidation,
                    "proposed_max_position_size": proposed_size,
                    "hedge_rules": hedge_rules,
                    "applied_lesson_ids": [1],
                }
            )
        if "Adversarial Red Team" in system_text:
            red_team_calls += 1
            if red_team_calls == 1:
                return _gemini_json_response(
                    {
                        "verdict": "REJECTED",
                        "bear_case_summary": "Gold-DXY co-rally risk lacks DXY hedge.",
                        "flaws": ["Missing DXY spike size reduction rule."],
                        "required_hedges": ["If DXY > 105.2000 -> Cut exposure 50%"],
                        "referenced_lesson_ids": [1],
                    }
                )
            return _gemini_json_response(
                {
                    "verdict": "APPROVED",
                    "bear_case_summary": "DXY spike hedge verified against past thesis.",
                    "flaws": [],
                    "required_hedges": ["If DXY > 105.2000 -> Cut exposure 50%"],
                    "referenced_lesson_ids": [1],
                }
            )
        if "Post-Mortem Trading Reviewer" in system_text:
            return _gemini_json_response(
                {
                    "summary": "Reviewed session OHLC; avoided FOMO chasing above resistance.",
                    "thesis_accuracy_score": 5,
                    "timing_assessment": "Entered cleanly on 1H EMA 52 confirmation.",
                    "sizing_assessment": "Adhered to deterministic RiskEngine cap.",
                    "execution_deviation": "None",
                    "psychological_biases": ["FOMO_CONTROLLED"],
                    "new_lessons": [
                        {
                            "category": "PSYCHOLOGY",
                            "rule_text": "Never chase extended 1H candles > 1.5 ATR above EMA 52.",
                            "confidence_weight": 5,
                        }
                    ],
                }
            )
        return httpx.Response(400, json={"error": "Unhandled prompt"})

    return httpx.MockTransport(handler)


@pytest.mark.asyncio
async def test_adversarial_red_team_loop_and_report_persistence(
    db_session: AsyncSession,
    client: AsyncClient,
) -> None:
    """Strategist Round 1 -> Red Team REJECTED -> Strategist Round 2 -> APPROVED."""
    llm = GeminiStructuredClient(
        api_key="test-gemini-key",
        model="gemini-2.5-flash",
        transport=_build_gemini_mock_transport(
            proposed_size="12.0000",
            proposed_invalidation="2695.0000",
        ),
    )
    orchestrator = AgentOrchestrator(session=db_session, llm_client=llm)

    res = await orchestrator.run_premarket_pipeline(
        PremarketRunRequest(max_red_team_rounds=2, dispatch_telegram=False, use_live_feed=False)
    )

    assert res.llm_mode == "gemini"
    assert res.revision_round == 2
    assert res.red_team_verdict == "APPROVED"
    assert res.status == "WATCHING"

    reviews_res = await db_session.execute(
        select(RedTeamReview)
        .where(RedTeamReview.playbook_id == res.playbook_id)
        .order_by(RedTeamReview.revision_round.asc())
    )
    reviews = list(reviews_res.scalars().all())
    assert len(reviews) == 2
    assert reviews[0].verdict.value == "REJECTED"
    assert reviews[1].verdict.value == "APPROVED"

    reports_res = await db_session.execute(select(AgentAnalysisReport))
    agent_types = {r.agent_type for r in reports_res.scalars().all()}
    assert {
        AgentType.NEWS,
        AgentType.MACRO,
        AgentType.SENTIMENT,
        AgentType.CHART,
        AgentType.STRATEGIST,
        AgentType.RED_TEAM,
    }.issubset(agent_types)

    playbook_api = await client.get("/api/v1/playbooks/today")
    assert playbook_api.status_code == 200
    pb_json = playbook_api.json()
    assert pb_json["newsCatalysts"] == [
        "Central Bank Buying",
        "US CPI Print",
        "Geopolitical Bid",
    ]
    assert pb_json["nodePayloads"]["agents/red_team"]["verdict"] == "APPROVED"


@pytest.mark.asyncio
async def test_risk_engine_guardrails_override_loose_or_oversized_llm_proposals(
    db_session: AsyncSession,
) -> None:
    """Non-Negotiable Rule 7: LLM agents can NEVER loosen stop or exceed RiskEngine size cap."""
    llm = GeminiStructuredClient(
        api_key="test-gemini-key",
        transport=_build_gemini_mock_transport(
            proposed_size="999.0000",  # wildly oversized
            proposed_invalidation="2500.0000",  # much looser than RiskEngine floor
        ),
    )
    orchestrator = AgentOrchestrator(session=db_session, llm_client=llm)

    res = await orchestrator.run_premarket_pipeline(
        PremarketRunRequest(max_red_team_rounds=2, use_live_feed=False)
    )

    assert Decimal(res.max_position_size_oz) < Decimal("999.0000")
    assert Decimal(res.invalidation_level) > Decimal("2500.0000")
    assert len(res.guardrail_overrides) >= 2
    assert any("proposed_max_position_size" in msg for msg in res.guardrail_overrides)
    assert any("invalidation" in msg for msg in res.guardrail_overrides)


@pytest.mark.asyncio
async def test_reviewer_creates_lesson_injected_into_next_day_prompts(
    db_session: AsyncSession,
) -> None:
    """Reviewer persists a new LessonLearnedRule that is injected into next-day prompts."""
    llm = GeminiStructuredClient(
        api_key="test-gemini-key",
        transport=_build_gemini_mock_transport(),
    )
    orchestrator = AgentOrchestrator(session=db_session, llm_client=llm)

    day1 = await orchestrator.run_premarket_pipeline(
        PremarketRunRequest(max_red_team_rounds=2, use_live_feed=False)
    )

    review_res = await orchestrator.run_daily_review(
        DailyReviewRequest(
            playbook_id=day1.playbook_id,
            actual_open=Decimal("2740.0000"),
            actual_high=Decimal("2780.0000"),
            actual_low=Decimal("2734.0000"),
            actual_close=Decimal("2772.0000"),
            notes="Clean execution",
        )
    )
    assert review_res.status == "REVIEWED"
    assert review_res.thesis_accuracy_score == 5
    assert len(review_res.created_lesson_ids) == 1
    expected_rule = "Never chase extended 1H candles > 1.5 ATR above EMA 52."
    assert review_res.lessons_created[0].rule_text == expected_rule

    # Clear prompt history before Day 2 pre-market run
    llm.recorded_prompts.clear()
    await orchestrator.run_premarket_pipeline(
        PremarketRunRequest(max_red_team_rounds=2, use_live_feed=False)
    )

    strategist_prompts = [p for name, p in llm.recorded_prompts if name == "agents/strategist"]
    red_team_prompts = [p for name, p in llm.recorded_prompts if name == "agents/red_team"]
    assert strategist_prompts and any(expected_rule in p for p in strategist_prompts)
    assert red_team_prompts and any(expected_rule in p for p in red_team_prompts)


@pytest.mark.asyncio
async def test_offline_mock_mode_via_fastapi_endpoints(client: AsyncClient) -> None:
    """With GEMINI_API_KEY unset, /api/v1/agents/* endpoints run cleanly in offline_mock mode."""
    premarket_res = await client.post(
        "/api/v1/agents/run-premarket",
        json={"max_red_team_rounds": 2, "dispatch_telegram": False, "use_live_feed": False},
    )
    assert premarket_res.status_code == 200
    premarket = premarket_res.json()
    assert premarket["llm_mode"] == "offline_mock"
    assert premarket["revision_round"] == 2
    assert premarket["red_team_verdict"] == "APPROVED"
    assert premarket["status"] == "WATCHING"

    pb_id = premarket["playbook_id"]
    reviews_res = await client.get(f"/api/v1/playbooks/{pb_id}/reviews")
    assert reviews_res.status_code == 200
    reviews = reviews_res.json()
    assert len(reviews) == 2
    assert reviews[0]["verdict"] == "REJECTED"
    assert reviews[1]["verdict"] == "APPROVED"

    review_res = await client.post(
        "/api/v1/agents/run-review",
        json={
            "playbook_id": pb_id,
            "actual_open": "2740.0000",
            "actual_high": "2760.0000",
            "actual_low": "2730.0000",
            "actual_close": "2752.0000",
        },
    )
    assert review_res.status_code == 200
    review_body = review_res.json()
    assert review_body["status"] == "REVIEWED"
    assert review_body["llm_mode"] == "offline_mock"
    assert len(review_body["created_lesson_ids"]) >= 1

    lessons_res = await client.get("/api/v1/lessons")
    assert lessons_res.status_code == 200
    assert len(lessons_res.json()) >= 2


def test_sanitize_schema_preserves_title_property_for_strategist() -> None:
    """Gemini schema sanitizer must strip metadata 'title' without removing the 'title' field."""
    sanitized = _sanitize_schema_for_gemini(StrategistPlaybookOutput.model_json_schema())
    assert "title" not in sanitized
    scenario_item = sanitized["properties"]["scenarios"]["items"]
    assert "title" in scenario_item["required"]
    assert "title" in scenario_item["properties"]
    assert scenario_item["properties"]["title"] == {"type": "string"}


@pytest.mark.asyncio
async def test_gemini_client_logs_explicit_error_before_fallback(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """HTTP errors from Gemini API log exact status/body before falling back to offline_mock."""

    def error_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(404, json={"error": {"code": 404, "message": "Model unavailable"}})

    llm = GeminiStructuredClient(
        api_key="test-key",
        model="gemini-3.5-flash-lite",
        transport=httpx.MockTransport(error_handler),
    )
    fallback_out = MacroAnalystOutput(
        summary="Fallback",
        bias="NEUTRAL",
        ust_30y_yield_pct="4.4820%",
        rate_cut_prob_pct="50.00%",
        regime_tag="Fallback",
    )
    with caplog.at_level("WARNING"):
        result, mode = await llm.generate_structured(
            agent_name="agents/macro",
            system_prompt="sys",
            user_prompt="user",
            response_model=MacroAnalystOutput,
            fallback_factory=lambda: fallback_out,
        )

    assert mode == "offline_mock"
    assert result.summary == "Fallback"
    assert "Gemini HTTP 404 in agents/macro" in caplog.text
    assert "Model unavailable" in caplog.text


def test_config_resolves_repo_root_env_and_twelvedata_alias(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Settings points to repo root .env and accepts both TWELVEDATA_ and TWELVE_DATA_ keys."""
    assert _REPO_ROOT_ENV.name == ".env"
    assert (_REPO_ROOT_ENV.parent / "pyproject.toml").is_file()

    monkeypatch.setenv("TWELVE_DATA_API_KEY", "alias-key-123")
    settings = Settings()
    assert settings.resolved_twelvedata_api_key == "alias-key-123"
    assert settings.resolved_gemini_model == "gemini-3.5-flash-lite"
