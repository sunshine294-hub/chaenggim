"""체험 자료. samples/make_samples.py의 고정 문구이며 실시간 모델 판독과 분리한다."""
import hashlib
from pathlib import Path

from pipeline import Reading

ROOT = Path(__file__).resolve().parent / "samples"
# 문서 종류, 메뉴, 제목, 원문 기한 표기, 금액, 날짜, 금액·기한·문의 표의 행(첫 행 0)
SAMPLES = {
    "fine-01.png": ("fine", "속도위반 사전통지", "과태료 부과 사전통지서", "의견제출 기한",
                    40000, "2026-12-30", (6, 7, 9)),
    "fine-02.png": ("fine", "주정차위반 부과", "과태료 부과 고지서", "납부기한",
                    40000, "2026-12-26", (4, 5, 7)),
    "local-01.png": ("local_tax", "자동차세", "2026년 12월 자동차세 납세고지서", "납기",
                     253500, "2026-12-31", (3, 4, 6)),
    "local-02.png": ("local_tax", "재산세", "2026년 재산세(주택) 납세고지서", "납부기한",
                     614400, "2027-01-15", (4, 5, 7)),
    "health-01.png": ("health_insurance", "지역가입자", "건강보험료 납입고지서 (지역가입자)", "납부기한",
                      91710, "2026-12-10", (4, 5, 6)),
    "elec-01.png": ("electricity", "주택용", "전기요금 청구서 (주택용)", "납기일",
                    48620, "2026-12-25", (6, 7, 9)),
    "gas-01.png": ("gas", "가정용", "도시가스요금 고지서", "납부마감일",
                   67749, "2026-12-31", (6, 7, 9)),
    "court-01.png": ("other", "지급명령 (지원 제외)", "지급명령", "", None, None, ()),
}
DIGESTS = {hashlib.sha256((ROOT / name).read_bytes()).hexdigest(): name for name in SAMPLES}


def example_reading(name: str) -> Reading:
    doc, _, title, label, amount, date, _ = SAMPLES[name]
    fields = dict(title=title, deadline_kind=label)
    values = dict(doc_type=doc, amount=amount, due_date=date, phone=None)
    return Reading(fields, values, values.copy(), fields_b=fields.copy())


def lesson_rows(name: str):
    """예시 원본의 실제 표에서 항목별 해당 줄만 확대한다."""
    from PIL import Image
    with Image.open(ROOT / name) as image:
        for label, row in zip(("금액", "기한", "문의처 위치 · 예시 번호로 전화하지 마세요"), SAMPLES[name][-1]):
            y = 280 + 80 * row
            yield label, image.crop((80, y, 1161, y + 81))
