"""첫 화면, 촬영 취소, 개인 안내를 외부 호출 없이 검사한다."""
import datetime as dt
import html
import re

import pytest

import examples
import pipeline
from test_app_flow import app, click, count  # noqa: F401 - 임시 DB를 사용하는 공용 fixture
from test_pipeline import png_bytes


def html_text(at):
    """줄바꿈, 강조 태그, 공백이 달라도 화면에 표시하는 문구로 비교한다."""
    body = " ".join(element.value for element in at.html)
    body = re.sub(r"<(style|script)\b[^>]*>.*?</\1>", "", body, flags=re.I | re.S)
    return re.sub(r"\s+", "", html.unescape(re.sub(r"<[^>]+>", "", body)))


def assert_home(at):
    assert "누군가에게부탁하지않아도,내삶의일을스스로챙길수있도록." in html_text(at)
    assert not at.camera_input
    assert "고지서 찍기" in at.button(key="camera-start").label
    assert any("사진 가져오기" in uploader.label for uploader in at.file_uploader)
    assert not any(panel.get("file_uploader") for panel in at.expander)


def test_home_starts_with_camera_off_and_secondary_sections_closed(app):
    at, _ = app
    assert_home(at)
    for label in ("예시로 연습하기", "우리 집 기한 보기"):
        panel, = [item for item in at.expander if label in item.label]
        assert not panel.proto.expanded and not panel.proto.default_expanded


def test_start_and_cancel_camera_without_recording_or_using_quota(app):
    at, conn = app
    assert not at.camera_input
    click(at, "camera-start")
    assert len(at.camera_input) == 1
    click(at, "camera-back")
    assert_home(at)
    assert count(conn) == count(conn, "households") == 0
    if conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='usage'").fetchone():
        assert count(conn, "usage") == 0
    assert "h" not in at.query_params


def test_camera_photo_goes_through_confirmation_and_reset(app, monkeypatch):
    at, conn = app
    calls = []

    def read_photo(png):
        calls.append(png)
        return examples.example_reading("elec-01.png")

    monkeypatch.setattr(pipeline, "read_notice", read_photo)
    click(at, "camera-start")
    at.camera_input[0].set_value(("camera.jpg", png_bytes(fmt="JPEG"), "image/jpeg")).run()
    assert not at.exception and not at.camera_input
    assert len(calls) == 1 and calls[0].startswith(b"\x89PNG")
    assert not any(button.key == "save" for button in at.button)
    click(at, "confirm")
    assert "48,620원" in html_text(at) and "납부기한" in html_text(at)
    assert "preview" not in at.session_state
    assert any(button.key == "save" for button in at.button)
    click(at, "reset")
    assert_home(at)
    assert len(calls) == 1 and count(conn) == count(conn, "households") == 0


@pytest.mark.parametrize("filename,meaning", [
    ("fine-01.png", "의견제출"),
    ("fine-02.png", "납부"),
])
def test_private_result_explains_deadline_before_sharing(app, monkeypatch, filename, meaning):
    at, conn = app
    reading = examples.example_reading(filename)
    today = dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).date()
    due = (today + dt.timedelta(days=17)).isoformat()
    reading.values["due_date"] = reading.values_b["due_date"] = due
    monkeypatch.setattr(pipeline, "read_notice", lambda _: reading)
    at.file_uploader[0].set_value(("notice.png", png_bytes(), "image/png")).run()
    assert not at.exception
    click(at, "confirm")
    summary = html_text(at)
    assert "40,000원" in summary and f"{meaning}기한" in summary
    assert "17일남" in summary or "D-17" in summary
    assert count(conn) == count(conn, "households") == 0
    assert "h" not in at.query_params
    assert at.get("download_button")
    assert any(button.key == "save" for button in at.button)
