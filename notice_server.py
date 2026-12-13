"""챙김 MCP 서버(notice): Claude가 쓰는 도구 4개와, 앱이 직접 쓰는 기한 DB 함수.

Claude에게 열린 도구 (mcp__notice__*)
- retrieve(query)            : Bedrock Knowledge Base에서 법령·감경 안내 문단 검색
- estimate_penalty(...)      : 과태료·지방세·건강보험료를 늦게 낼 때 금액을 코드로 계산
- check_reductions(...)      : 가족 상황과 기한 종류로 감면·감경 안내
- list_household_deadlines() : 이 가구의 기한 목록(읽기 전용)

기한 추가·납부 표시는 MCP 도구로 열지 않는다. 사용자가 "사진과 같아요"를 누른 뒤에만
앱이 add_deadline을 직접 부른다(R2). 가구는 Claude가 고르지 못하게 환경변수
CHAENGGIM_HOUSEHOLD로 정한다(R4).

모든 결과는 사람이 읽는 한국어 문자열로 돌려준다. JSON으로 돌려주면 "원"이 \\uc6d0으로
바뀌어 guards의 숫자 검사가 도구 결과 숫자를 알아보지 못한다.

가산금 근거 (law.go.kr 원문 확인, 2026-12-12)
- 과태료: 질서위반행위규제법 제24조. 기한 경과 시 3%, 이후 1개월마다 1.2%(최대 60개월) → 최대 75%.
- 지방세(고지분): 지방세기본법 제55조①3·4호·④, 시행령 제34조②. 기한 경과 시 3%,
  이후 1개월마다 0.66%(최대 60개월, 1개월 미만은 없음) → 최대 42.6%.
  고지서별·세목별 세액 45만원 미만이면 월 가산 없음.
- 건강보험료: 국민건강보험법 제80조①1호·②1호. 30일까지 하루 1/1500(최대 2%),
  30일 후 하루 1/6000 추가, 합계 최대 5%.
"""
from __future__ import annotations

import calendar
import datetime as dt
import os
import re
import secrets
import sqlite3
from contextlib import closing
from pathlib import Path

from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations

DOC_TYPES = {"fine": "과태료", "local_tax": "지방세", "health_insurance": "건강보험료",
             "electricity": "전기요금", "gas": "도시가스요금"}
LAW = {
    "fine": "질서위반행위규제법 제24조",
    "local_tax": "지방세기본법 제55조, 같은 법 시행령 제34조",
    "health_insurance": "국민건강보험법 제80조",
    "electricity": "한전 전기공급약관 제75조",
    "gas": "도시가스 공급규정(경기도 공급규정 제9조② 기준, 지역마다 다를 수 있음)",
}
LOCAL_TAX_MONTHLY_MIN = 450_000
DEFAULT_DB = Path(__file__).resolve().parent / "data" / "chaenggim.db"
_TOKEN = re.compile(r"^[A-Za-z0-9_-]{16,64}$")


# --- 가산금 계산 -------------------------------------------------------------

def add_months(d: dt.date, n: int) -> dt.date:
    """n개월 뒤 같은 날. 그 달에 그 날이 없으면 말일."""
    y, m = divmod(d.month - 1 + n, 12)
    year, month = d.year + y, m + 1
    last = (dt.date(year + month // 12, month % 12 + 1, 1) - dt.timedelta(days=1)).day
    return dt.date(year, month, min(d.day, last))


def months_elapsed(due: dt.date, pay: dt.date) -> int:
    """납부기한 다음 날부터 꽉 찬 개월 수(1개월 미만은 버림)."""
    k = 0
    while k < 600 and add_months(due, k + 1) <= pay:
        k += 1
    return k


def penalty_added(doc_type: str, amount: int, due: dt.date, pay: dt.date) -> int:
    """pay 날 낼 때 원금에 더해지는 금액(원 미만 버림)."""
    if doc_type not in DOC_TYPES:
        raise ValueError(f"알 수 없는 종류: {doc_type}")
    if amount < 0:
        raise ValueError("금액은 0 이상이어야 합니다")
    if pay <= due:
        return 0
    if doc_type == "fine":
        months = min(months_elapsed(due, pay), 60)
        return amount * 3 // 100 + amount * 12 * months // 1000
    if doc_type == "local_tax":
        base = amount * 3 // 100
        if amount < LOCAL_TAX_MONTHLY_MIN:
            return base
        months = min(months_elapsed(due, pay), 60)
        return base + amount * 66 * months // 10000
    if doc_type in ("electricity", "gas"):
        return _utility_late_fee(doc_type, amount, due, pay)
    days = (pay - due).days  # health_insurance
    first = min(amount * min(days, 30) // 1500, amount * 20 // 1000)
    extra = amount * max(days - 30, 0) // 6000
    return min(first + extra, amount * 50 // 1000)


def _month_days(d: dt.date) -> int:
    return calendar.monthrange(d.year, d.month)[1]


def _utility_late_fee(doc_type: str, amount: int, due: dt.date, pay: dt.date) -> int:
    """연체 두 달까지만, 하루 단위로 나눠 붙는다.
    전기(약관 제75조): 미납요금 × 1.5% × (연체일수/월력일수), 처음 1개월 + 다음 1개월 → 최대 3%.
    도시가스(경기도 공급규정 제9조②): 미납원금(부가세 제외) × 2% × (체납일수/납기일이 속한 달의 일수), 연 2회까지 → 최대 약 4%.
    고지서 금액에는 부가세가 들어 있으므로 도시가스는 금액 × 10/11을 원금으로 본다(추정)."""
    days = (pay - due).days
    m1 = _month_days(due)
    if doc_type == "electricity":
        base, num, den = amount, 15, 1000
        m2 = _month_days(add_months(due.replace(day=1), 1))
    else:
        base, num, den = amount * 10 // 11, 2, 100
        m2 = m1
    first = base * num * min(days, m1) // (den * m1)
    second = base * num * min(max(days - m1, 0), m2) // (den * m2)
    return first + second


def won(n: int) -> str:
    return f"{n:,}원"


def estimate_text(doc_type: str, amount: int, due_date: str, pay_date: str | None = None) -> str:
    due = dt.date.fromisoformat(due_date)
    points = [("기한 안에 내면", due), ("기한 다음 날", due + dt.timedelta(days=1)),
              ("1개월 지나면", add_months(due, 1)), ("3개월 지나면", add_months(due, 3)),
              ("1년 지나면", add_months(due, 12))]
    if pay_date:
        points.append((f"{pay_date}에 내면", dt.date.fromisoformat(pay_date)))
    lines = [f"[{DOC_TYPES[doc_type]} {won(amount)}, 납부기한 {due.isoformat()}, 근거 {LAW[doc_type]}]"]
    for label, day in points:
        add = penalty_added(doc_type, amount, due, day)
        lines.append(f"- {label}({day.isoformat()}): 약 {won(amount + add)} (더 붙는 돈 약 {won(add)})")
    if doc_type == "fine":
        cut = amount * 20 // 100
        lines.append(f"- 사전통지서라면 의견제출 기한 안에 자진 납부 시 20% 감경: 약 {won(amount - cut)} "
                     f"(줄어드는 돈 약 {won(cut)}). 감경된 금액을 내면 절차가 끝나 의견제출·이의제기를 할 수 없음"
                     f"(법 제18조②, 시행령 제3조①5의2호)")
        half = amount * 50 // 100
        lines.append(f"- 기초생활수급자·한부모 보호대상자·중증 장애인·국가유공자 상이 1~3급·미성년자가 의견제출 때 "
                     f"증빙을 내면 50% 범위에서 감경 가능(행정청 재량, 체납 중이면 제외, 자진납부 감경과 함께 받을 수 있음): 약 {won(amount - half)} (줄어드는 돈 약 {won(half)})")
    if doc_type == "electricity":
        lines.append("- 연체료는 납기 다음 날부터 하루 단위로 붙고, 처음 1개월과 다음 1개월(합계 최대 3%)까지만 붙습니다. "
                     "다음 달 요금에 더해 청구될 수 있습니다(약관 제75조). 주택용은 분할납부를 신청할 수 있습니다(약관 제74조⑤).")
    if doc_type == "gas":
        lines.append("- 가산금은 부가세를 뺀 미납 원금에 월 2%를 하루 단위로 나눠 연 2회까지 붙습니다(최대 약 4%). "
                     "부가세는 고지 금액의 11분의 1로 추정했습니다. 지역 공급규정마다 다를 수 있어 도시가스사에 확인하세요.")
    if doc_type == "local_tax" and amount < LOCAL_TAX_MONTHLY_MIN:
        lines.append("- 세액 45만원 미만이라 매달 붙는 가산세는 없습니다(고지서별·세목별 기준).")
    if doc_type == "local_tax":
        lines.append("- 45만원 기준은 세목별입니다. 여러 세목(예: 재산세+지방교육세) 합계로 계산했다면 실제보다 조금 클 수 있습니다.")
    lines.append("※ 법령 계산식으로 낸 추정치입니다. 실제 금액은 고지한 기관에 확인하세요.")
    return "\n".join(lines)


# --- 기한 DB (가구별) --------------------------------------------------------

SCHEMA = """
CREATE TABLE IF NOT EXISTS households (
  id TEXT PRIMARY KEY,
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS deadlines (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  household_id TEXT NOT NULL REFERENCES households(id),
  doc_type TEXT NOT NULL,
  title TEXT NOT NULL,
  amount INTEGER NOT NULL CHECK (amount >= 0),
  due_date TEXT NOT NULL,
  phone TEXT,
  status TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'paid', 'overdue')),
  created_at TEXT NOT NULL,
  paid_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_deadlines_hh ON deadlines(household_id, due_date);
"""

STAGE_LABELS = {"unknown": "기한 종류 미확인", "opinion": "의견 제출 기한", "payment": "납부 기한"}
PROGRESS_LABELS = {"none": "기록 없음", "planned": "신청 예정", "applied": "신청함",
                   "confirmed": "적용 확인", "recheck": "다시 확인 필요"}

# 이전 DB의 납부 이력과 제목을 보존한다. 제목만 보고 기한의 성격을 추정하지 않는다.
_EXTRA_COLUMNS = {
    "stage": "TEXT NOT NULL DEFAULT 'unknown' CHECK (stage IN ('unknown','opinion','payment'))",
    "share_amount": "INTEGER NOT NULL DEFAULT 1 CHECK (share_amount IN (0,1))",
    "completed_at": "TEXT",
    "progress": "TEXT NOT NULL DEFAULT 'none' CHECK (progress IN ('none','planned','applied','confirmed','recheck'))",
    "verified_saving": """INTEGER CHECK (verified_saving IS NULL OR
        (typeof(verified_saving) = 'integer' AND verified_saving >= 0 AND progress = 'confirmed' AND share_amount = 1))""",
}


def connect(path: str | Path | None = None) -> sqlite3.Connection:
    path = Path(path or os.environ.get("CHAENGGIM_DB") or DEFAULT_DB)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA foreign_keys = ON")
        # 앱과 매일 갱신 작업이 동시에 시작해도 한 번만 추가한다. 실패하면 DDL도 모두 취소한다.
        with conn:
            conn.executescript("BEGIN IMMEDIATE;\n" + SCHEMA)
            existing = {row["name"] for row in conn.execute("PRAGMA table_info(deadlines)")}
            for name, definition in _EXTRA_COLUMNS.items():
                if name not in existing:
                    conn.execute(f"ALTER TABLE deadlines ADD COLUMN {name} {definition}")
    except sqlite3.Error:
        conn.close()
        raise
    return conn


def _now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


def create_household(conn) -> str:
    token = secrets.token_urlsafe(16)
    with conn:
        conn.execute("INSERT INTO households(id, created_at) VALUES (?, ?)", (token, _now()))
    return token


def household_exists(conn, token: str | None) -> bool:
    if not token or not _TOKEN.match(token):
        return False
    return conn.execute("SELECT 1 FROM households WHERE id = ?", (token,)).fetchone() is not None


def add_deadline(conn, household_id: str, doc_type: str, title: str, amount: int,
                 due_date: str, phone: str | None = None, *, stage: str = "unknown",
                 share_amount: bool = True) -> int:
    if not household_exists(conn, household_id):
        raise ValueError("없는 가구입니다")
    if doc_type not in DOC_TYPES and doc_type != "other":
        raise ValueError(f"알 수 없는 종류: {doc_type}")
    if stage not in STAGE_LABELS or not isinstance(share_amount, bool):
        raise ValueError("기한 종류나 공유 설정이 올바르지 않습니다.")
    due_date = dt.date.fromisoformat(due_date).isoformat()
    if not share_amount:
        # 원문 제목이나 문의 번호에도 개인정보가 있을 수 있으므로 SQL 실행 전에 제외한다.
        title, amount, phone = DOC_TYPES.get(doc_type, "기타 고지서"), 0, None
    with conn:
        cur = conn.execute(
            "INSERT INTO deadlines(household_id, doc_type, title, amount, due_date, phone, created_at, stage, share_amount)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (household_id, doc_type, title, int(amount), due_date, phone, _now(), stage, share_amount))
    return cur.lastrowid


def alert_level(days_left: int, status: str) -> str | None:
    if status == "paid":
        return None
    if days_left < 0:
        return "overdue"
    if days_left == 0:
        return "today"
    for limit in (1, 3, 7):
        if days_left <= limit:
            return f"D-{limit}"
    return None


def list_deadlines(conn, household_id: str, today: dt.date | None = None) -> list[dict]:
    today = today or dt.date.today()
    rows = conn.execute(
        "SELECT * FROM deadlines WHERE household_id = ? "
        "ORDER BY (status = 'paid' OR completed_at IS NOT NULL), due_date, id",
        (household_id,)).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        d["share_amount"] = bool(r["share_amount"])
        if not d["share_amount"]:
            d["amount"] = d["phone"] = d["verified_saving"] = None
            d["title"] = DOC_TYPES.get(r["doc_type"], "기타 고지서")
        d["completed"] = r["status"] == "paid" or r["completed_at"] is not None
        d["days_left"] = (dt.date.fromisoformat(r["due_date"]) - today).days
        d["alert"] = None if d["completed"] else alert_level(d["days_left"], r["status"])
        out.append(d)
    return out


def mark_paid(conn, household_id: str, deadline_id: int) -> bool:
    """이전 버전의 명시적 납부 표시. 의견 제출은 납부로 처리하지 않는다."""
    with conn:
        cur = conn.execute(
            "UPDATE deadlines SET status = 'paid', paid_at = COALESCE(paid_at, ?), completed_at = NULL "
            "WHERE id = ? AND household_id = ? AND stage != 'opinion'",
            (_now(), deadline_id, household_id))
    return cur.rowcount == 1


def set_completed(conn, household_id: str, deadline_id: int, done: bool) -> bool:
    """기한 처리와 감면 신청 기록은 별개다. 납부를 뜻하지 않는 완료는 completed_at에 기록한다."""
    if not isinstance(done, bool):
        raise ValueError("처리 여부가 올바르지 않습니다.")
    with conn:
        if done:
            cur = conn.execute(
                """UPDATE deadlines SET
                    status = CASE WHEN stage = 'payment' OR status = 'paid' THEN 'paid' ELSE 'open' END,
                    paid_at = CASE WHEN stage = 'payment' OR status = 'paid' THEN COALESCE(paid_at, :now) END,
                    completed_at = CASE WHEN stage != 'payment' AND status != 'paid' THEN COALESCE(completed_at, :now) END
                WHERE id = :id AND household_id = :hh""",
                {"now": _now(), "id": deadline_id, "hh": household_id})
        else:
            cur = conn.execute(
                "UPDATE deadlines SET status = CASE WHEN due_date < ? THEN 'overdue' ELSE 'open' END, "
                "paid_at = NULL, completed_at = NULL WHERE id = ? AND household_id = ?",
                (dt.date.today().isoformat(), deadline_id, household_id))
    return cur.rowcount == 1


def set_progress(conn, household_id: str, deadline_id: int, progress: str,
                 verified_saving: int | None = None) -> bool:
    """사용자가 직접 확인한 적용액만 선택적으로 기록한다. 확인을 취소하면 금액도 지운다."""
    if progress not in PROGRESS_LABELS:
        raise ValueError("신청 상태가 올바르지 않습니다.")
    if verified_saving is not None and (
        progress != "confirmed" or type(verified_saving) is not int or not 0 <= verified_saving <= 2**63 - 1
    ):
        raise ValueError("적용을 확인했을 때만 할인액을 0원 이상의 정수로 기록할 수 있습니다.")
    with conn:
        cur = conn.execute(
            "UPDATE deadlines SET progress = ?, verified_saving = ? "
            "WHERE id = ? AND household_id = ? AND (share_amount = 1 OR ? IS NULL)",
            (progress, verified_saving, deadline_id, household_id, verified_saving))
    return cur.rowcount == 1


def refresh_overdue(conn, today: dt.date | None = None) -> int:
    """매일 cron: 기한이 지난 미납 항목을 overdue로. 바뀐 개수를 돌려준다."""
    today = today or dt.date.today()
    with conn:
        cur = conn.execute("UPDATE deadlines SET status = 'overdue' "
                           "WHERE status = 'open' AND completed_at IS NULL AND due_date < ?",
                           (today.isoformat(),))
    return cur.rowcount


# --- MCP 도구 ----------------------------------------------------------------

mcp = MCPServer("notice")
READ_ONLY = ToolAnnotations(read_only_hint=True, open_world_hint=False)


@mcp.tool(title="법령·감경 안내 검색", annotations=READ_ONLY)
def retrieve(query: str, top_k: int = 4) -> str:
    """고지서 관련 법령 조문과 감경·분할납부 안내를 Knowledge Base에서 찾는다.
    답을 만들지 않고 근거 문단과 출처만 돌려준다. top_k는 1~8."""
    if not 1 <= top_k <= 8:
        raise ToolError("top_k는 1~8 사이여야 합니다.")
    kb_id = os.environ.get("CHAENGGIM_KB_ID")
    if not kb_id:  # 개발·테스트용: 같은 문서로 만든 로컬 Titan 색인(kb.py)
        import kb

        try:
            hits = kb.search(query, top_k)
        except FileNotFoundError as e:
            raise ToolError("Knowledge Base가 설정되지 않았습니다.") from e
        return "\n\n".join(f"[출처: {h['doc']} / {h['section']}]\n{h['text']}" for h in hits)
    import boto3
    from botocore.exceptions import ClientError

    try:
        resp = boto3.client("bedrock-agent-runtime", region_name=os.environ.get("AWS_REGION", "us-east-1")
                            ).retrieve(knowledgeBaseId=kb_id, retrievalQuery={"text": query},
                                       retrievalConfiguration={"vectorSearchConfiguration": {"numberOfResults": top_k}})
    except ClientError as e:
        raise ToolError(f"검색 실패: {e.response['Error']['Code']}") from e
    parts = []
    for r in resp["retrievalResults"]:
        src = r.get("location", {}).get("s3Location", {}).get("uri", "").rsplit("/", 1)[-1]
        parts.append(f"[출처: {src}]\n{r['content']['text']}")
    return "\n\n".join(parts) or "관련 문단을 찾지 못했습니다."


@mcp.tool(title="늦게 내면 얼마인지 계산", annotations=READ_ONLY)
def estimate_penalty(doc_type: str, amount: int, due_date: str, pay_date: str | None = None) -> str:
    """고지서 원금과 납부기한으로 늦게 낼 때 금액을 법령 계산식으로 계산한다.
    doc_type: fine(과태료) | local_tax(지방세) | health_insurance(건강보험료) | electricity(전기요금) | gas(도시가스요금).
    amount: 원 단위 정수. due_date, pay_date: YYYY-MM-DD. 차액도 함께 돌려주니 직접 계산하지 말 것."""
    if doc_type not in DOC_TYPES:
        raise ToolError("doc_type은 fine, local_tax, health_insurance, electricity, gas 중 하나입니다. 다른 문서는 계산하지 않습니다.")
    if not 0 < amount <= 10_000_000_000:
        raise ToolError("금액이 올바르지 않습니다.")
    try:
        return estimate_text(doc_type, amount, due_date, pay_date)
    except ValueError as e:
        raise ToolError(f"날짜 형식이 올바르지 않습니다: {e}") from e


@mcp.tool(title="가족 상황으로 감면·감경 판별", annotations=READ_ONLY)
def check_reductions(doc_type: str, conditions: list[str], amount: int | None = None,
                     stage: str = "unknown", due_date: str | None = None) -> str:
    """가족 상황(conditions)으로 이 고지서에서 받을 수 있는 감면·감경·분할납부를 조문 근거와 함께 돌려준다.
    doc_type: fine | local_tax | health_insurance | electricity | gas.
    stage: opinion(의견 제출) | payment(납부) | unknown(종류 미확인). due_date: 확인한 기한 YYYY-MM-DD.
    conditions: reductions.CONDITIONS의 키 목록(예: ["livelihood", "three_kids"]). 금액은 이 결과에 있는 숫자만 쓸 것."""
    from reductions import CONDITIONS, check_text

    if doc_type not in DOC_TYPES:
        raise ToolError("지원하지 않는 고지서 종류입니다.")
    unknown = [c for c in conditions if c not in CONDITIONS]
    if unknown:
        raise ToolError(f"알 수 없는 조건: {unknown}. 가능한 조건: {list(CONDITIONS)}")
    if stage not in STAGE_LABELS:
        raise ToolError("기한 종류를 확인해 주세요.")
    if due_date is not None:
        try:
            due_date = dt.date.fromisoformat(due_date).isoformat()
        except ValueError as e:
            raise ToolError("기한은 YYYY-MM-DD 형식으로 입력해 주세요.") from e
    return check_text(doc_type, conditions, amount, stage=stage, due_date=due_date)


@mcp.tool(title="우리 집 기한 목록", annotations=READ_ONLY)
def list_household_deadlines() -> str:
    """이 가구에 저장된 고지서 기한 목록(남은 날, 상태)을 돌려준다."""
    hh = os.environ.get("CHAENGGIM_HOUSEHOLD")
    with closing(connect()) as conn:
        if not household_exists(conn, hh):
            raise ToolError("가구 정보가 없습니다.")
        rows = list_deadlines(conn, hh)
    if not rows:
        return "저장된 기한이 없습니다."
    lines = []
    for r in rows:
        amount = won(r["amount"]) if r["amount"] is not None else "금액 비공개"
        if r["completed"]:
            status = "납부 완료" if r["status"] == "paid" else (
                "의견 제출 완료" if r["stage"] == "opinion" else "처리 완료")
        else:
            status = "기한 지남" if r["days_left"] < 0 else ("오늘까지" if not r["days_left"] else f"D-{r['days_left']}")
        line = f"- {r['title']} {amount}, {STAGE_LABELS[r['stage']]} {r['due_date']}, {status}"
        if r["progress"] != "none":
            line += f", 감면 {PROGRESS_LABELS[r['progress']]}"
        if r["verified_saving"] is not None:
            line += f" (사용자가 확인한 할인액 {won(r['verified_saving'])})"
        lines.append(line)
    return "\n".join(lines)


if __name__ == "__main__":
    mcp.run()
