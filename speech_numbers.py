"""금액과 날짜를 미리 녹음한 한국어 음성 조각으로 나눈다."""
from datetime import date


_DIGITS = "영일이삼사오육칠팔구"
_MONTHS = ("일월", "이월", "삼월", "사월", "오월", "유월", "칠월", "팔월", "구월", "시월", "십일월", "십이월")


def _group(n: int) -> list[str]:
    """네 자리 이하의 양수에서 천·백·십 앞의 일은 생략한다."""
    parts = []
    for scale, unit in ((1000, "천"), (100, "백"), (10, "십"), (1, "")):
        digit, n = divmod(n, scale)
        if digit:
            parts.append(unit if digit == 1 and unit else _DIGITS[digit] + unit)
    return parts


def money_parts(amount: int) -> list[str]:
    if type(amount) is not int or not 0 <= amount < 10**12:
        raise ValueError("금액은 0원부터 1조 원 미만까지의 정수여야 합니다.")
    if amount == 0:
        return ["영", "원"]
    parts = []
    for scale, unit in ((10**8, "억"), (10000, "만"), (1, "")):
        group, amount = divmod(amount, scale)
        if group:
            parts.extend(_group(group))
            if unit:
                parts.append(unit)
    return parts + ["원"]


def date_parts(due: str) -> list[str]:
    day = date.fromisoformat(due)
    if day.isoformat() != due:
        raise ValueError("날짜는 YYYY-MM-DD 형식이어야 합니다.")
    return _group(day.year) + ["년", _MONTHS[day.month - 1], "".join(_group(day.day)) + "일"]


def vocabulary() -> set[str]:
    parts = {"영", "억", "만", "원", "년", *_MONTHS}
    for scale in (1, 10, 100, 1000):
        for n in range(1, 10):
            parts.update(_group(n * scale))
    parts.update("".join(_group(n)) + "일" for n in range(1, 32))
    return parts
