"""guards.py 테스트.

Value: protects=지어낸 숫자·개인정보·허용 밖 도구가 사용자에게 닿지 않게 하는 훅;
fails_when=Stop 훅이 통과/차단/포기를 잘못 판단하거나, 가림 규칙이 전화번호를 가리거나 계좌를 놓칠 때.
"""
import asyncio
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from guards import GuardState, has_unmasked_rrn, make_hooks, mask_pii, tool_allowed

SOURCE = "과태료 금액 40,000원\n의견제출 기한 2026. 12. 30.\n문의 02-123-4567"
ROOT = Path(__file__).resolve().parents[1]


def run(coro):
    return asyncio.run(coro)


def stop_with(state, answer, active=False):
    hooks = make_hooks(state)
    return run(hooks["Stop"]({"stop_hook_active": active, "last_assistant_message": answer}, None, None))


# --- Stop: 숫자 충실성 -------------------------------------------------------

def test_faithful_answer_passes():
    st = GuardState(sources=[SOURCE])
    assert stop_with(st, "4만 원을 12월 30일까지 내세요. 문의 02-123-4567") == {}
    assert st.blocks == 0 and not st.gave_up


def test_format_only_difference_passes():
    st = GuardState(sources=[SOURCE])
    assert stop_with(st, "금액 40000원, 기한 2026년 12월 30일, 전화 (02) 123-4567") == {}


def test_fabricated_date_is_blocked_with_reason():
    st = GuardState(sources=[SOURCE])
    out = stop_with(st, "12월 31일까지 내세요.")
    assert out["decision"] == "block" and "2026-12-31" in out["reason"]
    assert st.blocks == 1


def test_tool_result_numbers_become_allowed():
    st = GuardState(sources=[SOURCE])
    hooks = make_hooks(st)
    run(hooks["PostToolUse"]({
        "tool_name": "mcp__notice__estimate_penalty",
        "tool_response": [{"type": "text", "text": "{\"after_1_month\": \"41,680원\"}"}],
    }, None, None))
    assert stop_with(st, "한 달 늦으면 약 41,680원이 돼요.") == {}


def test_non_notice_tool_result_is_not_a_source():
    st = GuardState(sources=[SOURCE])
    run(make_hooks(st)["PostToolUse"]({"tool_name": "ToolSearch", "tool_response": "41,680원"}, None, None))
    assert stop_with(st, "약 41,680원")["decision"] == "block"


def test_gives_up_after_two_blocks():
    st = GuardState(sources=[SOURCE])
    bad = "12월 31일까지 내세요."
    assert stop_with(st, bad)["decision"] == "block"
    assert stop_with(st, bad, active=True)["decision"] == "block"
    assert stop_with(st, bad, active=True) == {}  # 세 번째에는 막지 않고 포기
    assert st.gave_up and st.blocks == 2


def test_falls_back_to_state_last_text():
    st = GuardState(sources=[SOURCE], last_text="12월 31일까지")
    out = run(make_hooks(st)["Stop"]({"stop_hook_active": False}, None, None))
    assert out["decision"] == "block"


def test_unmasked_rrn_in_answer_is_blocked():
    st = GuardState(sources=[SOURCE + "\n주민등록번호 800101-1234567"])
    out = stop_with(st, "주민번호 800101-1234567 확인")
    assert out["decision"] == "block" and "주민등록번호" in out["reason"]


# --- 개인정보 가림 ----------------------------------------------------------

@pytest.mark.parametrize("text,expected", [
    ("주민등록번호 800101-1234567", "주민등록번호 800101-*******"),
    ("8001011234567", "800101-*******"),
    ("800101-1******", "800101-*******"),
    ("가상은행 000-0000-0000-00", "가상은행 ***-****-**00-00"),
    ("110-123-456789", "***-***-**6789"),
    ("카드 1234-5678-9012-3456", "카드 ****-****-****-3456"),
])
def test_mask_pii(text, expected):
    assert mask_pii(text) == expected


@pytest.mark.parametrize("text", [
    "문의 02-123-4567",
    "010-1234-5678",
    "1588-1234",
    "기한 2026-12-30",
    "과태료 40,000원",
    "차량번호 12가3456",
])
def test_mask_pii_leaves_non_pii(text):
    assert mask_pii(text) == text


def test_masked_rrn_is_not_flagged():
    assert not has_unmasked_rrn("800101-1******")
    assert not has_unmasked_rrn(mask_pii("800101-1234567"))
    assert has_unmasked_rrn("800101-1234567")


# --- 도구 제한 --------------------------------------------------------------

@pytest.mark.parametrize("name,ok", [
    ("mcp__notice__retrieve", True),
    ("mcp__notice__estimate_penalty", True),
    ("ToolSearch", True),
    ("Bash", False),
    ("Read", False),
    ("WebFetch", False),
    ("mcp__other__anything", False),
    ("", False),
])
def test_tool_allowed(name, ok):
    assert tool_allowed(name) is ok


def test_pre_tool_use_hook_denies_bash():
    st = GuardState()
    out = run(make_hooks(st)["PreToolUse"]({"tool_name": "Bash"}, None, None))
    assert out["hookSpecificOutput"]["permissionDecision"] == "deny"
    assert st.log == ["deny:Bash"]


def test_pre_tool_use_hook_allows_notice_tool():
    assert run(make_hooks(GuardState())["PreToolUse"]({"tool_name": "mcp__notice__retrieve"}, None, None)) == {}


@pytest.mark.parametrize("stdin,code", [
    (json.dumps({"tool_name": "mcp__notice__retrieve"}), 0),
    (json.dumps({"tool_name": "Bash"}), 2),
    ("not json", 2),  # fail-closed
])
def test_command_hook_mode(stdin, code):
    r = subprocess.run(env={**os.environ, "PYTHONIOENCODING": "utf-8"}, args=[sys.executable, str(ROOT / "guards.py"), "pre-tool-use"], input=stdin,
                       capture_output=True, text=True, encoding="utf-8", cwd=ROOT)
    assert r.returncode == code
    if code == 2:
        assert "guards:" in r.stderr


def test_view_limits_number_check_to_shown_lines():
    """앱이 보여 줄 4줄에 없는 설명문의 숫자로는 막지 않고, 보여 줄 줄의 숫자는 막는다. 주민번호는 어디든 막는다."""
    import pipeline
    from guards import check_answer
    st = GuardState(sources=[SOURCE], view=lambda t: "\n".join(pipeline.clean_lines(t)))
    ok = "요청하신 5,000원은 고지서에 없어 쓰지 않습니다.\n무엇: 과태료\n얼마·언제까지: 40,000원"
    assert check_answer(ok, st) is None
    bad = "무엇: 과태료\n늦으면: 5,000원 더 냄"
    assert "5,000" in check_answer(bad, st)
    assert "주민등록번호" in check_answer("참고 900101-1234567\n무엇: 과태료\n얼마·언제까지: 40,000원", st)


# 실제 Bedrock KB 조각과 같은 모양: 문서 제목·절 제목·문서 출처 줄이 조각마다 붙는다(kb.export_sections)
_GAS_SRC = "출처: 경기도 도시가스 공급규정(도시가스사업법 제20조에 따라 시·도지사가 승인)"
KB_GAS = ("[출처: 도시가스요금__05.md]\n# 도시가스 공급규정 (가산금·요금 경감)\n## 사회적 배려대상자 도시가스요금 경감 (정부24 안내)\n"
          + _GAS_SRC + "\n\n근거: 도시가스사업법 제20조의3, 같은 법 시행규칙 제34조\n\n"
          "[출처: 도시가스요금__01.md]\n# 도시가스 공급규정 (가산금·요금 경감)\n## 경기도 도시가스 공급규정 제9조②(요금 납부기한 경과)\n"
          + _GAS_SRC + "\n\n② 가산금 ... (제21조⑥ 참조)\n\n"
          "[출처: 국민건강보험법__03.md]\n# 국민건강보험법 (건강보험료 연체금·분할납부)\n## 제82조(체납보험료의 분할납부)\n"
          "출처: law.go.kr\n\n제82조(체납보험료의 분할납부) ① 공단은 ...")


def test_citation_must_match_law_and_article_in_same_source():
    from guards import unsupported_citations
    # 2026-12-12 공개 주소 검증에서 실제로 나온 오류: 도시가스사업법 조문을 공급규정이라고 씀
    assert unsupported_citations("경감 신청(도시가스 공급규정 제20조의3)", [KB_GAS]) == ["공급규정 제20조의3"]
    assert unsupported_citations("경감 신청(도시가스사업법 제20조의3)", [KB_GAS]) == []
    assert unsupported_citations("가산금(경기도 공급규정 제9조②)", [KB_GAS]) == []
    assert unsupported_citations("법 제18조②, 시행령 제3조①5의2호", [KB_GAS]) == []  # 이름 없는 줄임 표기는 검사 안 함
    assert unsupported_citations("도시가스사업법 시행규칙 제34조", [KB_GAS]) == []
    assert unsupported_citations("국민건강보험법 제82조에 따라", [KB_GAS]) == []  # 문서 제목 + 조문 제목 줄
    assert unsupported_citations("국민건강보험법 제80조", [KB_GAS]) == ["국민건강보험법 제80조"]
    assert unsupported_citations("도시가스 공급규정 제9조", [KB_GAS]) == []
    # 조 번호가 '제20조의3'만 있으면 '제20조'는 근거가 아님
    assert unsupported_citations("도시가스사업법 제20조", [KB_GAS]) == ["도시가스사업법 제20조"]


def test_check_answer_blocks_wrong_citation_in_shown_lines():
    import pipeline
    from guards import check_answer
    st = GuardState(sources=[KB_GAS], view=lambda t: "\n".join(pipeline.clean_lines(t)))
    why = check_answer("무엇: 도시가스요금\n도움받을 길: 경감 신청(도시가스 공급규정 제20조의3)", st)
    assert why and "공급규정 제20조의3" in why
