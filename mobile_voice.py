"""일반 문구·숫자 음원을 조합한다. 개인별 합성 결과를 파일이나 공용 캐시에 저장하지 않는다."""
from __future__ import annotations

import datetime as dt
import hashlib
from functools import lru_cache
from pathlib import Path
from zipfile import ZipFile

from speech_numbers import date_parts, money_parts

BUNDLE = Path(__file__).with_name("korean_audio.zip")
NAMES = {"fine": "과태료", "local_tax": "지방세", "health_insurance": "건강보험료",
         "electricity": "전기요금", "gas": "도시가스요금"}
STAGES = {"opinion": "의견 제출 기한은", "payment": "납부 기한은"}
INTRO = "고지서에 적힌 금액은"


def name_clip(doc: str) -> str:
    return NAMES[doc] + " 고지서입니다."


def price_clips(amount: int) -> list[str]:
    # 끝 단위가 숫자 '일'처럼 들리지 않도록 원 앞의 수도 같은 음성으로 읽는다.
    parts = money_parts(amount)
    return [*parts[:-2], parts[-2] + " 원입니다."]


def clip_id(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest() + ".mp3"


@lru_cache(maxsize=256)
def _read_clip(name: str) -> bytes:
    with ZipFile(BUNDLE) as archive:
        return archive.read(name)


def compose(parts) -> bytes:
    # 모두 같은 형식의 MPEG 프레임이다. ID3·Xing 헤더와 프레임 간 의존성을 제거해 둔다.
    return b"".join(_read_clip(clip_id(part)) for part in parts)


def summary_parts(doc: str, stage: str, amount: int, due: str) -> list[str]:
    dt.date.fromisoformat(due)
    return [name_clip(doc), INTRO, *price_clips(amount), STAGES[stage], *date_parts(due)]


def clips_for(info: dict, doc: str, stage: str = "unknown", amount=None, due=None):
    """기본 문구에는 고지서에서 읽은 원문이나 가족 상황이 들어가지 않는다."""
    action = [info["headline"], info["action"]]
    if stage == "unknown":
        return action
    return [*summary_parts(doc, stage, amount, due), *action]
