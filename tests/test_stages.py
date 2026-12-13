"""같은 금액의 사전통지와 납부 고지를 구별하고 가구·일정 정보를 보호한다."""
import asyncio
import datetime as dt
import sys
from types import SimpleNamespace

import pytest

import pipeline
from reductions import check, check_text


def reading(title="과태료 부과 사전통지서", kind="의견제출 기한", doc="fine"):
    fields = {"title": title, "deadline_kind": kind}
    values = {"doc_type": doc, "due_date": "2026-12-30", "amount": 40000, "phone": None}
    return pipeline.Reading(fields, values, values.copy(), fields_b=fields.copy())


@pytest.mark.parametrize("doc,title,kind,stage", [
    ("fine", "과태료 부과 사전통지서", "의견 제출 기한", "opinion"),
    ("fine", "과태료 부과 고지서", "납부기한", "payment"),
    ("fine", "과태료 부과 사전통지서", "납부기한", "unknown"),
    ("fine", "과태료 부과 고지서", "의견제출 기한", "unknown"),
    ("fine", "과태료", "의견제출 기한", "unknown"),
    ("fine", "과태료 사전통지서 및 부과 고지서", "의견제출", "unknown"),
    ("fine", "과태료 부과 고지서", "납부 / 의견제출", "unknown"),
    ("local_tax", "자동차세 납세고지서", "납기", "payment"),
    ("local_tax", "재산세(주택) 납세고지서", "납부기한", "payment"),
    ("health_insurance", "건강보험료 납입고지서", "납부기한", "payment"),
    ("electricity", "전기요금 청구서 (주택용)", "납기일", "payment"),
    ("gas", "도시가스요금 고지서", "납부마감일", "payment"),
    ("other", "지급명령", "납부기한", "unknown"),
])
def test_title_and_deadline_label_agree(doc, title, kind, stage):
    assert pipeline.stage_of(reading(title, kind, doc)) == stage


@pytest.mark.parametrize("field,value", [
    ("title", "과태료 부과 고지서"), ("title", None), ("deadline_kind", "납부기한"),
    ("deadline_kind", ""), ("deadline_kind", "의견제출 기한 / 납부기한"),
    ("doc_type", "gas"), ("due_date", "2026-12-31"),
])
def test_both_reads_required(field, value):
    r = reading()
    (r.fields_b if field in r.fields_b else r.values_b)[field] = value
    assert pipeline.stage_of(r) == "unknown"


def test_blank_or_duplicated_stage_is_not_guessed():
    assert pipeline.parse_b("기한종류: \n전화: 123")["deadline_kind"] is None
    assert pipeline.parse_b("기한종류: 납부기한\n기한 종류: 의견제출")["deadline_kind"] is None


@pytest.mark.parametrize("stage,due", [
    ("payment", "2026-12-31"), ("unknown", "2026-12-31"), ("opinion", "2026-12-29"),
    ("opinion", None), ("opinion", "2026-12-32"), ("opinion", "20261231"),
])
def test_no_early_discount_outside_confirmed_window(stage, due):
    options = dict(stage=stage, due_date=due, today=dt.date(2026, 12, 30))
    assert not check("fine", [], 40000, **options)
    items = check("fine", ["livelihood"], 40000, **options)
    assert len(items) == 1 and items[0]["name"].startswith("분할납부")
    result = check_text("fine", ["livelihood"], 40000, **options)
    assert all(x not in result for x in ("32,000", "20,000", "자진납부", "사회적 약자"))


def test_opinion_deadline_inclusive_and_default_closed():
    assert check("fine", [], 40000) == []
    result = check_text("fine", [], 40000, stage="opinion", due_date="2026-12-30", today=dt.date(2026, 12, 30))
    assert "32,000원" in result


def test_calendar_private_and_followup_do_not_reveal_source():
    args = ("과태료 부과 고지서", "2026-12-30", 40000, "02-123-4567")
    private = pipeline.make_ics(*args, stage="opinion", hide_amount=True)
    follow = pipeline.make_ics(*args, stage="payment", follow_up=True)
    for text in (private, follow):
        assert all(x not in text for x in ("40,000", "40\\,000", "02-123-4567", "과태료"))
    assert "의견제출 기한" in private and "납부기한" not in private
    assert "다음 고지서 확인" in follow and "납부기한" not in follow and follow.count("BEGIN:VALARM") == 1
    assert "납부기한" in pipeline.make_ics(*args, stage="payment")


def test_explanation_cannot_query_household(monkeypatch):
    async def query(*, prompt, options):
        assert "family-secret" not in prompt
        for env in (options.env, options.mcp_servers["notice"]["env"]):
            assert env["CHAENGGIM_HOUSEHOLD"] == "" and env["CHAENGGIM_DB"] == ":memory:"
        guard = options.hooks["PreToolUse"][0].hooks[0]
        for tool in ("mcp__notice__list_household_deadlines", "mcp__notice__check_reductions"):
            assert tool in options.disallowed_tools
            result = await guard({"tool_name": tool}, None, None)
            assert result["hookSpecificOutput"]["permissionDecision"] == "deny"
        assert await guard({"tool_name": "mcp__notice__retrieve"}, None, None) == {}
        yield SimpleNamespace(result="ok")

    sdk = SimpleNamespace(query=query, ClaudeAgentOptions=SimpleNamespace, HookMatcher=SimpleNamespace,
                          AssistantMessage=str, ResultMessage=SimpleNamespace, TextBlock=str)
    monkeypatch.setitem(sys.modules, "claude_agent_sdk", sdk)
    r = reading("과태료 부과 고지서", "납부기한")
    assert pipeline.explain(r, "family-secret", "real.db")[0] == "ok"
    r.fields_b.clear()
    assert asyncio.run(pipeline.explain_async(r, "family-secret"))[0] is None
