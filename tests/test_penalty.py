"""가산금 계산 경계 테스트 (과태료·지방세·건강보험료).

Value: protects=사용자에게 보여 주는 "늦으면 약 ○원"이 법령 계산식과 맞는 것;
fails_when=개월 수 세기, 상한, 45만원 기준, 30일 경계 중 하나가 틀릴 때.
"""
import datetime as dt

import pytest

from canon import unsupported
from mcp.server.mcpserver.exceptions import ToolError
from notice_server import add_months, estimate_penalty, estimate_text, months_elapsed, penalty_added

D = dt.date.fromisoformat


@pytest.mark.parametrize("due,n,expected", [
    ("2026-12-30", 1, "2027-01-30"),
    ("2027-01-31", 1, "2027-02-28"),
    ("2028-01-31", 1, "2028-02-29"),
    ("2026-12-31", 12, "2027-12-31"),
])
def test_add_months(due, n, expected):
    assert add_months(D(due), n) == D(expected)


@pytest.mark.parametrize("pay,months", [
    ("2026-12-30", 0), ("2027-01-29", 0), ("2027-01-30", 1), ("2027-03-29", 2), ("2027-03-30", 3),
])
def test_months_elapsed(pay, months):
    assert months_elapsed(D("2026-12-30"), D(pay)) == months


# 과태료 40,000원, 기한 2026-12-30: 3% = 1,200, 매달 1.2% = 480, 최대 75%
@pytest.mark.parametrize("pay,added", [
    ("2026-12-01", 0),          # 기한 전
    ("2026-12-30", 0),          # 기한 당일
    ("2026-12-31", 1200),       # 다음 날 3%
    ("2027-01-29", 1200),       # 1개월 미만
    ("2027-01-30", 1680),       # 1개월
    ("2027-12-30", 1200 + 480 * 12),
    ("2031-12-30", 30000),      # 60개월 = 75%
    ("2035-01-01", 30000),      # 60개월 넘어도 그대로
])
def test_fine(pay, added):
    assert penalty_added("fine", 40000, D("2026-12-30"), D(pay)) == added


# 지방세 100만원: 3% = 30,000, 매달 0.66% = 6,600, 최대 42.6%
@pytest.mark.parametrize("amount,pay,added", [
    (1_000_000, "2026-12-31", 0),
    (1_000_000, "2027-01-01", 30000),
    (1_000_000, "2027-01-31", 36600),
    (1_000_000, "2032-01-31", 426000),
    (1_000_000, "2040-01-01", 426000),
    (450_000, "2027-01-31", 13500 + 2970),   # 45만원은 월 가산 대상
    (449_999, "2027-01-31", 13499),          # 45만원 미만은 3%만
    (400_000, "2028-12-31", 12000),
])
def test_local_tax(amount, pay, added):
    assert penalty_added("local_tax", amount, D("2026-12-31"), D(pay)) == added


# 건강보험료 10만원, 기한 2026-12-10: 하루 1/1500(최대 2%), 30일 후 하루 1/6000, 합계 최대 5%
@pytest.mark.parametrize("days,added", [
    (0, 0), (1, 66), (15, 1000), (30, 2000), (31, 2016), (90, 3000), (210, 5000), (400, 5000),
])
def test_health_insurance(days, added):
    due = D("2026-12-10")
    assert penalty_added("health_insurance", 100_000, due, due + dt.timedelta(days=days)) == added


def test_unknown_type_rejected():
    with pytest.raises(ValueError):
        penalty_added("court", 1000, D("2026-12-30"), D("2027-01-30"))


def test_estimate_text_has_totals_and_differences():
    text = estimate_text("fine", 40000, "2026-12-30")
    assert "약 41,680원 (더 붙는 돈 약 1,680원)" in text
    assert "약 32,000원 (줄어드는 돈 약 8,000원)" in text  # 자진납부 20% 감경
    assert "약 20,000원 (줄어드는 돈 약 20,000원)" in text  # 수급자 등 50% 감경(시행령 제2조의2)
    assert "질서위반행위규제법 제24조" in text


def test_estimate_text_feeds_number_guard():
    """도구 결과를 근거로 쓰면 차액·합계 모두 guards 숫자 검사를 통과해야 한다."""
    source = "과태료 금액 40,000원\n의견제출 기한 2026. 12. 30."
    answer = "한 달 늦으면 약 41,680원으로 1,680원이 더 붙어요. 기한 안에 내면 32,000원만 내도 돼요."
    assert unsupported(answer, [source]) != []
    assert unsupported(answer, [source, estimate_text("fine", 40000, "2026-12-30")]) == []


def test_local_tax_under_threshold_note():
    assert "45만원 미만" in estimate_text("local_tax", 300000, "2026-12-31")


@pytest.mark.parametrize("args", [
    ("court", 1000, "2026-12-30"),
    ("fine", 0, "2026-12-30"),
    ("fine", 40000, "2026/12/30"),
])
def test_tool_rejects_bad_input(args):
    with pytest.raises(ToolError):
        estimate_penalty(*args)


def test_fine_text_warns_paying_reduced_amount_ends_objection():
    """시행령 제3조①5의2호: 감경액을 내면 의견제출·이의제기 불가 — 감경 안내와 함께 반드시 알린다."""
    text = estimate_text("fine", 40000, "2026-12-30")
    assert "이의제기를 할 수 없음" in text and "시행령 제3조①5의2호" in text
    assert "행정청 재량" in text and "함께 받을 수 있음" in text  # 50%는 범위 감경, 20%와 중복 가능
    assert "이의제기" not in estimate_text("local_tax", 253500, "2026-12-31")


def test_electricity_late_fee_two_months_max_3_percent():
    """한전 전기공급약관 제75조: 미납요금 × 1.5% × (연체일수/월력일수), 처음 1개월 + 다음 1개월."""
    due = dt.date(2026, 12, 25)  # 12월 = 31일, 다음 달 1월 = 31일
    assert penalty_added("electricity", 48620, due, due) == 0
    assert penalty_added("electricity", 48620, due, dt.date(2026, 12, 26)) == 48620 * 15 * 1 // (1000 * 31)
    assert penalty_added("electricity", 100000, due, due + dt.timedelta(days=31)) == 1500
    assert penalty_added("electricity", 100000, due, due + dt.timedelta(days=62)) == 3000
    assert penalty_added("electricity", 100000, due, due + dt.timedelta(days=400)) == 3000  # 두 달 뒤엔 더 안 붙음


def test_gas_late_fee_excludes_vat_and_stops_after_two():
    """경기도 도시가스 공급규정 제9조②: 부가세 제외 원금 × 2% × (체납일수/납기일이 속한 달의 일수), 연 2회."""
    due = dt.date(2026, 12, 31)
    base = 110000 * 10 // 11  # 100,000
    assert penalty_added("gas", 110000, due, due + dt.timedelta(days=31)) == base * 2 // 100
    assert penalty_added("gas", 110000, due, due + dt.timedelta(days=500)) == base * 4 // 100


def test_utility_texts_cite_rules():
    e = estimate_text("electricity", 48620, "2026-12-25")
    assert "약관 제75조" in e and "최대 3%" in e
    g = estimate_text("gas", 67749, "2026-12-31")
    assert "연 2회" in g and "지역 공급규정마다 다를 수 있어" in g
