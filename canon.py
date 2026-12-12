"""숫자 표준화: 고지서 원문과 Claude 답의 금액·날짜·전화번호를 같은 형태로 바꿔 비교한다.

- 금액 → 원 단위 정수 ("40,000원", "4만 원", "금40,000원", "4만2천원", "12만 3,450원")
- 날짜 → ISO "YYYY-MM-DD" ("2026. 12. 30.", "2026-12-30", "2026년 12월 30일", 연도 없는 "12월 30일")
- 전화 → 숫자만 ("02-123-4567", "(02) 123-4567", "1588-1234")

추출 순서는 날짜 → 전화 → 금액이다. 앞에서 찾은 부분은 지워서 날짜 숫자가 전화·금액으로
다시 잡히지 않게 한다. 숫자 충실성 검사는 이 세 종류만 본다(비율·기간 같은 다른 숫자는 대상 아님).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

_UNITS = {"억": 100_000_000, "만": 10_000, "천": 1_000, "백": 100}

# 연·월·일 (구분자 . - / 또는 년 월 일)
_DATE_FULL = re.compile(
    r"(?<!\d)(20\d{2})\s*(?:[.\-/]|년)\s*(\d{1,2})\s*(?:[.\-/]|월)\s*(\d{1,2})\s*(?:일|\.)?(?!\d)"
)
# 연도 없는 "12월 30일"
_DATE_MD = re.compile(
    r"(?<!\d)(\d{1,2})\s*월\s*(\d{1,2})\s*일"          # 12월 30일
    r"|(?<![\d.])(\d{1,2})\.\s*(\d{1,2})\.(?!\s*\d)"   # 12. 30.
)
# 지역번호/휴대폰 0으로 시작하는 번호, 대표번호 15xx·16xx·18xx-xxxx
_PHONE = re.compile(
    r"(?<!\d)(?:\(?0\d{1,2}\)?[\s.\-]?\d{3,4}[\s.\-]\d{4}|1[5-9]\d{2}[\s.\-]\d{4})(?!\d)"
)
# 금액: 숫자·쉼표·단위가 이어진 뒤 "원". 앞의 "금"은 허용.
# 반복되는 조각은 반드시 단위로 끝나야 해서 나누는 방법이 하나뿐이다(긴 숫자열에서 역추적 폭발 방지).
_AMOUNT = re.compile(
    r"(?:금\s*)?((?:\d[\d,]*+\s*(?:억|만|천|백)(?:\s*(?:억|만|천|백))*\s*)*(?:\d[\d,]*+)?)\s*원"
)
_AMOUNT_PART = re.compile(r"(\d[\d,]*)?\s*(억|만|천|백)?")


def _valid_date(y: int, m: int, d: int) -> bool:
    import datetime

    try:
        datetime.date(y, m, d)
        return True
    except ValueError:
        return False


def parse_amount(body: str) -> int | None:
    """'4만 2천', '12만 3,450', '40,000' 같은 금액 본문을 정수로."""
    total = 0
    section = 0
    seen = False
    for num, unit in _AMOUNT_PART.findall(body):
        if not num and not unit:
            continue
        seen = True
        n = int(num.replace(",", "")) if num else 0
        if unit in ("억", "만"):
            total += (section + n if (num or section) else 1) * _UNITS[unit]
            section = 0
        elif unit in ("천", "백"):
            section += (n if num else 1) * _UNITS[unit]
        else:
            section += n
    return total + section if seen else None


@dataclass
class Numbers:
    amounts: set[int] = field(default_factory=set)
    dates: set[str] = field(default_factory=set)
    phones: set[str] = field(default_factory=set)

    def __or__(self, other: "Numbers") -> "Numbers":
        return Numbers(self.amounts | other.amounts, self.dates | other.dates, self.phones | other.phones)


def default_year(text: str) -> int | None:
    """원문에서 처음 나온 전체 날짜의 연도. 연도 없는 날짜를 채울 때 쓴다."""
    for y, m, d in _DATE_FULL.findall(text):
        if _valid_date(int(y), int(m), int(d)):
            return int(y)
    return None


def extract(text: str, year: int | None = None) -> Numbers:
    """text에서 금액·날짜·전화번호를 표준형으로 뽑는다. year는 연도 없는 날짜에 붙일 연도."""
    out = Numbers()
    rest = text

    def take_date(mt: re.Match) -> str:
        y, m, d = (int(g) for g in mt.groups())
        if _valid_date(y, m, d):
            out.dates.add(f"{y:04d}-{m:02d}-{d:02d}")
        return " "

    rest = _DATE_FULL.sub(take_date, rest)

    def take_md(mt: re.Match) -> str:
        m, d = (int(g) for g in mt.groups() if g is not None)
        if year is not None and _valid_date(year, m, d):
            out.dates.add(f"{year:04d}-{m:02d}-{d:02d}")
        else:
            out.dates.add(f"????-{m:02d}-{d:02d}")  # 연도를 모르면 원문과 맞출 수 없게 표시
        return " "

    rest = _DATE_MD.sub(take_md, rest)

    def take_phone(mt: re.Match) -> str:
        out.phones.add(re.sub(r"\D", "", mt.group(0)))
        return " "

    rest = _PHONE.sub(take_phone, rest)

    for mt in _AMOUNT.finditer(rest):
        value = parse_amount(mt.group(1))
        if value is not None:
            out.amounts.add(value)
    return out


def unsupported(answer: str, sources: list[str], extra_amounts: set[int] | None = None) -> list[str]:
    """answer에 있으나 sources(원문·검색 문단)에 없는 숫자 목록. 비어 있으면 통과.

    extra_amounts: 코드가 계산한 값(estimate_penalty 결과 등)처럼 원문 밖이지만 허용할 금액.
    연도 없는 날짜는 원문 첫 전체 날짜의 연도로 채운다.
    """
    joined = "\n".join(sources)
    year = default_year(joined)
    allowed = extract(joined, year)
    got = extract(answer, year)
    amounts_ok = allowed.amounts | (extra_amounts or set())
    bad = [f"{v:,}원" for v in sorted(got.amounts - amounts_ok)]
    bad += sorted(got.dates - allowed.dates)
    bad += sorted(got.phones - allowed.phones)
    return bad
