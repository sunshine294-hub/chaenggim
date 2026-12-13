"""챙김 — 확인한 고지서를 쉽게 읽고, 다음 행동과 공유 범위를 직접 선택한다."""
from __future__ import annotations

import base64
import datetime as dt
import hashlib
import html
import secrets

import streamlit as st

import examples
import guidance
import mobile_voice
import pipeline
import reductions
import presentation as ui
import privacy_bridge
from family import family_list, save_choice
from notice_server import (DOC_TYPES, LAW, STAGE_LABELS, add_months, connect, household_exists,
                           penalty_added)

# 고지서에 인쇄된 번호와 별도로 관리하는 기관 출처 (2026-12-13 확인).
CONTACTS = {
    "electricity": ("한국전력공사 고객센터 123", "https://www.kepco.co.kr/home/customer/csinformation/conts.do"),
    "health_insurance": ("국민건강보험공단 1577-1000", "https://www.nhis.or.kr/english/wbheaa02000m01.do"),
    "local_tax": ("위택스 지방세 상담", "https://chatbot.wetax.go.kr/"),
}

st.set_page_config(page_title="챙김 · 고지서를 쉬운 말로", page_icon="📮", layout="centered")
st.html(ui.STYLE)
ss = st.session_state
today = dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).date()
conn = connect()
token = st.query_params.get("h")
hh = token if household_exists(conn, token) else None
ss.setdefault("serial", 0)
ss.setdefault("upload_nonce", secrets.token_urlsafe(20))
ss.setdefault("quota_id", secrets.token_urlsafe(16))


def clear_document():
    for key in list(ss):
        if key in {"reading", "sample", "confirmed", "saved_id", "more", "include_amount",
                   "error", "checked", "date-personal", "practice", "preview"} or key.startswith("cond-"):
            del ss[key]
    ss.upload_nonce = secrets.token_urlsafe(20)
    ss.serial += 1
    ss.to_top = True


if ss.get("context_hh") != hh:
    clear_document()
    ss.context_hh = hh


def large(text):
    st.html(f'<div class="ch-line">{html.escape(text)}</div>')


def read_upload(raw):
    try:
        png = pipeline.normalize_image(raw)
    except pipeline.BadImage as exc:
        ss.error = str(exc)
        return
    ip = (st.context.headers.get("X-Forwarded-For") or "").split(",")[0].strip()
    keys = ["hh:" + (hh or ss.quota_id)]
    if ip:
        keys.append("ip:" + hashlib.sha256(ip.encode()).hexdigest())
    if not pipeline.take_quota(conn, keys, today):
        ss.error = "오늘 이용 횟수를 다 썼어요. 내일 다시 해 주세요."
        return
    with pipeline.slot() as ok:
        if not ok:
            ss.error = "지금 사람이 많아요. 잠시 뒤에 다시 해 주세요."
            return
        with st.spinner("사진을 두 번 읽고 금액과 기한의 뜻을 맞춰 보고 있어요."):
            try:
                ss.reading = private_reading(pipeline.read_notice(png))
                ss.preview = png
            except Exception as exc:
                ss.error = pipeline.read_error_message(exc)


def private_reading(r):
    """단계 일치 여부를 먼저 판정하고 제목·숫자·기한 외 자유 텍스트는 세션에 남기지 않는다."""
    stage = pipeline.stage_of(r)
    title = privacy_bridge.safe_display_title(r.values["doc_type"], r.fields.get("title"))
    kind = STAGE_LABELS[stage] if stage != "unknown" else ""
    fields = dict(title=title, deadline_kind=kind)
    def minimal(v):
        return dict(doc_type=v.get("doc_type"), amount=v.get("amount"), due_date=v.get("due_date"), phone=None)
    return pipeline.Reading(fields, minimal(r.values), minimal(r.values_b),
                            list(r.mismatches), fields_b=fields.copy())


def receive_upload(value):
    if (type(value) is dict and set(value) == {"sample", "nonce"}
            and value["nonce"] == ss.upload_nonce and type(value["sample"]) is str
            and value["sample"] in examples.SAMPLES):
        ss.sample = value["sample"]
        ss.reading = examples.example_reading(ss.sample)
    else:
        try:
            raw = privacy_bridge.decode_review(value, ss.upload_nonce)
        except ValueError as exc:
            ss.error = str(exc)
        else:
            read_upload(raw)
    ss.to_top = True
    st.rerun()


def practice_menu():
    with st.expander("예시로 연습하기", icon=":material/menu_book:", key="examples"):
        st.caption("실제 사진이 없어도 해 볼 수 있어요. 연습한 내용은 저장되지 않아요.")
        thumbnails = st.checkbox("예시 사진도 함께 보기", key="thumbnails")
        cols = st.columns(2)
        for i, (name, (doc, label, *_)) in enumerate(examples.SAMPLES.items()):
            kind = DOC_TYPES.get(doc, "법원 문서")
            if thumbnails:
                cols[i % 2].image(str(examples.ROOT / name), width="stretch")
            if cols[i % 2].button(f"{kind} · {label}", key=f"ex-{name}", width="stretch"):
                ss.to_top = True
                ss.sample, ss.reading = name, examples.example_reading(name)
                st.rerun()


def listen(info, text, doc, stage="unknown", amount=None, due=None):
    try:
        parts = mobile_voice.clips_for(info, doc, stage, amount, due)
    except (KeyError, ValueError):
        # 숫자를 정확히 표현할 수 없을 때 잘못된 음원을 재생하지 않는다.
        parts = None
    st.iframe(guidance.speech_html(text, parts=parts), height=80, alt="한국어로 안내 듣기")


def ask_for_help(info, doc, phone=None):
    with st.expander("도움을 부탁할래요", icon=":material/forum:", key=f"support-{ss.serial}"):
        st.markdown("**기관에 직접 물어볼 때**")
        large("“" + info["question"] + "”")
        st.iframe(guidance.speech_html(info["question"], parts=[info["question"]]),
                  height=80, alt="전화 질문 듣기")
        if phone and not ss.get("sample"):
            st.text(f"고지서에 적힌 번호 · {phone} (진위 미확인)")
        if doc in CONTACTS and not ss.get("sample"):
            label, url = CONTACTS[doc]
            st.markdown(f"기관 안내 · [{label}]({url})")
        st.caption("전화하기 전에 발급 기관의 공식 홈페이지에서 번호를 확인하세요.")
        st.markdown("**가족이나 가까운 분에게 부탁할 때**")
        st.code(info["family"], language=None, wrap_lines=True)
        st.caption("이 문구만 복사해서 보내세요. 금액이나 우리 집 주소는 들어가지 않아요.")


def verify(r, stage, sample):
    st.subheader("고지서와 같은가요?")
    if not r.supported:
        st.warning("이 종류는 설명할 수 없어요. 문서를 보낸 기관에 직접 문의하세요.")
        return
    if r.mismatches:
        fields = ", ".join(pipeline.LABELS[k] for k in r.mismatches)
        st.warning(f"두 번 읽은 {fields} 값이 달라요. 글씨가 선명하게 다시 찍어 주세요.")
        return
    if not r.ok:
        st.warning("금액이나 기한을 못 찾았어요. 고지서 전체가 나오게 다시 찍어 주세요.")
        return
    v = r.values
    left = (dt.date.fromisoformat(v["due_date"]) - today).days
    info = guidance.guide(v["doc_type"], stage, left)
    if stage == "unknown":
        st.warning(info["headline"] + " 제목과 날짜 옆 글씨가 함께 보이게 다시 찍어 주세요.")
        st.write(info["lesson"])
        listen(info, info["headline"] + " " + info["action"], v["doc_type"])
        ask_for_help(info, v["doc_type"])
        return
    with st.container(border=True):
        large(str(r.fields.get("title") or DOC_TYPES[v["doc_type"]]))
        large(f"고지서에 적힌 금액  {v['amount']:,}원")
        st.html(f'<div class="ch-date">{STAGE_LABELS[stage]} · {ui.date_text(v["due_date"])}</div>')

    if sample:
        for label, image in examples.lesson_rows(sample):
            if label in ("금액", "기한"):
                st.image(image, width="stretch")
        with st.expander("고지서 읽는 법과 원본 보기", icon=":material/search:"):
            st.write(info["lesson"])
            for label, image in examples.lesson_rows(sample):
                if label.startswith("문의처"):
                    st.image(image, caption=label, width="stretch")
            st.image(str(examples.ROOT / sample))
    else:
        # 확인 전까지 세션 메모리에만 둔다. 공개 미디어 URL 또는 파일을 만들지 않는다.
        with st.expander("확인한 세 줄과 대조하기", expanded=True):
            st.write(info["lesson"])
            file = ss.get("preview")
            if file is not None:
                data = base64.b64encode(file).decode("ascii")
                st.html(f'<img alt="가림 처리 후 보낸 부분" style="width:100%" src="data:image/png;base64,{data}">')
            else:
                st.write("원본 고지서의 제목, 금액, 날짜 옆 글씨와 비교해 주세요.")
    if st.button("사진과 같아요 · 나만 보기", type="primary", key="confirm", width="stretch"):
        ss.pop("preview", None)
        ss.confirmed = True
        ss.to_top = True
        st.rerun()
    st.caption("우리 집 목록에 자동으로 저장되지 않아요.")


def details(r, sample, stage):
    v = r.values
    doc, amount = v["doc_type"], v["amount"]
    due = dt.date.fromisoformat(v["due_date"])
    if stage == "opinion":
        st.write("기한 안에 감경된 금액을 납부하면 절차가 끝나 의견 제출과 이의 제기를 할 수 없어요.")
        st.markdown("[질서위반행위규제법 제18조](https://www.law.go.kr/lsLinkCommonInfo.do?chrClsCd=010202&lsJoLnkSeq=1033704851) · "
                    "[시행령 제3조](https://www.law.go.kr/lsLinkCommonInfo.do?chrClsCd=010202&lspttninfSeq=130751)")
        return
    with st.expander("기한을 넘기면 얼마나 더 붙을까요?"):
        later = add_months(due, 1)
        added = penalty_added(doc, amount, due, later)
        st.write(f"납부기한에서 한 달 지난 {later} 기준으로 약 **{added:,}원**이 더 붙는다는 계산이에요.")
        st.caption(f"{LAW[doc]} 기준 추정치예요. 실제 금액은 발급 기관에 확인하세요.")
        if doc == "local_tax":
            st.caption("세목별 금액 대신 합계로 계산해 실제보다 클 수 있어요.")
        if doc == "gas":
            st.caption("경기도 기준이며 지역에 따라 달라요.")
        if doc != "fine" and not sample:
            if "more" not in ss and st.button("근거를 찾아 쉬운 말로 더 읽기", key="explain"):
                with pipeline.slot() as ok:
                    if ok:
                        with st.spinner("관련 근거를 확인하고 있어요."):
                            try:
                                text, _ = pipeline.explain(r, "")
                                ss.more = pipeline.clean_lines(text)
                            except Exception:
                                ss.more = []
                    else:
                        st.warning("지금 사람이 많아요. 잠시 뒤 다시 시도해 주세요.")
            if "more" in ss:
                large(f"한 달 뒤 예상 합계는 {amount + added:,}원이에요. 고지 금액과 추가 금액을 합한 값이에요.")
                help_line = pipeline.verified_help(doc, ss.more)
                if help_line not in ss.more:
                    st.caption("추가 해설의 근거를 확인하지 못해 미리 검토한 안내를 보여 드려요.")
                large(help_line)


def benefits(v, stage):
    doc = v["doc_type"]
    st.caption("해당하는 상황만 선택하세요. 선택 내용은 가족 목록에 저장하지 않아요.")
    picked = [key for key in reductions.RELEVANT.get(doc, [])
              if st.checkbox(reductions.CONDITIONS[key], key="cond-" + key)]
    if st.button("가능한 제도 확인하기", key="check", type="primary"):
        ss.checked = picked
    if ss.get("checked") != picked:
        return
    items = reductions.check(doc, picked, v["amount"], stage=stage, due_date=v["due_date"], today=today)
    if not items:
        st.info("지금 확인된 조건으로 안내할 제도를 찾지 못했어요. 다른 방법이 있는지 기관에 문의해 보세요.")
    for item in items:
        with st.container(border=True):
            large(item["name"])
            if item["applies"] is False:
                st.warning("선택한 조건에서는 적용이 어려워요.")
            st.write(item["why"])
            if item["amount"]:
                st.write("예상 금액  **" + item["amount"] + "**")
            if item["how"]:
                st.write(item["how"])
            for label, value in item.get("steps", []):
                st.write(f"**{label}**  {value}")
            st.caption("근거 · " + item["law"])
    if items:
        st.caption("가능성을 살펴본 결과예요. 실제 적용과 금액은 기관에서 확인하세요.")


def benefit_label(doc, stage):
    if doc in {"electricity", "gas"}:
        return "할인받을 수 있나요?"
    if stage == "opinion":
        return "금액을 줄일 수 있나요?"
    if doc == "health_insurance":
        return "나눠 낼 수 있나요?"
    return "나눠 내거나 미룰 수 있나요?"


def result(r, stage, sample):
    v = r.values
    doc, amount, due = v["doc_type"], v["amount"], v["due_date"]
    left = (dt.date.fromisoformat(due) - today).days
    info = guidance.guide(doc, stage, left)
    summary = f"{DOC_TYPES[doc]}. 고지서 금액 {amount:,}원. {STAGE_LABELS[stage]}은 {ui.date_text(due)}."
    listen(info, summary + " " + info["headline"] + " " + info["action"], doc, stage, amount, due)
    # 기한에 대한 설명은 숫자와 함께, 행동은 한 가지부터 읽을 수 있게 보여 준다.
    action = info["action"]
    if left < 0 and stage == "payment":
        action = "이미 냈는지 먼저 확인하세요. " + action
    elif left == 0:
        action = "오늘 마감 시간을 먼저 확인하세요. " + action
    st.html(f'<div class="ch-next"><strong>오늘 할 일</strong>{html.escape(action)}</div>')
    if stage == "opinion" and left >= 0:
        st.warning("감경된 금액을 내면 의견 제출이나 이의 제기를 할 수 없어요. 내용이 다르면 내기 전에 먼저 확인하세요.")
    if sample and doc in {"electricity", "gas"}:
        with st.expander("납부 계좌 확인하기 · 연습", icon=":material/account_balance:"):
            if doc == "electricity":
                st.write("이 예시는 자동이체 계좌예요. 돈을 보낼 계좌로 안내하지 않아요.")
            else:
                st.write("이 예시의 납부 계좌는 가상은행 111-••••-••••-44예요. 실제로 송금할 수 없어요.")
            st.caption("실제 고지서는 이 기기에서만 원본을 대조해요. 계좌가 맞는지 발급 기관에 확인하세요.")
    with st.expander(benefit_label(doc, stage), icon=":material/savings:", key=f"options-{ss.serial}"):
        benefits(v, stage)
    ask_for_help(info, doc, v.get("phone"))
    with st.expander("기한을 기억해 주세요", icon=":material/calendar_month:", key=f"remember-{ss.serial}"):
        if sample:
            st.caption("연습 화면에서는 저장하지 않아요. 실제 사진에서는 내 달력에 넣거나 우리 집 목록에 저장할 수 있어요.")
            step = st.selectbox("신청 기록 연습", ["신청 예정", "신청함", "적용 확인", "다시 확인 필요"], key="practice")
            if step in ("신청함", "다시 확인 필요"):
                st.info("다음 청구서에서 할인 항목을 찾거나 기관에 처리 결과를 물어보세요.")
        else:
            save_choice(conn, hh, r, stage, today)
    with st.expander("자세히 알아보기", icon=":material/info:", key=f"details-{ss.serial}"):
        st.write(info["lesson"])
        details(r, sample, stage)


home = not ss.get("reading") and not ss.get("error")
st.html(ui.brand(home))
anchor = st.empty()
if ss.pop("to_top", False):
    anchor.html("""<script>requestAnimationFrame(() => {
        document.querySelector('main h1')?.scrollIntoView({block:'start', behavior:'instant'});
    });</script>""", unsafe_allow_javascript=True)
if token and hh is None:
    st.warning("우리 집 주소를 확인하지 못했어요. 기존 목록을 찾으려면 저장한 주소를 확인하세요.")
# 컴포넌트의 위치와 키를 유지한다. 결과를 볼 때도 원본은 기기 안에만 있다.
reading = ss.get("reading")
doc = reading.values["doc_type"] if reading else None
stage = pipeline.stage_of(reading) if reading else "unknown"
ready = bool(reading and ss.get("confirmed") and stage != "unknown" and reading.ok and reading.supported)
summary_slot = st.empty()
if ready:
    v = reading.values
    left = (dt.date.fromisoformat(v["due_date"]) - today).days
    summary_slot.html(ui.summary(DOC_TYPES[doc], v["amount"], v["due_date"], stage, left,
                                 practice=bool(ss.get("sample"))))
if not ss.get("sample"):
    phase = "pick" if home else "error" if ss.get("error") else "result" if ready else "verify"
    value = privacy_bridge.capture(nonce=ss.upload_nonce, phase=phase, doc=doc)
    if home and value is not None:
        receive_upload(value)
if home:
    practice_menu()
else:
    sample = ss.get("sample")
    if ss.get("error"):
        st.error(ss.error)
    else:
        if ready:
            result(reading, stage, sample)
        else:
            if sample:
                st.caption("연습용 고지서예요. 저장되지 않아요.")
            verify(reading, stage, sample)
    st.button("다시 시작하기" if ss.get("confirmed") else "돌아가서 다시 고르기",
              on_click=clear_document, key="reset", icon=":material/restart_alt:", width="stretch")
if home or (hh and not ss.get("sample") and ss.get("confirmed")):
    with st.expander("우리 집 기한 보기", icon=":material/event_note:", key=f"family-{bool(ss.get('saved_id'))}",
                     expanded=bool(ss.get("saved_id"))):
        family_list(conn, hh, today)
if home:
    st.html('<div class="ch-footer">전기요금, 도시가스요금, 건강보험료, 지방세와 과태료 고지서를 읽어요.<br>'
            '확인한 부분만 AWS Bedrock에 보내요. 사진은 챙김에 저장하지 않아요.</div>')
else:
    st.caption("챙김은 납부나 신청을 대신하지 않아요. 정확한 내용은 발급 기관에 확인하세요.")
