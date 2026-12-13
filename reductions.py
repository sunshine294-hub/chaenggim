"""가족 상황으로 받을 수 있는 감면·감경·분할납부를 판별한다 (규칙 표, 모델 없음).

모든 규칙은 원문을 확인한 조문에서 왔다(2026-12-12 확인):
- 과태료: 질서위반행위규제법 제18조·제24조의3, 시행령 제2조의2·제3조①5의2호·제5조 (law.go.kr)
- 지방세: 지방세징수법 제25조·제25조의2 (law.go.kr)
- 건강보험료: 국민건강보험법 제82조 (law.go.kr)
- 전기요금: 한전 전기공급약관 제67조⑥, 공급약관 세칙 전기요금 감액기준 (cyber.kepco.co.kr)
- 도시가스: 경기도 도시가스 공급규정 제21조⑥(산업부 「사회적 배려대상자에 대한 도시가스요금 경감지침」),
  부산도시가스 요금경감제도 안내(대상·신청 방법)
판별은 "해당할 수 있다"까지다. 실제 적용은 신청과 기관 확인이 필요하다.

신청 절차(steps: 어디에·무엇을 내나·언제까지·그다음)의 근거(2026-12-12 확인):
- 과태료: 질서위반행위규제법 시행령 제2조의2·제3조①5의2호·제7조의2·제7조의3 (law.go.kr)
- 지방세: 지방세징수법 제25조의3·제28조, 같은 법 시행령 제31조·제32조·제33조 (law.go.kr, 2026. 2. 5. 시행본)
- 건강보험료: 국민건강보험법 제82조, 같은 법 시행규칙 제55조 (law.go.kr, 2026. 9. 28. 시행본)
- 전기요금: 정부24 「전기 요금 복지할인」 안내(한국전력공사, 2026-08-14 수정), 약관 제67조⑥ 적용 시기
- 도시가스: 정부24 「사회적 배려대상자 도시가스요금 경감」 안내(한국가스공사, 2026-12-02 수정)
- 여러 요금 한 번에: 정부24 「요금감면일괄신청」(행정안전부, 2026-04-30 수정)
"""
from __future__ import annotations

import datetime as dt

# 화면에 보이는 질문(체크박스). 키는 규칙에서 쓴다.
CONDITIONS: dict[str, str] = {
    "livelihood": "기초생활수급자 (생계·의료급여)",
    "housing_edu": "기초생활수급자 (주거·교육급여만)",
    "near_poor": "차상위계층 (의료급여·한부모·자활 등 차상위 확인)",
    "single_parent": "한부모가족 보호대상자",
    "disabled_severe": "장애의 정도가 심한 장애인",
    "disabled": "장애인 (심하지 않은 장애)",
    "merit": "국가유공자 상이 1~3급",
    "merit518": "5·18 민주유공자 상이 1~3급",
    "independence": "독립유공자 (또는 권리를 이어받은 유족 1명)",
    "minor": "고지서를 받은 사람이 미성년자",
    "three_kids": "자녀 3명 이상",
    "big_family": "가구원 5명 이상",
    "newborn": "3살이 안 된 아기가 있음",
    "life_support": "산소발생기·인공호흡기 등 생명유지장치를 씀",
    "sole_earner": "나 말고 가족을 부양할 사람이 없음",
    "unemployed": "실업급여를 받는 중",
    "rehab": "개인회생 절차 중",
    "treatment_1m": "본인이나 함께 사는 가족이 1개월 이상 치료가 필요함",
    "treatment_6m": "본인이나 함께 사는 가족이 6개월 이상 치료가 필요하거나 상중임",
    "disaster": "화재·풍수해·도난 등 재난 피해를 입음",
    "fine_arrears": "다른 과태료를 체납하고 있음",
    "health_arrears_3": "건강보험료를 3번 이상 밀림",
}

# 조건끼리의 포함 관계: 생계·의료급여 수급자는 수급자이기도 하다 등
_IMPLIES = {"livelihood": {"recipient"}, "housing_edu": {"recipient"},
            "disabled_severe": {"disabled"}, "treatment_6m": {"treatment_1m"}}


def _expand(conds: set[str]) -> set[str]:
    out = set(conds)
    for c in conds:
        out |= _IMPLIES.get(c, set())
    return out


def _won(n: int) -> str:
    return f"{n:,}원"


def _opinion_reductions(c: set[str], amount: int | None) -> list[dict]:
    out = [{
        "name": "자진납부 감경 (최대 20%)",
        "applies": True,
        "why": "의견제출 기한 안에 자진납부할 때 기관이 감경할 수 있어요. 아래 예시는 최대 비율을 적용한 계산이에요.",
        "how": "정확한 금액과 납부 방법을 발급 기관에 먼저 확인하세요. 감경액을 내면 절차가 끝나 의견제출·이의제기를 할 수 없음",
        "law": "질서위반행위규제법 제18조, 시행령 제5조·제3조①5의2호",
        "amount": f"약 {_won(amount - amount * 20 // 100)}" if amount else None,
        "steps": [
            ("어디에", "사전통지서를 보낸 기관에 문의하세요. 예상액만 보고 납부하지 마세요."),
            ("언제까지", "사전통지서에 적힌 의견제출 기한 안."),
            ("그다음", "내는 순간 절차가 끝나 의견제출·이의제기를 할 수 없어요. 억울하거나 50% 감경 대상이면 내기 전에 먼저 의견을 내세요."),
        ],
    }]
    half = {"recipient", "single_parent", "disabled_severe", "merit", "minor"} & c
    if half:
        blocked = "fine_arrears" in c
        out.append({
            "name": "사회적 약자 감경 (50% 범위)",
            "applies": not blocked,
            "why": ("다른 과태료를 체납 중이면 받을 수 없음" if blocked else
                    "해당: " + ", ".join(CONDITIONS.get(k, "기초생활수급자") for k in sorted(half))),
            "how": "의견제출 기한 안에 의견제출서와 증빙(수급자증명서 등)을 냄. 행정청 재량이며 자진납부 감경과 함께 받을 수 있음",
            "law": "질서위반행위규제법 시행령 제2조의2·제3조①5의2호·6호",
            "amount": f"최대 {_won(amount * 50 // 100)} 줄어듦" if amount and not blocked else None,
            "steps": [] if blocked else [
                ("어디에", "사전통지서를 보낸 기관(고지서에 적힌 담당 부서). 방문·우편·팩스 등 사전통지서에 적힌 방법으로."),
                ("무엇을 내나", "의견제출서(사전통지서에 함께 온 양식)와 해당함을 보여 주는 증명서"
                               "(예: 수급자증명서, 한부모가족증명서, 장애인증명서, 국가유공자증, 미성년자는 주민등록등본)."),
                ("언제까지", "사전통지서의 의견제출 기한 안. 감경은 의견제출 결과로 정해져요(시행령 제2조의2①)."),
                ("그다음", "감경할지와 금액은 기관이 정해요(재량). 20% 감경액을 먼저 내 버리면 절차가 끝나니, "
                          "증명서를 낸 뒤 기관이 알려 주는 금액으로 내세요."),
            ],
        })
    return out


def _fine(c: set[str], amount: int | None, stage: str, due_date: str | None, today: dt.date) -> list[dict]:
    out = []
    if stage == "opinion" and isinstance(due_date, str):
        try:
            due = dt.date.fromisoformat(due_date)
        except ValueError:
            due = None
        if due is not None and due.isoformat() == due_date and today <= due:
            out = _opinion_reductions(c, amount)
    split = {"recipient", "near_poor", "single_parent", "disabled", "sole_earner", "disaster",
             "treatment_1m", "rehab", "unemployed"} & c
    if split:
        out.append({
            "name": "분할납부·납부 연기 (징수유예)",
            "applies": True,
            "why": "해당: " + ", ".join(CONDITIONS.get(k, "기초생활수급자") for k in sorted(split)),
            "how": "신청서와 사유 증명서류를 고지한 기관에 냄. 9개월 이내(1회 3개월 연장), 유예 기간에는 가산금 없음",
            "law": "질서위반행위규제법 제24조의3, 시행령 제7조의2·제7조의3",
            "amount": None,
            "steps": [
                ("어디에", "과태료를 부과한 기관(고지서에 적힌 담당 부서). 전자문서로도 낼 수 있어요."),
                ("무엇을 내나", "「분할납부·납부기일의 연기·징수유예등 기간연장 신청서」(시행령 별지 제1호서식)와 "
                               "사유를 증명하는 서류(예: 수급자증명서, 진단서, 실업급여 수급 확인)."),
                ("언제까지", "정해진 신청 기한은 없지만, 결정까지 최대 20일 걸리니 납부기한 전에 일찍 내세요."),
                ("그다음", "기관이 20일 안에 결정해 알려 줘요. 승인되면 신청한 날부터 효력이 있고, "
                          "기간은 9개월 이내(사유가 계속되면 1번 3개월 연장)예요."),
            ],
        })
    return out


def _local_tax(c: set[str], amount: int | None) -> list[dict]:
    hit = {"disaster", "treatment_6m"} & c
    if not hit:
        return []
    return [{
        "name": "징수유예 (납부 연기·분할)",
        "applies": True,
        "why": "해당: " + ", ".join(CONDITIONS[k] for k in sorted(hit)),
        "how": "시·군·구청 세무과에 신청. 납부기한 10일 전까지 신청했는데 10일 안에 답이 없으면 승인된 것으로 봄",
        "law": "지방세징수법 제25조·제25조의2·제25조의3·제28조, 시행령 제31조·제32조·제33조",
        "amount": None,
        "steps": [
            ("어디에", "고지서를 보낸 시·군·구청 세무 부서. 전자문서로도 낼 수 있어요(시행령 제32조)."),
            ("무엇을 내나", "신청서에 이름·주소, 세금 종류·세액·납부기한, 미루거나 나눌 세액, 이유와 기간, "
                           "나눠 낼 경우 회당 세액과 횟수를 적어요. 사유를 확인할 서류(진단서 등)는 기관에 물어보세요."),
            ("언제까지", "납부기한 3일 전까지(시행령 제32조①). 10일 전까지 내면, 10일 안에 답이 없을 때 승인된 것으로 봐요(법 제25조의3③)."),
            ("그다음", "승인되면 유예 세액·분할 금액·횟수·기간이 적힌 문서가 와요. 효력은 신청한 날부터이고, "
                      "기간은 6개월 이내(사유가 계속되면 1번 6개월 더), 유예 기간에는 납부지연가산세가 붙지 않아요(법 제28조)."),
        ],
    }]


def _health(c: set[str], amount: int | None) -> list[dict]:
    if "health_arrears_3" not in c:
        return []
    return [{
        "name": "체납 보험료 분할납부",
        "applies": True,
        "why": "건강보험료를 3번 이상 밀린 경우",
        "how": "국민건강보험공단에 분할납부 신청",
        "law": "국민건강보험법 제82조, 시행규칙 제55조",
        "amount": None,
        "steps": [
            ("어디에", "국민건강보험공단(가까운 지사 또는 고지서에 적힌 문의처)."),
            ("무엇을 내나", "「건강보험 체납보험료 분할납부 신청서」(시행규칙 별지 제31호서식)."),
            ("언제까지", "3번 이상 밀린 뒤라면 언제든. 공단도 체납처분 전에 신청할 수 있다고 알려 줘야 해요(법 제82조②)."),
            ("그다음", "특별한 사유가 없으면 승인돼요. 24회 이내로 나누고, 매달 그달 보험료와 연체금 이상을 내요. "
                      "매번 납부기일 10일 전까지 분할 고지서가 와요. 정당한 사유 없이 5번 이상 안 내면 승인이 취소돼요."),
        ],
    }]


# 전기: 세칙 전기요금 감액기준 표 (월 한도, 여름철 한도)
_ELEC_WELFARE = [  # (조건, 이름, 월 한도, 여름철 한도, 약관 근거)
    ({"disabled_severe"}, "장애인 복지할인", 16000, 20000, "제67조⑥2호 가목"),
    ({"merit"}, "국가유공자 복지할인", 16000, 20000, "제67조⑥2호 나목"),
    ({"merit518"}, "5·18 민주유공자 복지할인", 16000, 20000, "제67조⑥2호 다목"),
    ({"independence"}, "독립유공자 복지할인", 16000, 20000, "제67조⑥2호 라목"),
    ({"livelihood"}, "기초생활수급자(생계·의료) 복지할인", 16000, 20000, "제67조⑥2호 마목"),
    ({"housing_edu"}, "기초생활수급자(주거·교육) 복지할인", 10000, 12000, "제67조⑥2호 마목"),
    ({"near_poor", "single_parent"}, "차상위계층 복지할인", 8000, 10000, "제67조⑥2호 사목"),
]
_ELEC_FAMILY = [  # 30% 할인
    ({"three_kids"}, "다자녀(3자녀 이상) 할인", 16000, "제67조⑥4호 가목"),
    ({"big_family"}, "대가족(5인 이상) 할인", 16000, "제67조⑥4호 나목"),
    ({"newborn"}, "출산가구(3살 미만 영아) 할인", 16000, "제67조⑥4호 라목"),
    ({"life_support"}, "생명유지장치 사용 가구 할인", None, "제67조⑥4호 다목"),
]


_ELEC_WHERE = ("어디에", "한전ON(online.kepco.co.kr), 행정복지센터(주민센터), 한전사업소 방문, 또는 전화(국번 없이 123)·우편·팩스. "
                       "전기·도시가스·TV수신료를 한 번에 신청하려면 정부24 「요금감면 통합신청」.")
_ELEC_WHEN = ("언제까지", "언제든 신청할 수 있어요. 신청한 달 요금부터 할인되고, 지난 달 요금은 돌려받지 못해요.")
_ELEC_AFTER = ("그다음", "다음 청구서에 할인 항목이 있는지 확인하세요. 이사하거나 수급 자격이 끝나면 그다음 달부터 할인이 멈추니 이사 후 다시 신청하세요.")


def _elec_docs(keys: set[str]) -> tuple[str, str]:
    if "life_support" in keys:
        return ("무엇을 내나", "처방전이나 의사 진단서·소견서(생명유지장치 사용 확인).")
    if keys & {"three_kids", "big_family", "newborn"}:
        return ("무엇을 내나", "따로 낼 서류는 보통 없어요(가족 관계는 기관이 확인). 외국인·재외동포는 외국인증명서·국내거소확인증 등.")
    return ("무엇을 내나", "수급자·장애인·유공자·차상위 자격과 주민등록등본은 기관이 직접 확인해서 따로 낼 필요가 없어요"
                          "(주민센터는 담당 공무원이 확인, 한전ON·123·사업소는 본인 정보 제공에 동의).")


def _electricity(c: set[str], amount: int | None) -> list[dict]:
    out = []
    welfare = [w for w in _ELEC_WELFARE if w[0] & c]
    family = [f for f in _ELEC_FAMILY if f[0] & c]
    for keys, name, cap, summer, art in welfare:
        est = f"이번 달 약 {_won(min(amount, cap))} 할인" if amount else None
        out.append({"name": name, "applies": True, "why": "해당하는 가구",
                    "how": "한전(국번 없이 123)·주민센터·한전ON에 신청. 신청한 달 요금부터 할인되고 자동 적용되지 않음",
                    "law": f"한전 전기공급약관 {art}, 세칙 감액기준(월 {_won(cap)} 한도, 여름철 {_won(summer)}), 정부24 전기 요금 복지할인 안내",
                    "amount": est, "steps": [_ELEC_WHERE, _elec_docs(keys), _ELEC_WHEN, _ELEC_AFTER]})
    for keys, name, cap, art in family:
        if amount:
            cut = amount * 30 // 100
            est = f"이번 달 약 {_won(min(cut, cap) if cap else cut)} 할인"
        else:
            est = None
        out.append({"name": name, "applies": True, "why": "해당하는 가구",
                    "how": "한전(123)·한전ON에 신청. 신청한 달 요금부터 할인",
                    "law": f"한전 전기공급약관 {art}, 세칙 감액기준(전기요금의 30%" + (f", 월 {_won(cap)} 한도)" if cap else ")")
                           + ", 정부24 전기 요금 복지할인 안내",
                    "amount": est, "steps": [_ELEC_WHERE, _elec_docs(keys), _ELEC_WHEN, _ELEC_AFTER]})
    if len(out) > 1:
        stack = [w for w in welfare if w[0] & {"livelihood", "housing_edu", "near_poor", "single_parent"}]
        note = ("여러 할인에 해당해도 가장 큰 할인 하나만 적용됩니다"
                + ("(다만 수급자·차상위 할인은 대가족·다자녀·출산·생명유지장치 할인과 함께 받을 수 있고, "
                   "이때는 수급자·차상위 할인을 먼저 뺀 뒤 남은 요금에 30% 할인을 적용)" if stack and family else "")
                + ".")
        combined = None
        if stack and family and amount:
            w_cap = max(w[2] for w in stack)
            w_cut = min(amount, w_cap)
            rest = amount - w_cut
            f_cut = max(min(rest * 30 // 100, f[2]) if f[2] else rest * 30 // 100 for f in family)
            combined = f"함께 받으면 이번 달 약 {_won(w_cut + f_cut)} 할인 ({_won(w_cut)} 먼저, 남은 요금의 30% {_won(f_cut)})"
        out.append({"name": "중복 적용 안내", "applies": None, "why": note, "how": "", "law": "한전 전기공급약관 제67조⑥",
                    "amount": combined, "steps": []})
    return out


_GAS_KEYS = {"livelihood": "기초생활수급자", "housing_edu": "기초생활수급자", "near_poor": "차상위계층",
             "single_parent": "차상위계층(한부모가족)", "disabled_severe": "장애의 정도가 심한 장애인",
             "merit": "국가유공자 상이 1~3급", "merit518": "5·18 민주유공자 상이 1~3급",
             "independence": "독립유공자", "three_kids": "다자녀(3자녀 이상) 가구"}


def _gas(c: set[str], amount: int | None) -> list[dict]:
    hit = sorted({_GAS_KEYS[k] for k in c if k in _GAS_KEYS})
    if not hit:
        return []
    return [{
        "name": "도시가스 요금 경감 (사회적 배려대상자)",
        "applies": True,
        "why": "해당: " + ", ".join(hit),
        "how": "도시가스사·행정복지센터·지방보훈청 또는 정부24·복지로에 신청. 기본요금을 뺀 사용요금에서 경감",
        "law": ("도시가스사업법 제20조의3, 시행규칙 제34조~제34조의3·별표9의2, 「도시가스요금 경감지원금액 한도 산정 등에 관한 지침」, "
                "정부24 사회적 배려대상자 도시가스요금 경감 안내"),
        # 자격별 정확한 금액은 공개 표가 없어 정부24에 나온 전체 범위만 보여 준다
        "amount": "자격에 따라 겨울(12~3월) 월 18,000~148,000원, 그 밖의 달 월 2,470~9,900원 범위",
        "steps": [
            ("어디에", "주민등록 주소지의 도시가스사, 행정복지센터(주민센터), 지방보훈청 방문, 또는 정부24·복지로 온라인. "
                      "전기·TV수신료와 한 번에 하려면 정부24 「요금감면 통합신청」."),
            ("무엇을 내나", "도시가스요금 경감 지원 신청서와 개인정보 수집·이용·제공 위탁 동의서. "
                           "다자녀 가구는 18세 미만 자녀가 주민등록표로 확인되지 않으면 가족관계증명서, 장애가 있는 외국인은 외국인등록증 사실증명 등."),
            ("언제까지", "언제든 신청할 수 있어요. 겨울(12~3월)에 경감 폭이 크니 빨리 할수록 좋아요."),
            ("그다음", "다음 고지서에 경감 금액이 찍혔는지 확인하세요. 이사하면 다시 신청해야 해요."),
        ],
    }]


_RULES = {"local_tax": _local_tax, "health_insurance": _health,
          "electricity": _electricity, "gas": _gas}


def check(doc_type: str, conditions: list[str] | set[str], amount: int | None = None, *,
          stage: str = "unknown", due_date: str | None = None, today: dt.date | None = None) -> list[dict]:
    """해당할 수 있는 제도 목록. 알 수 없는 조건 키는 무시한다."""
    if doc_type != "fine" and doc_type not in _RULES:
        return []
    c = _expand({k for k in conditions if k in CONDITIONS})
    amount = amount if amount and amount > 0 else None
    if doc_type == "fine":
        return _fine(c, amount, stage, due_date, today or dt.date.today())
    return _RULES[doc_type](c, amount)


def check_text(doc_type: str, conditions: list[str] | set[str], amount: int | None = None, *,
               stage: str = "unknown", due_date: str | None = None, today: dt.date | None = None) -> str:
    items = check(doc_type, conditions, amount, stage=stage, due_date=due_date, today=today)
    if not items:
        return "지금 정보로 안내할 수 있는 제도를 찾지 못했어요. 고지서를 보낸 기관에 가능한 절차와 기한을 확인해 주세요."
    lines = []
    for it in items:
        mark = "ℹ️" if it["applies"] is None else ("✅" if it["applies"] else "⛔")
        lines.append(f"{mark} {it['name']} — {it['why']}")
        if it["amount"]:
            lines.append(f"   예상: {it['amount']}")
        if it["how"]:
            lines.append(f"   할 일: {it['how']}")
        for label, text in it.get("steps", []):
            lines.append(f"   · {label}: {text}")
        lines.append(f"   근거: {it['law']}")
    lines.append("※ '해당할 수 있다'는 판별입니다. 실제 적용은 신청과 기관 확인이 필요해요.")
    return "\n".join(lines)


# 고지서 종류별로 화면에 물어볼 조건(관계없는 질문은 묻지 않는다)
RELEVANT: dict[str, list[str]] = {
    "fine": ["livelihood", "housing_edu", "near_poor", "single_parent", "disabled_severe", "disabled", "merit",
             "minor", "sole_earner", "unemployed", "rehab", "treatment_1m", "disaster", "fine_arrears"],
    "local_tax": ["disaster", "treatment_6m"],
    "health_insurance": ["health_arrears_3"],
    "electricity": ["livelihood", "housing_edu", "near_poor", "single_parent", "disabled_severe", "merit", "merit518",
                    "independence", "three_kids", "big_family", "newborn", "life_support"],
    "gas": ["livelihood", "housing_edu", "near_poor", "single_parent", "disabled_severe", "merit", "merit518",
            "independence", "three_kids"],
}
