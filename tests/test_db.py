"""기한 DB 테스트.

Value: protects=한 가구의 고지서가 다른 가구에 보이거나 바뀌지 않는 것, 알림 단계가 맞는 것;
fails_when=household_id 조건이 빠진 쿼리, 납부한 항목에 알림, 기한 지남 갱신 누락.
"""
import datetime as dt

import pytest

from mcp.server.mcpserver.exceptions import ToolError
from notice_server import (add_deadline, alert_level, connect, create_household, household_exists,
                           list_deadlines, list_household_deadlines, mark_paid, refresh_overdue)

TODAY = dt.date(2026, 12, 12)


@pytest.fixture
def conn(tmp_path):
    return connect(tmp_path / "t.db")


def test_household_token_format(conn):
    a = create_household(conn)
    assert household_exists(conn, a)
    assert not household_exists(conn, "nope")
    assert not household_exists(conn, None)
    assert not household_exists(conn, "x' OR '1'='1")
    assert len(a) >= 20 and a != create_household(conn)


def test_households_are_isolated(conn):
    a, b = create_household(conn), create_household(conn)
    ida = add_deadline(conn, a, "fine", "속도위반 과태료", 40000, "2026-12-30")
    add_deadline(conn, b, "local_tax", "자동차세", 120000, "2026-12-31")
    assert [r["title"] for r in list_deadlines(conn, a, TODAY)] == ["속도위반 과태료"]
    assert [r["title"] for r in list_deadlines(conn, b, TODAY)] == ["자동차세"]
    assert mark_paid(conn, b, ida) is False                      # 다른 가구는 못 바꿈
    assert list_deadlines(conn, a, TODAY)[0]["status"] == "open"
    assert mark_paid(conn, a, ida) is True


def test_add_requires_existing_household_and_valid_input(conn):
    with pytest.raises(ValueError):
        add_deadline(conn, "unknown-household-0000", "fine", "x", 1, "2026-12-30")
    a = create_household(conn)
    with pytest.raises(ValueError):
        add_deadline(conn, a, "fine", "x", 1, "2026.12.30")
    with pytest.raises(ValueError):
        add_deadline(conn, a, "court", "x", 1, "2026-12-30")


@pytest.mark.parametrize("days,status,level", [
    (10, "open", None), (8, "open", None), (7, "open", "D-7"), (4, "open", "D-7"),
    (3, "open", "D-3"), (2, "open", "D-3"), (1, "open", "D-1"), (0, "open", "today"),
    (-1, "open", "overdue"), (-5, "overdue", "overdue"),
    (1, "paid", None), (-3, "paid", None),
])
def test_alert_level(days, status, level):
    assert alert_level(days, status) == level


def test_list_marks_days_left_and_alerts(conn):
    a = create_household(conn)
    for title, due in [("D-1", "2026-12-13"), ("D-3", "2026-12-15"), ("D-7", "2026-12-19"), ("먼 날", "2027-02-01")]:
        add_deadline(conn, a, "fine", title, 10000, due)
    rows = list_deadlines(conn, a, TODAY)
    assert [(r["title"], r["days_left"], r["alert"]) for r in rows] == [
        ("D-1", 1, "D-1"), ("D-3", 3, "D-3"), ("D-7", 7, "D-7"), ("먼 날", 51, None)]


def test_paid_items_have_no_alert_and_sort_last(conn):
    a = create_household(conn)
    first = add_deadline(conn, a, "fine", "먼저", 10000, "2026-12-13")
    add_deadline(conn, a, "fine", "나중", 10000, "2026-12-20")
    mark_paid(conn, a, first)
    rows = list_deadlines(conn, a, TODAY)
    assert [r["title"] for r in rows] == ["나중", "먼저"]
    assert rows[1]["alert"] is None


def test_refresh_overdue_only_open_past_items(conn):
    a = create_household(conn)
    past = add_deadline(conn, a, "fine", "지남", 10000, "2026-12-11")
    paid = add_deadline(conn, a, "fine", "지났지만 냄", 10000, "2026-12-10")
    add_deadline(conn, a, "fine", "오늘", 10000, "2026-12-12")
    mark_paid(conn, a, paid)
    assert refresh_overdue(conn, TODAY) == 1
    status = {r["id"]: r["status"] for r in list_deadlines(conn, a, TODAY)}
    assert status[past] == "overdue" and status[paid] == "paid"
    assert refresh_overdue(conn, TODAY) == 0


def test_retrieve_without_kb_uses_local_index_or_errors(monkeypatch):
    """KB ID가 없으면 로컬 색인으로, 색인도 없으면 ToolError(빈 답을 지어내지 않음)."""
    import kb
    from notice_server import retrieve

    monkeypatch.delenv("CHAENGGIM_KB_ID", raising=False)
    monkeypatch.setattr(kb, "search", lambda q, k: (_ for _ in ()).throw(FileNotFoundError()))
    with pytest.raises(ToolError):
        retrieve("감경")
    monkeypatch.setattr(kb, "search", lambda q, k: [{"doc": "a.md", "section": "제1조", "text": "본문"}])
    assert retrieve("감경") == "[출처: a.md / 제1조]\n본문"
    with pytest.raises(ToolError):
        retrieve("감경", top_k=9)


def test_mcp_list_tool_uses_env_household(conn, tmp_path, monkeypatch):
    a, b = create_household(conn), create_household(conn)
    add_deadline(conn, a, "fine", "우리 집 과태료", 40000, "2099-12-30")
    add_deadline(conn, b, "fine", "옆집 과태료", 50000, "2099-12-30")
    monkeypatch.setenv("CHAENGGIM_DB", str(tmp_path / "t.db"))
    monkeypatch.setenv("CHAENGGIM_HOUSEHOLD", a)
    out = list_household_deadlines()
    assert "우리 집 과태료 40,000원" in out and "옆집" not in out
    monkeypatch.setenv("CHAENGGIM_HOUSEHOLD", "missing-household-xx")
    with pytest.raises(ToolError):
        list_household_deadlines()
