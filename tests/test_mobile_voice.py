"""모바일에서 네트워크 TTS 없이 재생 가능한 음원과 안내 매핑을 확인한다."""
import base64
import re
from zipfile import ZipFile

import pytest

import guidance
import mobile_voice as mv
from speech_numbers import vocabulary


def spoken_parts(doc, stage, left):
    info = guidance.guide(doc, stage, left)
    return info, mv.clips_for(info, doc, stage, 48620, "2026-12-25")


def test_reviewed_mp3_pack_and_no_private_records():
    public = (vocabulary() - {"원"}) | {mv.INTRO, *mv.STAGES.values()}
    public.update(mv.name_clip(doc) for doc in mv.NAMES)
    public.update(mv.price_clips(n * scale)[-1]
                  for n in range(10) for scale in (1, 10, 100, 1000, 10000, 10**8))
    for doc in mv.NAMES:
        for stage in ["payment", "opinion", "unknown"]:
            for days in [-1, 0, 1, 4]:
                info = guidance.guide(doc, stage, days)
                public.update(info[k] for k in ["headline", "action", "question"])
    with ZipFile(mv.BUNDLE) as z:
        assert set(z.namelist()) == {mv.clip_id(t) for t in public}
        assert not z.testzip()
    for part in public:
        data = mv.compose([part])
        # MPEG-2 Layer III, 64 kbit/s, 24 kHz. One frame occupies 192 bytes.
        assert len(data) > 1200 and len(data) % 192 == 0
        assert all(data[i:i + 2] == b"\xff\xf3" for i in range(0, len(data), 192))


@pytest.mark.parametrize("doc", list(mv.NAMES))
@pytest.mark.parametrize("left", [-1, 0, 2, 8])
def test_actions_and_phone_scripts_play_offline(doc, left):
    info, parts = spoken_parts(doc, "payment", left)
    assert parts[:2] == [mv.name_clip(doc), mv.INTRO]
    assert "".join(parts[2:-2]) == "사만팔천육백이십 원입니다.납부 기한은이천이십육년십이월이십오일"
    assert parts[-2:] == [info["headline"], info["action"]]
    for audio_parts in (parts, [info["question"]]):
        page = guidance.speech_html("음성 안내", parts=audio_parts)
        raw = re.search("const audio = '([a-zA-Z0-9+/=]+)'", page)
        assert raw and base64.b64decode(raw.group(1)) == mv.compose(audio_parts)
        assert "data:audio/mpeg;base64," in page and "autoplay" not in page
        assert "player.play()" in page and "player.pause()" in page
        assert "이어서 듣기" in page and "다시 듣기" in page
        assert "fetch(" not in page and "https://" not in page


def test_opinion_and_unconfirmed_notice_are_not_payment_instructions():
    _, opinion = spoken_parts("fine", "opinion", 2)
    assert "의견 제출 기한은" in opinion and "납부 기한은" not in opinion
    info, unknown = spoken_parts("fine", "unknown", 0)
    assert unknown == [info["headline"], info["action"]]
    assert mv.compose(unknown) != mv.compose(opinion)


def test_missing_clip_preserves_local_voice():
    page = guidance.speech_html("확인해 주세요.", parts=["없는 문장"])
    assert "const audio = '';" in page and "localSpeech()" in page
    assert "synth.speak(utterance)" in page and "확인해 주세요." in page
