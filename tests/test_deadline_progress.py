"""이전 DB 보존, 가족별 격리, 의견 제출과 납부 구분, 감면 후속 기록을 검증한다."""
import datetime as dt
import sqlite3
from contextlib import closing

import pytest

import notice_server as ns


@pytest.fixture
def db(tmp_path, monkeypatch):
    path = tmp_path / "household.db"
    monkeypatch.setenv("CHAENGGIM_DB", str(path))
    with closing(ns.connect(path)) as conn:
        hh = ns.create_household(conn)
        monkeypatch.setenv("CHAENGGIM_HOUSEHOLD", hh)
        yield conn, hh


def test_upgrade_preserves_old_rows_and_is_repeatable(tmp_path):
    path = tmp_path / "old.db"
    with closing(sqlite3.connect(path)) as old:
        old.executescript(ns.SCHEMA)
        hh = ns.create_household(old)
        with old:
            old.execute(
                """INSERT INTO deadlines(household_id,doc_type,title,amount,due_date,phone,status,created_at,paid_at)
                   VALUES (?, 'fine','기존 과태료',12345,'2026-12-01','123','paid','start','paid-time')""", (hh,))
    for _ in range(2):
        with closing(ns.connect(path)) as conn:
            row, = ns.list_deadlines(conn, hh)
            assert row["title"] == "기존 과태료" and row["amount"] == 12345 and row["phone"] == "123"
            assert row["paid_at"] == "paid-time" and row["completed"] and row["alert"] is None
            assert row["stage"] == "unknown" and row["share_amount"] and row["progress"] == "none"


def test_upgrade_failure_rolls_back_all_added_columns(tmp_path, monkeypatch):
    path = tmp_path / "old.db"
    with closing(sqlite3.connect(path)) as old:
        old.executescript(ns.SCHEMA)
        hh = ns.create_household(old)
    monkeypatch.setitem(ns._EXTRA_COLUMNS, "invalid_migration", "INTEGER NOT NULL CHECK (")
    with pytest.raises(sqlite3.OperationalError):
        ns.connect(path)
    with closing(sqlite3.connect(path)) as old:
        assert "stage" not in {r[1] for r in old.execute("PRAGMA table_info(deadlines)")}
        assert ns.household_exists(old, hh)


@pytest.mark.parametrize("stage,word", [
    ("opinion", "의견 제출 완료"), ("payment", "납부 완료"), ("unknown", "처리 완료"),
])
def test_completion_reversible_and_independent_of_reduction(db, stage, word):
    conn, hh = db
    item = ns.add_deadline(conn, hh, "fine", "과태료", 33000, "2000-01-01", stage=stage)
    assert ns.set_progress(conn, hh, item, "applied")
    assert ns.refresh_overdue(conn) == 1
    if stage == "opinion":
        assert not ns.mark_paid(conn, hh, item)
    assert ns.set_completed(conn, hh, item, True)
    assert ns.refresh_overdue(conn) == 0
    row, = ns.list_deadlines(conn, hh)
    assert row["completed"] and row["alert"] is None and row["progress"] == "applied"
    assert (row["paid_at"] is not None) == (stage == "payment")
    text = ns.list_household_deadlines()
    assert word in text and "기한 지남" not in text and "감면 신청함" in text
    assert ns.set_completed(conn, hh, item, False)
    row, = ns.list_deadlines(conn, hh)
    assert not row["completed"] and row["paid_at"] is None and row["alert"] == "overdue"
    assert row["progress"] == "applied"


def test_updates_scoped_to_household_and_verified_amount_cleared(db):
    conn, hh = db
    other = ns.create_household(conn)
    item = ns.add_deadline(conn, hh, "electricity", "전기", 43000, "2027-01-01", stage="payment")
    assert not ns.set_progress(conn, other, item, "confirmed", 2345)
    assert not ns.set_completed(conn, other, item, True)
    assert not ns.set_completed(conn, other, item, False)
    assert ns.list_deadlines(conn, other) == []
    first, = ns.list_deadlines(conn, hh)
    assert first["progress"] == "none" and not first["completed"] and first["verified_saving"] is None
    for state in ("planned", "applied", "confirmed"):
        assert ns.set_progress(conn, hh, item, state)
        assert ns.list_deadlines(conn, hh)[0]["verified_saving"] is None
    assert ns.set_progress(conn, hh, item, "confirmed", 2345)
    assert "사용자가 확인한 할인액 2,345원" in ns.list_household_deadlines()
    assert ns.set_progress(conn, hh, item, "recheck")
    row, = ns.list_deadlines(conn, hh, dt.date(2026, 12, 31))
    assert row["verified_saving"] is None and row["alert"] == "D-1"
    assert "2,345원" not in ns.list_household_deadlines()


def test_hidden_amount_is_never_written_or_exposed(db):
    conn, hh = db
    item = ns.add_deadline(conn, hh, "gas", "예시 98,765원", 98765, "2027-01-01",
                           "010-0000-0000", stage="payment", share_amount=False)
    assert not ns.set_progress(conn, hh, item, "confirmed", 8765)
    assert ns.set_progress(conn, hh, item, "confirmed")
    with pytest.raises(sqlite3.IntegrityError), conn:
        conn.execute("UPDATE deadlines SET verified_saving = 123 WHERE id = ?", (item,))
    stored = conn.execute("SELECT title, amount, phone, verified_saving FROM deadlines").fetchone()
    assert tuple(stored) == ("도시가스요금", 0, None, None)
    row, = ns.list_deadlines(conn, hh)
    assert row["amount"] is None and row["phone"] is None and not row["share_amount"]
    text = ns.list_household_deadlines()
    assert "금액 비공개" in text and "감면 적용 확인" in text
    assert all(secret not in text for secret in ("98,765", "010-", "8,765", "0원", "예시"))


@pytest.mark.parametrize("state,value", [
    ("wrong", None), ("applied", 123), ("confirmed", -1), ("confirmed", 1.5),
    ("confirmed", True), ("confirmed", 2**63),
])
def test_malformed_progress_cannot_change_rows(db, state, value):
    conn, hh = db
    item = ns.add_deadline(conn, hh, "gas", "가스", 40000, "2027-01-01")
    with pytest.raises(ValueError):
        ns.set_progress(conn, hh, item, state, value)
    assert ns.list_deadlines(conn, hh)[0]["progress"] == "none"


def test_check_reductions_forwards_stage_and_date(monkeypatch):
    import reductions

    monkeypatch.setattr(reductions, "check_text", lambda *args, **kw: kw)
    assert ns.check_reductions("fine", [], 43000, stage="opinion", due_date="2026-12-31") == {
        "stage": "opinion", "due_date": "2026-12-31"}
    with pytest.raises(ns.ToolError):
        ns.check_reductions("fine", [], stage="bad")
    with pytest.raises(ns.ToolError):
        ns.check_reductions("fine", [], due_date="2026-12-32")
