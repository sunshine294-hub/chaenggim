"""브라우저에서 확인한 JPEG의 전송 형식과 화면용 제목을 제한한다.

브라우저의 확인 표시는 사진 속 개인정보가 전부 가려졌다는 증명이 아니다.
세션별 일회용 nonce의 발급과 사용 후 폐기는 호출자가 담당한다.
"""
from __future__ import annotations

import base64
import hmac
import io
import re

from PIL import Image


def capture(*, nonce, phase, doc):
    """업로드 전 화면과 결과에서 동일한 브라우저 컴포넌트를 유지한다."""
    from pathlib import Path
    from streamlit.components.v1 import declare_component
    from examples import DIGESTS

    component = declare_component("private_photo", path=str(Path(__file__).parent / "privacy"))
    return component(nonce=nonce, phase=phase, doc=doc, samples=DIGESTS,
                     key="review-" + nonce, default=None)

MAX_BYTES = 5 * 1024 * 1024
MAX_SIDE = 2200
_MAX_ENCODED = 4 * ((MAX_BYTES + 2) // 3)
_NONCE = re.compile(r"[A-Za-z0-9_-]{16,128}")
_END_SCAN = re.compile(rb"\xff[^\x00\xd0-\xd7]")
_FIELDS = {"v", "nonce", "reviewed", "image"}
_ERROR = "확인한 사진을 처리할 수 없어요. 사진을 다시 선택하고 가릴 곳을 확인해 주세요."


def _check_jpeg(data: bytes) -> None:
    """썸네일 없는 JFIF 헤더 이외의 부가 정보와 JPEG 끝에 붙은 데이터를 거부한다."""
    if not data.startswith(b"\xff\xd8") or not data.endswith(b"\xff\xd9"):
        raise ValueError
    pos = 2
    frame = jfif = False
    scans = 0
    while pos < len(data):
        if data[pos] != 0xFF:
            raise ValueError
        while pos < len(data) and data[pos] == 0xFF:
            pos += 1
        marker = data[pos]
        pos += 1
        if marker == 0xD9:
            if scans and pos == len(data):
                return
            raise ValueError
        size = int.from_bytes(data[pos:pos + 2], "big")
        end = pos + size
        if size < 2 or end > len(data):
            raise ValueError
        if marker == 0xE0:
            # 브라우저가 쓰는 JFIF 1.x: 해상도 값만 있고 미리보기 픽셀은 없어야 한다.
            header = data[pos + 2:end]
            if (jfif or frame or len(header) != 14 or not header.startswith(b"JFIF\x00\x01")
                    or header[6] > 2 or header[7] > 2 or header[-2:] != b"\x00\x00"):
                raise ValueError
            jfif = True
        elif marker in (0xC0, 0xC1, 0xC2):
            if (frame or size not in (11, 17) or data[pos + 2] != 8
                    or size != 8 + 3 * data[pos + 7]):
                raise ValueError
            height = int.from_bytes(data[pos + 3:pos + 5], "big")
            width = int.from_bytes(data[pos + 5:pos + 7], "big")
            if not (1 <= width <= MAX_SIDE and 1 <= height <= MAX_SIDE):
                raise ValueError
            frame = True
        elif marker == 0xDA:
            # 압축 데이터 안의 FF00(이스케이프)과 재시작 마커를 건너뛴다.
            if not frame or size not in (8, 10, 12) or size != 6 + 2 * data[pos + 2]:
                raise ValueError
            scans += 1
            boundary = _END_SCAN.search(data, end)
            if boundary is None or boundary.start() == end:
                raise ValueError
            pos = boundary.start()
            continue
        elif marker not in (0xC4, 0xDB, 0xDD):  # 허프만 표, 양자화 표, 재시작 간격
            raise ValueError
        pos = end
    raise ValueError


def decode_review(payload: dict, expected_nonce: str) -> bytes:
    """허용된 네 필드와 JPEG 전체를 검증하고, 오류에는 입력값을 포함하지 않는다."""
    if (type(payload) is not dict or payload.keys() != _FIELDS
            or type(payload["v"]) is not int or payload["v"] != 1 or payload["reviewed"] is not True
            or type(expected_nonce) is not str or not _NONCE.fullmatch(expected_nonce)
            or type(payload["nonce"]) is not str or not _NONCE.fullmatch(payload["nonce"])
            or not hmac.compare_digest(expected_nonce, payload["nonce"])):
        raise ValueError(_ERROR)
    encoded = payload["image"]
    if type(encoded) is not str or not 0 < len(encoded) <= _MAX_ENCODED:
        raise ValueError(_ERROR)
    try:
        data = base64.b64decode(encoded, validate=True)
        if len(data) > MAX_BYTES or base64.b64encode(data).decode("ascii") != encoded:
            raise ValueError
        _check_jpeg(data)
        with Image.open(io.BytesIO(data), formats=["JPEG"]) as image:
            if image.mode not in ("RGB", "L") or max(image.size) > MAX_SIDE:
                raise ValueError
            image.load()
        return data
    except (ValueError, OSError, SyntaxError, IndexError, Image.DecompressionBombError):
        pass
    # 디코더의 원래 예외에 포함될 수 있는 파일 내용을 전달하지 않는다.
    raise ValueError(_ERROR)


_TITLES = {
    "fine": "과태료",
    "local_tax": "지방세 납세고지서",
    "electricity": "전기요금 청구서",
    "gas": "도시가스요금 고지서",
    "health_insurance": "건강보험료 납입고지서",
    "other": "기타 문서",
}
_TAXES = ("자동차세", "재산세", "주민세", "취득세", "등록면허세", "지방소득세")


def safe_display_title(doc_type: str, title: str) -> str:
    """정해진 제목만 반환한다. 원문에서 이름, 발급 지역, 납세번호 등을 복사하지 않는다."""
    if type(doc_type) is not str:
        return _TITLES["other"]
    text = re.sub(r"\s+", "", title) if type(title) is str else ""
    if doc_type == "fine" and "과태료" in text:
        pre = "사전통지" in text
        bill = any(word in text for word in ("고지서", "청구서", "납부서"))
        if pre and not bill:
            return "과태료 부과 사전통지서"
        if bill and not pre and "의견제출" not in text:
            return "과태료 부과 고지서"
    if doc_type == "local_tax":
        taxes = [tax for tax in _TAXES if tax in text]
        if len(taxes) == 1:
            return taxes[0] + " 납세고지서"
    return _TITLES.get(doc_type, _TITLES["other"])
