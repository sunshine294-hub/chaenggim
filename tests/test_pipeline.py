"""pipeline.py 테스트 (Bedrock은 가짜 클라이언트로 대체).

Value: protects=두 번 판독 비교가 다른 값을 놓치지 않고, 같은 값의 표기 차이는 통과시키는 것,
사진 검증·달력 파일·사용량 제한; fails_when=표기 차이로 거짓 불일치가 나거나 실제 차이를 놓칠 때.
"""
import datetime as dt
import io
import json
import sqlite3

import pytest
from PIL import Image

import pipeline
from pipeline import (BadImage, Reading, fallback_lines, key_values, make_ics, normalize_image, parse_a, parse_b,
                      read_notice, take_quota, variant_b)

FULL = ("과태료 부과 사전통지서\n성명 홍길동\n주민등록번호 800101-1234567\n과태료 금액 40,000원\n"
        "의견제출 기한 2026. 12. 30.\n납부 계좌 가상은행 000-0000-0000-00\n문의 02-123-4567")
A_JSON = {"doc_type": "fine", "title": "과태료 부과 사전통지서", "issuer": "가상시 경찰서장", "amount_text": "40,000원",
          "deadline_text": "2026. 12. 30.", "deadline_kind": "의견제출 기한", "pay_to": "가상은행 000-0000-0000-00",
          "phone": "02-123-4567", "reduction_notes": [], "full_text": FULL}
B_TEXT = ("제목: 과태료 부과 사전통지서\n금액: 4만 원\n기한: 2026-12-30\n기한종류: 의견 제출 기한\n"
          "전화: (02) 123-4567\n종류: 과태료")


class FakeClient:
    def __init__(self, a=A_JSON, b=B_TEXT):
        self.a, self.b, self.images = a, b, []

    def converse(self, modelId, messages, inferenceConfig):
        img = messages[0]["content"][0]["image"]["source"]["bytes"]
        prompt = messages[0]["content"][1]["text"]
        self.images.append(img)
        text = ("설명 앞말\n" + json.dumps(self.a, ensure_ascii=False)) if "JSON" in prompt else self.b
        return {"output": {"message": {"content": [{"text": text}]}}}


def png_bytes(size=(400, 300), fmt="PNG", exif=None):
    img = Image.new("RGB", size, "white")
    out = io.BytesIO()
    img.save(out, format=fmt, **({"exif": exif} if exif else {}))
    return out.getvalue()


# --- 판독 비교 ---------------------------------------------------------------

def test_same_values_in_different_notation_match():
    r = read_notice(png_bytes(), FakeClient())
    assert r.ok and r.supported and r.mismatches == []
    assert pipeline.stage_of(r) == "opinion"
    assert r.values == {"amount": 40000, "due_date": "2026-12-30", "phone": "021234567", "doc_type": "fine"}


@pytest.mark.parametrize("b,field", [
    ("금액: 45,000원\n기한: 2026-12-30\n전화: 02-123-4567\n종류: 과태료", "amount"),
    ("금액: 40,000원\n기한: 2026. 12. 31.\n전화: 02-123-4567\n종류: 과태료", "due_date"),
    ("금액: 40,000원\n기한: 2026-12-30\n전화: 02-123-4568\n종류: 과태료", "phone"),
    ("제목: 지급명령\n금액: 40,000원\n기한: 2026-12-30\n전화: 02-123-4567\n종류: 과태료", "doc_type"),
])
def test_any_differing_field_is_reported(b, field):
    r = read_notice(png_bytes(), FakeClient(b=b))
    assert r.mismatches == [field] and not r.ok


def test_second_read_uses_a_different_image():
    c = FakeClient()
    read_notice(png_bytes(), c)
    assert len(c.images) == 2 and c.images[0] != c.images[1]


def test_court_document_is_unsupported():
    a = dict(A_JSON, doc_type="other", title="지급명령")
    r = read_notice(png_bytes(), FakeClient(a=a, b=B_TEXT.replace("과태료", "기타")))
    assert not r.supported


def test_missing_amount_is_not_ok():
    a = dict(A_JSON, amount_text=None)
    r = read_notice(png_bytes(), FakeClient(a=a, b=B_TEXT.replace("4만 원", "없음")))
    assert r.values["amount"] is None and not r.ok


def test_pii_masked_in_reading():
    r = read_notice(png_bytes(), FakeClient())
    assert "1234567" not in r.fields["full_text"] and "800101-*******" in r.fields["full_text"]
    assert "000-0000" not in r.fields["pay_to"]


def test_parse_b_and_key_values():
    b = parse_b("금액: 4만2천원\n기한: 12월 30일\n전화: 없음\n종류: 지방세")
    assert b == {"title": None, "amount_text": "4만2천원", "deadline_text": "12월 30일", "phone": None,
                 "doc_type": "local_tax", "deadline_kind": None}
    assert key_values(b, 2026) == {"amount": 42000, "due_date": "2026-12-30", "phone": None, "doc_type": "local_tax"}


def test_ambiguous_amount_is_none():
    assert key_values({"amount_text": "40,000원 또는 32,000원"}, 2026)["amount"] is None


def test_parse_a_rejects_non_json():
    with pytest.raises(ValueError):
        parse_a("읽을 수 없습니다")


# --- 이미지 ------------------------------------------------------------------

def test_normalize_strips_exif_and_limits_size():
    exif = Image.Exif()
    exif[0x010F] = "SecretCam"           # Make
    raw = png_bytes((3000, 1000), "JPEG", exif.tobytes())
    out = normalize_image(raw)
    img = Image.open(io.BytesIO(out))
    assert img.format == "PNG" and max(img.size) == 2000
    assert b"SecretCam" not in out and not img.getexif()


@pytest.mark.parametrize("raw,msg", [
    (b"", "빈 파일"),
    (b"not an image at all", "사진 파일이 아닙니다"),
    (b"\x89PNG" + b"0" * (5 * 1024 * 1024), "5MB"),
])
def test_normalize_rejects_bad_input(raw, msg):
    with pytest.raises(BadImage, match=msg):
        normalize_image(raw)


def test_variant_b_is_grayscale():
    assert Image.open(io.BytesIO(variant_b(normalize_image(png_bytes())))).mode == "L"


# --- 달력 · 대체 문구 · 제한 ------------------------------------------------

def test_ics_has_all_day_event_and_three_alarms():
    ics = make_ics("과태료, 속도위반", "2026-12-30", 40000, "02-123-4567")
    assert "DTSTART;VALUE=DATE:20261230" in ics and "DTEND;VALUE=DATE:20261231" in ics
    assert [f"TRIGGER:-P{n}DT0H" in ics for n in (7, 3, 1)] == [True, True, True]
    assert "과태료\\, 속도위반" in ics and ics.endswith("END:VCALENDAR\r\n")


def test_fallback_lines_only_confirmed_values():
    r = Reading(dict(A_JSON), {"amount": 40000, "due_date": "2026-12-30", "phone": "021234567", "doc_type": "fine"},
                {}, [])
    text = "\n".join(fallback_lines(r))
    assert "40,000원" in text and "2026-12-30" in text and "02-123-4567" in text


def test_quota_per_key_and_total(monkeypatch):
    conn = sqlite3.connect(":memory:")
    day = dt.date(2026, 12, 12)
    assert all(take_quota(conn, ["hh:a", "ip:1"], day) for _ in range(20))
    assert not take_quota(conn, ["hh:a", "ip:2"], day)       # 가구 한도
    assert not take_quota(conn, ["hh:b", "ip:1"], day)       # IP 한도
    assert take_quota(conn, ["hh:b", "ip:2"], day)
    assert take_quota(conn, ["hh:a", "ip:1"], day + dt.timedelta(days=1))  # 다음 날 초기화
    monkeypatch.setattr(pipeline, "DAILY_TOTAL", 22)          # 이 날 21회 사용됨
    assert take_quota(conn, ["hh:c", "ip:3"], day)            # 22번째는 허용
    assert not take_quota(conn, ["hh:d", "ip:4"], day)        # 23번째는 전체 한도


def test_slot_limits_concurrency(monkeypatch):
    import threading

    monkeypatch.setattr(pipeline, "_SLOTS", threading.BoundedSemaphore(1))
    with pipeline.slot() as a:
        assert a
        monkeypatch.setattr(pipeline._SLOTS, "acquire", lambda timeout: False)
        with pipeline.slot() as b:
            assert b is False


def test_clean_lines_keeps_only_labeled_lines():
    from pipeline import clean_lines

    text = ("좋습니다. 이제 설명하겠습니다.\n\n**무엇:** 과태료 고지서입니다.\n\n**얼마·언제까지:** 40,000원, 12월 30일\n"
            "- 늦으면: 더 붙어요\n도움받을 길：02-123-4567\n끝으로 덧붙이면…")
    assert clean_lines(text) == ["무엇: 과태료 고지서입니다.", "얼마·언제까지: 40,000원, 12월 30일",
                                 "늦으면: 더 붙어요", "도움받을 길: 02-123-4567"]
    assert clean_lines("그냥 문장 하나") == [] and clean_lines(None) == []
    dup = "무엇: 첫 번째\n무엇: 두 번째\n얼마·언제까지: 1원"
    assert clean_lines(dup) == ["무엇: 두 번째", "얼마·언제까지: 1원"]  # 같은 항목은 하나만


@pytest.mark.parametrize("doc_type,title,expected", [
    ("fine", "과태료 부과 사전통지서", "과태료 부과 사전통지서"),
    ("local_tax", "2026년 12월 자동차세", "지방세 2026년 12월 자동차세"),
    ("fine", None, "과태료"),
])
def test_doc_title_no_duplicate_kind(doc_type, title, expected):
    from pipeline import doc_title

    assert doc_title(doc_type, title) == expected


def test_explain_prompt_comes_from_skill_file():
    from pipeline import EXPLAIN_SYSTEM, SKILL_PATH

    assert SKILL_PATH.exists() and not EXPLAIN_SYSTEM.startswith("---")
    for rule in ["estimate_penalty", "retrieve", "무엇:", "도움받을 길:", "직접 더하거나 빼거나 곱하지 않는다"]:
        assert rule in EXPLAIN_SYSTEM


@pytest.mark.parametrize("title,guess,expected", [
    ("과태료 부과 고지서", "other", "fine"),          # 모델이 '기타'라 해도 제목이 우선 (fine-02 사례)
    ("2026년 12월 자동차세 납세고지서", "other", "local_tax"),
    ("건강보험료 납입고지서", None, "health_insurance"),
    ("지 급 명 령", "fine", "other"),                  # 띄어 쓴 법원 문서도 거른다
    ("통신요금 청구서", "other", "other"),
    ("전기요금 청구서 (주택용)", "other", "electricity"),
    ("도시가스요금 고지서", "other", "gas"),
    ("수도요금 고지서", "other", "other"),
    (None, "fine", "fine"),                            # 제목이 없으면 모델 판단
])
def test_classify_by_title(title, guess, expected):
    from pipeline import classify

    assert classify(title, guess) == expected


def test_complete_lines_fills_missing_what_and_amount_from_reading():
    import pipeline
    r = pipeline.Reading(fields={"title": "과태료 부과 고지서", "phone": "031-222-3333"},
                         values={"doc_type": "fine", "amount": 40000, "due_date": "2026-12-26", "phone": "0312223333"},
                         values_b={})
    got = pipeline.complete_lines(["얼마·언제까지: 40,000원, 2026년 12월 26일까지", "늦으면: 약 41,680원",
                                   "도움받을 길: 이의제기는 60일 안에"], r)
    assert [l.split(":")[0] for l in got] == ["무엇", "얼마·언제까지", "늦으면", "도움받을 길"]
    assert got[0] == "무엇: 과태료 (과태료 부과 고지서)"
    assert got[1] == "얼마·언제까지: 40,000원, 2026년 12월 26일까지"  # 모델 줄이 있으면 그대로
    assert pipeline.complete_lines([], r) == []


def test_read_error_message_does_not_blame_photo_for_aws_errors():
    from botocore.exceptions import ClientError, NoCredentialsError
    import pipeline
    assert "사진 문제는 아니에요" in pipeline.read_error_message(NoCredentialsError())
    assert "사진 문제는 아니에요" in pipeline.read_error_message(
        ClientError({"Error": {"Code": "ThrottlingException", "Message": "x"}}, "Converse"))
    assert "밝은 곳" in pipeline.read_error_message(ValueError("bad json"))


def test_every_example_file_exists_and_is_marked_sample():
    from examples import DIGESTS, ROOT, SAMPLES, example_reading

    stages = {
        "fine-01.png": "opinion", "fine-02.png": "payment", "local-01.png": "payment",
        "local-02.png": "payment", "health-01.png": "payment", "elec-01.png": "payment",
        "gas-01.png": "payment", "court-01.png": "unknown",
    }
    assert set(SAMPLES) == set(stages) == set(DIGESTS.values())
    for filename, stage in stages.items():
        assert (ROOT / filename).is_file()
        assert pipeline.stage_of(example_reading(filename)) == stage
