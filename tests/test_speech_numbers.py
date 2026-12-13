import pytest

from speech_numbers import date_parts, money_parts, vocabulary


@pytest.mark.parametrize("n,words", [
    (0, "영 원"), (1, "일 원"), (11, "십 일 원"), (1010, "천 십 원"),
    (10000, "일 만 원"), (48620, "사 만 팔천 육백 이십 원"),
    (100000001, "일 억 일 원"), (101001001, "일 억 백 만 천 일 원"),
    (10**12 - 1, "구천 구백 구십 구 억 구천 구백 구십 구 만 구천 구백 구십 구 원"),
])
def test_money(n, words):
    assert money_parts(n) == words.split()
    assert set(money_parts(n)) <= vocabulary()


@pytest.mark.parametrize("n", [-1, 10**12, 0.1, True])
def test_invalid_money(n):
    with pytest.raises(ValueError):
        money_parts(n)


@pytest.mark.parametrize("due,words", [
    ("2026-06-25", "이천 이십 육 년 유월 이십오일"),
    ("2000-10-01", "이천 년 시월 일일"),
    ("1999-12-31", "천 구백 구십 구 년 십이월 삼십일일"),
    ("2099-11-10", "이천 구십 구 년 십일월 십일"),
    ("2024-02-29", "이천 이십 사 년 이월 이십구일"),
])
def test_dates(due, words):
    assert date_parts(due) == words.split()


@pytest.mark.parametrize("due", ["2026-02-29", "20261201", "2026-13-01"])
def test_invalid_dates(due):
    with pytest.raises(ValueError):
        date_parts(due)


def test_vocabulary_is_complete():
    parts = set(money_parts(0) + money_parts(100010000))
    for n in range(1, 10000):
        parts.update(money_parts(n))
    for month in range(1, 13):
        parts.update(date_parts(f"2026-{month:02}-01"))
    for day in range(1, 32):
        parts.update(date_parts(f"2026-01-{day:02}"))
    assert parts == vocabulary()
