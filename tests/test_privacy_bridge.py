"""합성 이미지와 가짜 식별자만 사용한다."""
import base64
import io

import pytest
from PIL import Image

from privacy_bridge import MAX_BYTES, decode_review, safe_display_title

NONCE = "test_session-1234567890"


def image_data(size=(64, 48), fmt="JPEG", **kwargs):
    image = Image.new("RGB", size, (234, 216, 198))
    out = io.BytesIO()
    image.save(out, format=fmt, **kwargs)
    return out.getvalue()


def message(data):
    return {"v": 1, "nonce": NONCE, "reviewed": True, "image": base64.b64encode(data).decode("ascii")}


def reject(payload, expected=NONCE):
    with pytest.raises(ValueError) as caught:
        decode_review(payload, expected)
    assert NONCE not in str(caught.value) and "private-test" not in str(caught.value)
    assert caught.value.__context__ is None


@pytest.mark.parametrize("options", [{}, {"progressive": True}, {"dpi": (96, 96)}, {"optimize": True}])
def test_valid_jpeg(options):
    data = image_data(size=(2200, 50), **options)
    assert decode_review(message(data), NONCE) == data


def test_version_keys_and_explicit_review_are_strict():
    original = message(image_data())
    for missing in original:
        reject({k: v for k, v in original.items() if k != missing})
    for change in ({"v": True}, {"v": 1.0}, {"v": 2}, {"v": "1"}, {"reviewed": 1},
                   {"reviewed": "true"}, {"reviewed": False}, {"filename": "private-test.jpg"},
                   {"image": {}}, {"image": b"private-test"}, {"nonce": "other-valid-nonce-123"}):
        reject(original | change)
    for value in (None, [], "private-test", 123):
        reject(value)


@pytest.mark.parametrize("nonce", [None, "", 1, "short", " " * 16, "x" * 129, "가" * 16, NONCE + "\n"])
def test_matching_but_invalid_nonce_rejected(nonce):
    reject(message(image_data()) | {"nonce": nonce}, nonce)


def test_strict_base64_and_byte_limit():
    payload = message(image_data())
    for text in ("", "private-test", "가나다", "data:image/jpeg;base64," + payload["image"],
                 payload["image"] + "\n", payload["image"] + "=", payload["image"][:-1]):
        reject(payload | {"image": text})
    reject(message(b"x" * (MAX_BYTES + 1)))


def test_only_complete_jpeg_within_dimensions():
    raw = image_data()
    for bad in (image_data((2201, 16)), image_data((16, 2201)), image_data(fmt="PNG"),
                b"\xff\xd8\xff\xd9", b"\xff\xd8\xff\xc0\x00\x03\x00\xff\xd9",
                raw[:-2], raw[:50] + b"\xff\xd9", raw + raw, raw + b"private-test", raw + b"\xff\xd9"):
        reject(message(bad))


def test_no_metadata_even_after_scan_or_in_thumbnail():
    exif = Image.Exif()
    exif[0x010E] = "private-test"
    reject(message(image_data(exif=exif)))
    reject(message(image_data(icc_profile=b"private-test")))
    raw = image_data()
    for code in (0xE0, 0xE1, 0xE2, 0xED, 0xFE):
        text = b"private-test"
        marker = bytes([255, code]) + (len(text) + 2).to_bytes(2, "big") + text
        reject(message(raw[:2] + marker + raw[2:]))
        reject(message(raw[:-2] + marker + raw[-2:]))
    assert raw[6:11] == b"JFIF\x00"
    reject(message(raw[:18] + b"\x01\x01" + raw[20:]))


@pytest.mark.parametrize("doc,title,expected", [
    ("fine", "과태료 부과 사전 통지서", "과태료 부과 사전통지서"),
    ("fine", "과태료 부과 고지서", "과태료 부과 고지서"),
    ("fine", "과태료 사전통지 및 부과 고지서", "과태료"),
    ("local_tax", "자동차세", "자동차세 납세고지서"),
    ("local_tax", "재산세·자동차세", "지방세 납세고지서"),
    ("electricity", "전기요금 주택용", "전기요금 청구서"),
    ("gas", "도시가스", "도시가스요금 고지서"),
    ("health_insurance", "지역가입자", "건강보험료 납입고지서"),
    ("other", "지급명령", "기타 문서"),
    ("private-test", "과태료 부과 고지서", "기타 문서"),
])
def test_only_whitelisted_display_titles(doc, title, expected):
    text = f"김예시 가상로 123 {title} <script>private-test</script> 000-999-00000"
    assert safe_display_title(doc, text) == expected
