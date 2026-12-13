"""Streamlit 사용자 흐름. 임시 DB와 합성 사진만 사용하며 모델과 통신하지 않는다."""
import datetime as dt
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

import examples
import pipeline
from notice_server import connect, list_deadlines
from test_pipeline import png_bytes


@pytest.fixture
def app(tmp_path, monkeypatch):
    db = tmp_path / "app.db"
    monkeypatch.setenv("CHAENGGIM_DB", str(db))
    monkeypatch.setattr(pipeline, "bedrock_client", lambda: pytest.fail("예기치 않은 외부 호출"))
    at = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=15)
    at.run()
    assert not at.exception
    with connect(db) as conn:
        yield at, conn


def click(at, key):
    at.button(key=key).click().run()
    assert not at.exception, [e.message for e in at.exception]


def upload(at, monkeypatch, name="fine-01.png", ambiguous=False):
    r = examples.example_reading(name)
    r.values["due_date"] = r.values_b["due_date"] = (dt.date.today() + dt.timedelta(days=20)).isoformat()
    if ambiguous:
        r.fields_b.clear()
    monkeypatch.setattr(pipeline, "read_notice", lambda _: r)
    at.file_uploader[0].set_value(("my-photo.png", png_bytes(), "image/png")).run()
    assert not at.exception


def count(conn, table="deadlines"):
    return conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]


def test_examples_isolated_and_reset(app):
    at, conn = app
    for name in examples.SAMPLES:
        click(at, "ex-" + name)
        if name.startswith("court"):
            assert not any(b.key == "confirm" for b in at.button)
        else:
            click(at, "confirm")
            click(at, "check")
            assert not at.get("download_button")
            assert not any(b.key == "save" for b in at.button)
            at.selectbox(key="practice").set_value("신청함").run()
            assert not at.exception
        click(at, "reset")
    assert count(conn) == count(conn, "households") == 0


def test_uploaded_bundled_sample_cannot_be_shared(app):
    at, conn = app
    data = (examples.ROOT / "fine-02.png").read_bytes()
    at.file_uploader[0].set_value(("renamed.png", data, "image/png")).run()
    click(at, "confirm")
    assert not any(b.key == "save" for b in at.button)
    assert count(conn) == 0


def test_private_then_share_and_complete_opinion(app, monkeypatch):
    at, conn = app
    upload(at, monkeypatch)
    click(at, "confirm")
    at.checkbox(key="cond-livelihood").check().run()
    click(at, "check")
    assert count(conn) == count(conn, "households") == 0
    assert at.get("download_button")
    assert "h" not in at.query_params
    click(at, "save")
    hh = at.session_state["context_hh"]
    assert hh and at.query_params.get("h")
    row, = list_deadlines(conn, hh)
    assert row["amount"] is None and row["stage"] == "opinion"
    assert not any(b.key == "save" for b in at.button)
    click(at, "done-1")
    row, = list_deadlines(conn, hh)
    assert row["completed"] and row["status"] != "paid"
    click(at, "reset")
    assert "reading" not in at.session_state and "cond-livelihood" not in at.session_state
    assert count(conn) == 1
    click(at, "done-1")
    assert not list_deadlines(conn, hh)[0]["completed"]


def test_shared_saving_and_follow_up(app, monkeypatch):
    at, conn = app
    upload(at, monkeypatch, "elec-01.png")
    click(at, "confirm")
    at.checkbox(key="include_amount").check().run()
    click(at, "save")
    hh = at.session_state["context_hh"]
    for progress in ["planned", "applied", "confirmed"]:
        at.selectbox(key="prog-1").set_value(progress).run()
        if progress == "confirmed":
            at.number_input(key="amount-1").set_value(5000).run()
        click(at, "record-1")
        row, = list_deadlines(conn, hh)
        assert row["progress"] == progress and not row["completed"]
    assert row["verified_saving"] == 5000 and row["amount"] == 48620
    click(at, "done-1")
    assert list_deadlines(conn, hh)[0]["status"] == "paid"
    at.date_input(key="date-1").set_value(dt.date.today() + dt.timedelta(days=30)).run()
    assert not at.exception
    assert len(at.get("download_button")) >= 2


def test_unknown_stage_blocks_actions(app, monkeypatch):
    at, conn = app
    upload(at, monkeypatch, ambiguous=True)
    assert at.warning
    assert not any(b.key in {"confirm", "save", "check"} for b in at.button)
    assert not at.get("download_button") and count(conn) == 0


@pytest.mark.parametrize("name,expected", [("fine-01.png", True), ("fine-02.png", False)])
def test_same_amount_different_choices(app, monkeypatch, name, expected):
    at, _ = app
    upload(at, monkeypatch, name)
    click(at, "confirm")
    click(at, "check")
    assert any("32,000원" in x.value for x in at.markdown) is expected


def test_existing_household_still_requires_opt_in(app, monkeypatch):
    from notice_server import create_household

    at, conn = app
    hh = create_household(conn)
    at.query_params["h"] = hh
    at.run()
    upload(at, monkeypatch)
    click(at, "confirm")
    click(at, "reset")
    assert count(conn) == 0
    upload(at, monkeypatch)
    click(at, "confirm")
    click(at, "save")
    assert len(list_deadlines(conn, hh)) == count(conn, "households") == 1
