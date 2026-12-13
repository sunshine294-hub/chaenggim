"""실제 가상 문서 평가 중 확인한 조문 혼동과 근거 누락을 재현한다."""
import pytest
from pipeline import verified_help


@pytest.mark.parametrize("doc,line,want", [
    ("local_tax", "어려우면 분할납부할 수 있습니다(지방세징수법 제25조).", "지방세징수법 제25조의2"),
    ("local_tax", "납부기한까지 내지 못하면 징수유예를 신청할 수 있습니다(지방세징수법 제25조의2).", "요건"),
    ("health_insurance", "24회 이내로 나눠 낼 수 있습니다(국민건강보험법 제82조).", "국민건강보험법 시행규칙 제55조"),
    ("gas", "요금 경감은 신청해야 받아요.", "도시가스사업법 제20조의3"),
    ("gas", "도시가스사업법 제20조의30에 따라 확인해요.", "도시가스사업법 제20조의3"),
    ("electricity", "한전 전기공급약관 제67조에 따라 무조건 확정됩니다.", "복지할인 대상"),
])
def test_reviewed_fallback(doc, line, want):
    result = verified_help(doc, ["도움받을 길: " + line])
    assert want in result and line not in result


def test_preserve_grounded_text():
    line = "도움받을 길: 재해로 납부가 어려우면 지방세징수법 제25조의2에 따른 징수유예를 문의하세요."
    assert verified_help("local_tax", [line]) == line
