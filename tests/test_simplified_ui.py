"""첫 화면, 촬영 취소, 개인 안내를 외부 호출 없이 검사한다."""
import datetime as dt
import html
from html.parser import HTMLParser
from pathlib import Path
import re

import pytest

import examples
import pipeline
import privacy_bridge
from test_app_flow import app, assert_no_activity, click, count, deliver, reviewed  # noqa: F401


def html_text(at):
    """줄바꿈, 강조 태그, 공백이 달라도 화면에 표시하는 문구로 비교한다."""
    body = " ".join(element.value for element in at.html)
    body = re.sub(r"<(style|script)\b[^>]*>.*?</\1>", "", body, flags=re.I | re.S)
    return re.sub(r"\s+", "", html.unescape(re.sub(r"<[^>]+>", "", body)))


def assert_home(at):
    assert "누군가에게부탁하지않아도,내삶의일을스스로챙길수있도록." in html_text(at)
    assert not at.camera_input and not at.file_uploader
    nonce, phase, _ = privacy_bridge.capture.calls[-1]
    assert nonce == at.session_state["upload_nonce"] and phase == "pick"


def test_local_component_has_separate_camera_and_gallery_controls():
    """정적 마크업만 검증한다. 기기 권한·브라우저의 JPEG 생성은 실기기 검증 대상이다."""
    controls = {}

    class Controls(HTMLParser):
        def handle_starttag(self, tag, attrs):
            fields = dict(attrs)
            if tag in {"input", "button"} and fields.get("id"):
                controls[fields["id"]] = fields

    page = (Path(__file__).resolve().parents[1] / "privacy" / "index.html").read_text(encoding="utf-8")
    Controls().feed(page)
    assert controls["camera"]["type"] == controls["gallery"]["type"] == "file"
    assert controls["camera"]["capture"] == "environment"
    assert "capture" not in controls["gallery"]
    assert controls["reviewed"]["type"] == "checkbox" and "checked" not in controls["reviewed"]
    assert "disabled" in controls["send"]
    assert "고지서 찍기" in page and "사진 가져오기" in page


def test_home_starts_with_camera_off_and_secondary_sections_closed(app):
    at, _ = app
    assert_home(at)
    for label in ("예시로 연습하기", "우리 집 기한 보기"):
        panel, = [item for item in at.expander if label in item.label]
        assert not panel.proto.expanded and not panel.proto.default_expanded


def test_cancel_in_browser_without_recording_or_using_quota(app):
    at, conn = app
    assert_home(at)
    # 사용자가 로컬 이미지 선택을 취소하면 서버로 전송할 값이 없다.
    deliver(at, None)
    assert_home(at)
    assert_no_activity(conn)
    assert "h" not in at.query_params


def test_reviewed_photo_is_read_once_across_confirmation_reruns_and_reset(app, monkeypatch):
    at, conn = app
    calls = []

    def read_photo(png):
        calls.append(png)
        reading = examples.example_reading("elec-01.png")
        for fields in (reading.fields, reading.fields_b):
            fields.update(title="전기요금 청구서 private-test-original", full_text="private-test-original")
        reading.values["phone"] = reading.values_b["phone"] = "01000000000"
        return reading

    monkeypatch.setattr(pipeline, "read_notice", read_photo)
    payload = reviewed(at)
    deliver(at, payload)
    assert not at.camera_input and not at.file_uploader
    assert len(calls) == 1 and calls[0].startswith(b"\x89PNG")
    assert privacy_bridge.capture.calls[-1][1:] == ("verify", "electricity")
    stored = at.session_state["reading"]
    assert "private-test-original" not in repr(stored) and "private-test-original" not in html_text(at)
    assert stored.values["phone"] is None and stored.values_b["phone"] is None
    assert not any(button.key == "save" for button in at.button)
    deliver(at, payload)
    click(at, "confirm")
    deliver(at, payload)
    assert privacy_bridge.capture.calls[-1][1:] == ("result", "electricity")
    assert not at.camera_input and not at.file_uploader
    assert "48,620원" in html_text(at) and "납부기한" in html_text(at)
    assert "preview" not in at.session_state
    assert any(button.key == "save" for button in at.button)
    click(at, "reset")
    assert_home(at)
    assert at.session_state["upload_nonce"] != payload["nonce"]
    deliver(at, payload)
    assert "reading" not in at.session_state and not any(b.key == "confirm" for b in at.button)
    assert len(calls) == 1 and count(conn) == count(conn, "households") == 0


def test_failed_read_is_not_retried_by_rerun(app, monkeypatch):
    at, conn = app
    calls = []

    def failed_read(_):
        calls.append(True)
        raise ValueError("private-test-original")

    monkeypatch.setattr(pipeline, "read_notice", failed_read)
    payload = reviewed(at)
    deliver(at, payload)
    assert at.error and privacy_bridge.capture.calls[-1][1] == "error"
    assert all("private-test-original" not in e.value for e in at.error)
    deliver(at, payload)
    assert len(calls) == 1 and "reading" not in at.session_state
    assert not at.file_uploader and not at.camera_input
    click(at, "reset")
    assert_home(at)
    assert at.session_state["upload_nonce"] != payload["nonce"]
    assert count(conn) == count(conn, "households") == 0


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
    deliver(at, reviewed(at))
    click(at, "confirm")
    summary = html_text(at)
    assert "40,000원" in summary and f"{meaning}기한" in summary
    assert "17일남" in summary or "D-17" in summary
    assert count(conn) == count(conn, "households") == 0
    assert "h" not in at.query_params
    assert at.get("download_button")
    assert any(button.key == "save" for button in at.button)
