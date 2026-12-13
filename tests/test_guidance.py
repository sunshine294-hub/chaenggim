import html
import re

import pytest

from guidance import guide, speech_html


@pytest.mark.parametrize("kind,topic", [
    ("fine", "이의"), ("local_tax", "지방세"), ("health_insurance", "건강보험료"),
    ("electricity", "복지할인"), ("gas", "도시가스"),
])
def test_payment(kind, topic):
    results = [guide(kind, "payment", days) for days in (-1, 0, 1, 3, 4)]
    assert len({result["headline"] for result in results}) == 4
    assert "이미 냈는지" in results[0]["headline"]
    assert "오늘이" in results[1]["headline"]
    assert results[2] == results[3]
    for result in results:
        assert "납부기한" in result["headline"]
        assert topic in result["question"]
        assert result.keys() == {"headline", "action", "question", "family", "lesson"}
        assert all(result.values())
        assert not re.search(r"\d|%|송금", " ".join(result.values()))
        assert not re.search(r"주소|자격|장애|수급|https?://|[가-힣]+료", result["family"])


def test_opinion_has_its_own_timeline_and_questions():
    results = [guide("fine", "opinion", days) for days in (-1, 0, 3, 4)]
    assert len({result["headline"] for result in results}) == 4
    assert "지금도" in results[0]["question"]
    assert "오늘이 의견제출" in results[1]["headline"]
    for result in results:
        assert "의견" in result["headline"]
        assert "의견" in result["question"]
        assert not re.search(r"미납|연체|가산금", " ".join(result.values()))
    for result in results[1:]:
        assert "내기 전에" in result["action"]
        assert "감경" in result["question"]


@pytest.mark.parametrize("kind,stage", [
    ("fine", "unknown"), ("electricity", "opinion"), ("other", "payment"), ("gas", "invalid"),
])
def test_unknown_or_inconsistent_stage(kind, stage):
    results = [guide(kind, stage, days) for days in (-1, 0, 1, 4)]
    assert len({result["headline"] for result in results}) == 4
    for result in results:
        assert "무슨 기한" in result["question"]
        assert "납부" not in result["headline"]
        assert not re.search(r"미납|연체|가산금|감경", " ".join(result.values()))


def test_speech_text_is_data_and_never_code():
    text = '</span><script>alert("x")</script> & 오늘'
    page = speech_html(text)
    assert html.escape(text) in page
    assert page.count("<script>") == page.count("</script>") == 1
    assert text not in page
    assert "innerHTML" not in page
    assert 'lang="ko"' in page and 'role="status"' in page


def test_speech_requires_local_korean_voice_and_handles_lifecycle():
    page = speech_html("내용")
    assert "localService === true" in page and "/^ko" in page
    assert "voiceschanged" in page and "utterance.voice = voice" in page
    assert "pagehide" in page and "visibilitychange" in page and "synth.cancel()" in page
    assert "https://" not in page and "fetch(" not in page
