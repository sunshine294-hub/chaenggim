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
from family import family_list, save_choice
from notice_server import (DOC_TYPES, LAW, STAGE_LABELS, add_months, connect, household_exists,
                           penalty_added)

# 고지서에 인쇄된 번호와 별도로 관리하는 기관 출처 (2026-12-13 확인).
CONTACTS = {
    "electricity": ("한국전력공사 고객센터 123", "https://www.kepco.co.kr/home/customer/csinformation/conts.do"),
    "health_insurance": ("국민건강보험공단 1577-1000", "https://www.nhis.or.kr/english/wbheaa02000m01.do"),
    "local_tax": ("위택스 지방세 상담", "https://chatbot.wetax.go.kr/"),
}

st.set_page_config(page_title="챙김 — 고지서를 쉬운 말로", page_icon="📮", layout="centered")
st.html("""
<style>
.stMainBlockContainer {padding-top:2rem; max-width:52rem}
.stMain button, .stMain [data-testid="stCheckbox"] label {min-height:3rem}
.stMain button p, .stMain [data-testid="stCheckbox"] p {font-size:1.09rem}
.stMain p {line-height:1.65}
.ch-line {color:#163e36;font-size:1.31rem;line-height:1.55;word-break:keep-all;overflow-wrap:anywhere}
.ch-next {border-left:.35rem solid #186750; background:#eef6ef;border-radius:7px;
  padding:1.15rem;color:#163e36;line-height:1.55;font-size:1.23rem;word-break:keep-all}
.ch-next strong {display:block;font-size:1.48rem;margin-bottom:.5rem}
.ch-date {background:#fff2ce;color:#493515;padding:.75rem;border-radius:8px;font-weight:700;font-size:1.2rem}
</style>
""")
ss = st.session_state
today = dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).date()
conn = connect()
token = st.query_params.get("h")
hh = token if household_exists(conn, token) else None
ss.setdefault("serial", 0)
ss.setdefault("quota_id", secrets.token_urlsafe(16))


def clear_document():
    for key in list(ss):
        if key in {"reading", "sample", "confirmed", "saved_id", "more", "include_amount",
                   "error", "checked", "date-personal", "practice", "preview"} or key.startswith("cond-"):
            del ss[key]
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
                ss.reading = pipeline.read_notice(png)
                ss.preview = png
            except Exception as exc:
                ss.error = pipeline.read_error_message(exc)


def open_document():
    st.subheader("고지서 사진을 골라 주세요")
    st.caption("전기·도시가스 요금, 건강보험료, 지방세, 과태료를 읽어요. 정확한 내용은 발급 기관에 확인하세요.")
    st.info("사진은 AI 판독을 위해 AWS Bedrock으로 전송돼요. 이름, 주소, 주민번호, 계좌 등은 올리기 전에 가려 주세요. 사진은 챙김 DB에 저장하지 않아요.")
    uploaded = st.file_uploader("사진 선택 또는 촬영 · 최대 5MB", type=["png", "jpg", "jpeg", "webp"],
                                key=f"upload-{ss.serial}")
    if uploaded is not None:
        ss.to_top = True
        raw = uploaded.getvalue()
        sample = examples.DIGESTS.get(hashlib.sha256(raw).hexdigest())
        if sample:
            ss.sample, ss.reading = sample, examples.example_reading(sample)
        else:
            read_upload(raw)
        st.rerun()
    with st.expander("사진 없이 가상 고지서로 연습하기", expanded=not hh):
        st.caption("미리 준비한 내용으로 연습해요. AI 판독, 가족 저장, 달력 등록은 실행하지 않아요.")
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


def assistance(info, text, doc, stage="unknown", amount=None, due=None):
    try:
        parts = mobile_voice.clips_for(info, doc, stage, amount, due)
    except (KeyError, ValueError):
        # 숫자를 정확히 표현할 수 없을 때 잘못된 음원을 재생하지 않는다.
        parts = None
    st.iframe(guidance.speech_html(text, parts=parts), height=164, alt="한국어로 안내 듣기")
    with st.expander("기관에 전화할 때 이렇게 물어보세요"):
        large("“" + info["question"] + "”")
        st.caption("발급 기관의 공식 홈페이지에서 대표번호를 확인하세요. 고지서에 적힌 번호의 진위는 확인하지 못해요.")
        if doc in CONTACTS and not ss.get("sample"):
            label, url = CONTACTS[doc]
            st.markdown(f"기관 안내 · [{label}]({url})")
        st.iframe(guidance.speech_html(info["question"], parts=[info["question"]]),
                  height=164, alt="전화 질문 듣기")
    with st.expander("가족에게 문구만 보내 도움 요청하기"):
        st.caption("문구를 복사해 직접 보내세요. 금액, 가족 상황, 우리 집 주소는 들어가지 않아요.")
        st.code(info["family"], language=None, wrap_lines=True)


def verify(r, stage, sample):
    st.subheader("사진과 맞는지 확인해 주세요")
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
        assistance(info, info["headline"] + " " + info["action"], v["doc_type"])
        return
    with st.container(border=True):
        large(str(r.fields.get("title") or DOC_TYPES[v["doc_type"]]))
        large(f"고지서에 적힌 금액  {v['amount']:,}원")
        st.html(f'<div class="ch-date">{STAGE_LABELS[stage]} · {html.escape(v["due_date"])}</div>')
        if not sample:
            st.text("문서에 적힌 문의 번호 (진위 미확인)  " + (v["phone"] or "읽지 못했어요"))
        st.write(info["lesson"])
    if sample:
        for label, image in examples.lesson_rows(sample):
            st.image(image, caption=label, width="stretch")
        with st.expander("예시 고지서 전체 보기"):
            st.image(str(examples.ROOT / sample))
    else:
        # 확인 전까지 세션 메모리에만 둔다. 공개 미디어 URL 또는 파일을 만들지 않는다.
        with st.expander("내 사진과 대조하기", expanded=True):
            file = ss.get("preview")
            if file is not None:
                data = base64.b64encode(file).decode("ascii")
                st.html(f'<img alt="내가 올린 고지서" style="width:100%" src="data:image/png;base64,{data}">')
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
    st.subheader("감면이나 분할납부 알아보기")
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


def result(r, stage, sample):
    v = r.values
    doc = v["doc_type"]
    left = (dt.date.fromisoformat(v["due_date"]) - today).days
    info = guidance.guide(doc, stage, left)
    when = "오늘까지" if left == 0 else f"{abs(left)}일 " + ("지남" if left < 0 else "남음")
    st.subheader("오늘 할 일")
    st.html(f'<div class="ch-next"><strong>{html.escape(info["headline"])}</strong>{html.escape(info["action"])}</div>')
    summary = f"{DOC_TYPES[doc]} · 고지서 금액 {v['amount']:,}원 · {STAGE_LABELS[stage]} {v['due_date']} · {when}"
    large(summary)
    if not sample and v["phone"]:
        st.text("문서에 적힌 문의 번호 (진위 미확인)  " + v["phone"])
    details(r, sample, stage)
    assistance(info, summary + ". " + info["headline"] + " " + info["action"],
               doc, stage, v["amount"], v["due_date"])
    with st.expander("감면·분할납부가 가능한지 확인하기", key=f"options-{ss.serial}"):
        benefits(v, stage)
    st.subheader("다음에 챙길 일")
    if sample:
        step = st.selectbox("신청 기록 연습", ["신청 예정", "신청함", "적용 확인", "다시 확인 필요"], key="practice")
        if step in ("신청함", "다시 확인 필요"):
            st.info("다음 청구서에서 할인 항목을 찾거나 기관에 처리 결과를 물어보세요.")
        st.caption("연습 내용은 저장하지 않아요. 실제 사진에서는 달력에 넣거나 가족과 기한을 공유할 수 있어요.")
    else:
        save_choice(conn, hh, r, stage, today)


st.title("📮 챙김")
anchor = st.empty()
if ss.pop("to_top", False):
    # 이전 단계 버튼의 스크롤 위치에 머물러 핵심 안내를 놓치지 않도록 한다.
    anchor.html("""<script>requestAnimationFrame(() => {
        document.querySelector('main h1')?.scrollIntoView({block:'start', behavior:'instant'});
    });</script>""", unsafe_allow_javascript=True)
if not ss.get("reading"):
    st.write("고지서가 무슨 뜻인지, 언제까지 무엇을 하면 되는지 살펴보세요.")
if token and hh is None:
    st.warning("우리 집 주소를 확인하지 못했어요. 기존 목록을 찾으려면 저장한 주소를 확인하세요.")
if not ss.get("reading") and not ss.get("error"):
    open_document()
else:
    sample = ss.get("sample")
    if sample:
        st.caption("가상 고지서로 연습 중이에요. 실제 목록에는 저장되지 않아요.")
    if ss.get("error"):
        st.error(ss.error)
    else:
        reading = ss.reading
        stage = pipeline.stage_of(reading)
        if ss.get("confirmed") and stage != "unknown" and reading.ok and reading.supported:
            result(reading, stage, sample)
        else:
            verify(reading, stage, sample)
    st.button("이 화면 지우고 다시 시작하기", on_click=clear_document, key="reset", width="stretch")
if not ss.get("sample"):
    family_list(conn, hh, today)
st.caption("챙김은 납부하거나 신청서를 제출하지 않아요. 법률 자문이나 납부 확인서로 사용할 수 없어요.")
