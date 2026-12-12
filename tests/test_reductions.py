"""감면·감경 판별 규칙 표 테스트 (reductions.py).

Value: protects=가족 상황으로 받을 수 있는 감면을 조문대로 알려 주는 것;
fails_when=대상이 아닌데 해당한다고 하거나, 대상인데 빠뜨리거나, 한도·제외 사유를 틀릴 때.
"""
import pytest

from reductions import CONDITIONS, RELEVANT, check, check_text


def names(doc, conds, amount=None):
    return [i["name"] for i in check(doc, conds, amount) if i["applies"]]


def test_fine_everyone_gets_self_payment_reduction_with_objection_warning():
    items = check("fine", [], 40000)
    assert [i["name"] for i in items] == ["자진납부 감경 (최대 20%)"]
    assert items[0]["amount"] == "약 32,000원" and "이의제기를 할 수 없음" in items[0]["how"]


@pytest.mark.parametrize("cond", ["livelihood", "housing_edu", "single_parent", "disabled_severe", "merit", "minor"])
def test_fine_half_reduction_targets_match_decree_2_2(cond):
    assert "사회적 약자 감경 (50% 범위)" in names("fine", [cond], 40000)


@pytest.mark.parametrize("cond", ["disabled", "merit518", "independence", "three_kids", "unemployed"])
def test_fine_half_reduction_not_for_others(cond):
    assert "사회적 약자 감경 (50% 범위)" not in names("fine", [cond], 40000)


def test_fine_arrears_blocks_half_reduction():
    items = check("fine", ["livelihood", "fine_arrears"], 40000)
    half = next(i for i in items if i["name"].startswith("사회적 약자"))
    assert half["applies"] is False and half["amount"] is None and "체납" in half["why"]


@pytest.mark.parametrize("cond", ["near_poor", "disabled", "sole_earner", "disaster", "treatment_1m", "rehab",
                                  "unemployed", "treatment_6m"])
def test_fine_installment_targets_match_law_24_3(cond):
    assert "분할납부·납부 연기 (징수유예)" in names("fine", [cond])


def test_electricity_caps_follow_kepco_table():
    one = lambda c: check("electricity", [c], 48620)[0]  # noqa: E731
    assert one("livelihood")["amount"] == "이번 달 약 16,000원 할인"
    assert one("housing_edu")["amount"] == "이번 달 약 10,000원 할인"
    assert one("near_poor")["amount"] == "이번 달 약 8,000원 할인"
    assert one("three_kids")["amount"] == "이번 달 약 14,586원 할인"  # 30% = 14,586 < 16,000
    assert check("electricity", ["big_family"], 90000)[0]["amount"] == "이번 달 약 16,000원 할인"  # 한도
    assert check("electricity", ["livelihood"], 5000)[0]["amount"] == "이번 달 약 5,000원 할인"  # 요금보다 많이 안 깎음


def test_electricity_overlap_note():
    items = check("electricity", ["livelihood", "three_kids"], 48620)
    note = items[-1]
    assert note["name"] == "중복 적용 안내" and "함께 받을 수 있고" in note["why"] and note["applies"] is None
    # 약관 제67조⑥ 단서: 마목(16,000원)을 먼저 빼고 남은 32,620원의 30% = 9,786원 → 합계 25,786원
    assert note["amount"] == "함께 받으면 이번 달 약 25,786원 할인 (16,000원 먼저, 남은 요금의 30% 9,786원)"
    only_family = check("electricity", ["three_kids", "big_family"], 48620)[-1]
    assert "가장 큰 할인 하나만" in only_family["why"] and "함께 받을" not in only_family["why"]
    assert only_family["amount"] is None


def test_electricity_mild_disability_not_eligible():
    assert check("electricity", ["disabled"], 48620) == []


def test_gas_targets_and_no_amount_invented():
    items = check("gas", ["three_kids", "minor"], 67749)
    assert len(items) == 1 and "다자녀" in items[0]["why"] and items[0]["amount"] is None
    assert check("gas", ["big_family", "newborn"], 67749) == []  # 가스는 대가족·출산 경감 없음


def test_local_tax_and_health():
    assert names("local_tax", ["treatment_6m"]) == ["징수유예 (납부 연기·분할)"]
    assert names("local_tax", ["treatment_1m"]) == []  # 지방세는 6개월 이상
    assert names("health_insurance", ["health_arrears_3"]) == ["체납 보험료 분할납부"]


def test_unknown_inputs_are_ignored_and_text_has_disclaimer():
    assert check("other", ["livelihood"]) == []
    assert check("gas", ["nope"]) == []
    assert "판별" in check_text("fine", ["livelihood"], 40000)
    assert "찾지 못했어요" in check_text("gas", [], 1000)


def test_relevant_keys_are_known_conditions():
    for keys in RELEVANT.values():
        assert set(keys) <= set(CONDITIONS)


def test_reduction_numbers_pass_number_guard():
    """판별 결과의 금액은 도구 결과로 들어가므로 숫자 검사가 허용해야 한다."""
    from canon import unsupported

    src = check_text("electricity", ["livelihood", "three_kids"], 48620)
    assert unsupported("월 16,000원까지 할인돼요. 이번 달 약 14,586원 할인.", [src]) == []
