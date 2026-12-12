"""canon.py 표 기반 테스트.

Value: protects=쉬운 말로 바꾼 숫자를 원문과 같은 값으로 보고, 지어낸 숫자는 잡는다;
fails_when=형식 하나의 파싱이 깨지거나 날짜 숫자가 금액·전화로 새어 들어갈 때.
"""
import pytest

from canon import extract, parse_amount, unsupported

SOURCE = (
    "과태료 금액 40,000원\n의견제출 기한 2026. 12. 30.\n위반일시 2026. 11. 20. 14:32\n"
    "문의 02-123-4567\n납부 계좌 가상은행 000-0000-0000-00"
)


@pytest.mark.parametrize("text,expected", [
    ("40,000원", {40000}),
    ("4만 원", {40000}),
    ("4만원", {40000}),
    ("금40,000원", {40000}),
    ("금 40,000원정", {40000}),
    ("4만2천원", {42000}),
    ("12만 3,450원", {123450}),
    ("1억 2천만 원", {120000000}),
    ("3천원", {3000}),
    ("40000원과 1,200원", {40000, 1200}),
])
def test_amounts(text, expected):
    assert extract(text).amounts == expected


@pytest.mark.parametrize("text,expected", [
    ("2026. 12. 30.", {"2026-12-30"}),
    ("2026.12.30", {"2026-12-30"}),
    ("2026-12-30", {"2026-12-30"}),
    ("2026/12/30", {"2026-12-30"}),
    ("2026년 12월 30일", {"2026-12-30"}),
    ("2026년12월30일까지", {"2026-12-30"}),
])
def test_full_dates(text, expected):
    assert extract(text).dates == expected


@pytest.mark.parametrize("text,expected", [
    ("12월 30일까지", {"2026-12-30"}),
    ("12. 30.까지", {"2026-12-30"}),
])
def test_dates_without_year_use_given_year(text, expected):
    assert extract(text, year=2026).dates == expected


def test_date_without_year_and_no_year_is_unmatchable():
    assert extract("12월 30일").dates == {"????-12-30"}


@pytest.mark.parametrize("text,expected", [
    ("02-123-4567", {"021234567"}),
    ("(02) 123-4567", {"021234567"}),
    ("010-1234-5678", {"01012345678"}),
    ("1588-1234", {"15881234"}),
])
def test_phones(text, expected):
    assert extract(text).phones == expected


@pytest.mark.parametrize("text", [
    "2026. 12. 30.",            # 날짜 숫자가 금액·전화로 새면 안 됨
    "100분의 20을 감경",         # 비율은 대상 아님
    "1천분의 12의 중가산금",
    "1.2%씩, 60개월까지",
    "14:32",
])
def test_non_targets_produce_no_amount_or_phone(text):
    got = extract(text)
    assert got.amounts == set() and got.phones == set()


def test_invalid_date_ignored():
    assert extract("2026. 13. 45.").dates == set()


@pytest.mark.parametrize("answer", [
    "과태료 4만 원을 12월 30일까지 내세요. 문의 02-123-4567",
    "40,000원을 2026년 12월 30일까지, 궁금하면 (02) 123-4567",
    "금액: 4만원 / 기한: 12. 30.",
])
def test_rewritten_answer_passes(answer):
    assert unsupported(answer, [SOURCE]) == []


@pytest.mark.parametrize("answer,bad", [
    ("과태료 4만 원을 12월 31일까지 내세요.", ["2026-12-31"]),
    ("과태료 40만 원입니다.", ["400,000원"]),
    ("문의는 02-123-4568", ["021234568"]),
    ("2025년 12월 30일까지", ["2025-12-30"]),
])
def test_fabricated_numbers_are_caught(answer, bad):
    assert unsupported(answer, [SOURCE]) == bad


def test_computed_amount_allowed_only_when_passed():
    answer = "기한을 넘기면 41,200원이 돼요."
    assert unsupported(answer, [SOURCE]) == ["41,200원"]
    assert unsupported(answer, [SOURCE], extra_amounts={41200}) == []


def test_retrieved_passage_counts_as_source():
    answer = "늦으면 1,200원이 더 붙을 수 있어요."
    assert unsupported(answer, [SOURCE, "중가산금 예: 1,200원"]) == []


def test_long_digit_run_is_fast():
    """정규식 역추적 폭발 회귀 방지: 긴 숫자열(원 없음)도 즉시 끝나야 한다."""
    import time

    t = time.time()
    extract("1" * 5000 + " 끝 " + "2," * 2000)
    assert time.time() - t < 1.0


def test_parse_amount_empty():
    assert parse_amount("") is None
