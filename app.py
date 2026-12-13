"""챙김 — 부모님 고지서, 쉬운 말로. (Streamlit 화면)

실행: streamlit run app.py --server.address 127.0.0.1 --server.port 8501
사진은 메모리에서만 처리하고 저장하지 않는다. DB에는 확인된 금액·기한·전화·제목만 남는다.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import html
import os
from pathlib import Path

import streamlit as st

import pipeline
import reductions
from notice_server import (DOC_TYPES, add_deadline, connect, create_household, household_exists,
                           list_deadlines, mark_paid)

ROOT = Path(__file__).resolve().parent
# 종류별 예시(모두 지어낸 가상 문서, 문서에 "샘플" 표시). 법원 문서는 '설명하지 않는' 동작을 보여 주는 예시다.
EXAMPLES = [("과태료", "속도위반 사전통지서", "fine-01.png"), ("과태료", "주정차위반 고지서", "fine-02.png"),
            ("지방세", "자동차세", "local-01.png"), ("지방세", "재산세(주택)", "local-02.png"),
            ("건강보험료", "지역가입자", "health-01.png"), ("전기요금", "주택용", "elec-01.png"),
            ("도시가스요금", "가정용", "gas-01.png"), ("법원 문서", "지급명령 (설명 안 함)", "court-01.png")]

st.set_page_config(page_title="챙김 — 고지서를 쉬운 말로", page_icon="📮", layout="centered")
st.markdown("""
<style>
html, body, [class*="css"] { font-size: 20px; }
.big, .card p.big { font-size: 1.55rem !important; line-height: 1.6 !important; font-weight: 600; margin: .35rem 0 !important; }
.card { border: 2px solid #1f2933; border-radius: 12px; padding: 1rem 1.2rem; margin: .6rem 0; }
.field, .card div.field { font-size: 1.35rem !important; margin: .25rem 0; }
.muted { color: #52606d; font-size: 1rem; }
.badge { display:inline-block; padding: .1rem .6rem; border-radius: 999px; font-weight:700; }
.b-overdue { background:#b42318; color:#fff; } .b-today, .b-D-1 { background:#dc6803; color:#fff; }
.b-D-3 { background:#fdb022; } .b-D-7 { background:#fef0c7; } .b-paid { background:#d1fadf; }
</style>
""", unsafe_allow_html=True)


# 실행(rerun)마다 새 연결: Streamlit은 rerun을 다른 스레드에서 돌리므로 연결을 공유하면
# "SQLite objects created in a thread can only be used in that same thread" 오류가 난다.
conn = connect()


def household() -> str:
    token = st.query_params.get("h")
    if household_exists(conn, token):
        return token
    token = create_household(conn)
    st.query_params["h"] = token
    st.session_state["new_household"] = True
    return token


hh = household()
ip = (st.context.headers.get("X-Forwarded-For") or "").split(",")[0].strip() or None

st.title("📮 챙김")
st.markdown('<p class="big">부모님 고지서 사진을 올리면, 큰 글씨 쉬운 말로 알려 드려요.</p>', unsafe_allow_html=True)
st.caption("과태료·지방세(자동차세·재산세 등)·건강보험료·전기요금·도시가스요금 고지서를 읽습니다. 법률 자문이 아니며, "
           "정확한 내용은 고지서를 보낸 기관에 확인하세요.")
if st.session_state.pop("new_household", False):
    st.info("이 화면 주소가 우리 집 전용 주소예요. 즐겨찾기하거나 가족에게 보내 두면 저장한 기한을 같이 볼 수 있어요. "
            "주소를 아는 사람은 누구나 볼 수 있으니 주소는 가족끼리만 나눠 주세요.")


# --- 1. 사진 받기 ------------------------------------------------------------

st.subheader("1. 고지서 사진")
up = st.file_uploader("사진을 고르거나 찍어 올려 주세요 (5MB 이하)", type=["png", "jpg", "jpeg", "webp"])

picked_example = None
with st.expander("📂 고지서가 없으면 예시로 해 보기 (지어낸 가상 문서 8종)", expanded=up is None):
    for row_start in range(0, len(EXAMPLES), 4):
        cols = st.columns(4)
        for col, (kind, sub_name, fname) in zip(cols, EXAMPLES[row_start:row_start + 4]):
            col.image(str(ROOT / "samples" / fname), use_container_width=True)
            if col.button(f"{kind}\n{sub_name}", key=f"ex-{fname}", use_container_width=True):
                picked_example = fname

raw, label = None, None
if up is not None:
    raw, label = up.getvalue(), "upload"
elif picked_example:
    raw, label = (ROOT / "samples" / picked_example).read_bytes(), "sample"
    st.session_state["example_file"] = picked_example

if raw is not None:
    digest = hashlib.sha256(raw).hexdigest()
    if st.session_state.get("digest") != digest:
        st.session_state.update(digest=digest, reading=None, explained=None, saved_id=None, error=None)
        if label == "upload":
            st.session_state["example_file"] = None
        try:
            png = pipeline.normalize_image(raw)
        except pipeline.BadImage as e:
            st.session_state["error"] = str(e)
            png = None
        del raw  # 원본 바이트를 더 들고 있지 않는다
        if png is not None:
            if not pipeline.take_quota(conn, [f"hh:{hh}", f"ip:{ip}" if ip else ""]):
                st.session_state["error"] = "오늘 이용 횟수를 다 썼어요. 내일 다시 해 주세요."
            else:
                with pipeline.slot() as ok:
                    if not ok:
                        st.session_state["error"] = "지금 사람이 많아요. 잠시 뒤에 다시 해 주세요."
                    else:
                        with st.spinner("고지서를 두 번 읽고 맞춰 보는 중이에요… (10초쯤)"):
                            try:
                                st.session_state["reading"] = pipeline.read_notice(png)
                            except Exception as e:  # noqa: BLE001
                                st.session_state["error"] = pipeline.read_error_message(e)
            del png

if st.session_state.get("error"):
    st.error(st.session_state["error"])

r: pipeline.Reading | None = st.session_state.get("reading")
if r is not None and st.session_state.get("example_file"):
    st.image(str(ROOT / "samples" / st.session_state["example_file"]),
             caption="고른 예시 고지서 (지어낸 가상 문서)", width=360)

# --- 2. 읽은 내용 확인 -------------------------------------------------------

if r is not None:
    st.subheader("2. 읽은 내용이 사진과 같은지 봐 주세요")
    v, f = r.values, r.fields
    if not r.supported:
        st.warning("이 문서는 과태료·지방세·건강보험료·전기요금·도시가스요금 고지서가 아니라서 설명하지 않아요. "
                   "법원 문서나 다른 문서는 보낸 기관이나 법률구조공단(132)에 문의하세요.")
    elif r.mismatches:
        diff = ", ".join(pipeline.LABELS[k] for k in r.mismatches)
        st.warning(f"두 번 읽었는데 **{diff}** 이(가) 서로 달라요. 글씨가 잘 보이게 다시 찍어 주세요.")
        for k in r.mismatches:
            st.write(f"- {pipeline.LABELS[k]}: 첫 번째 `{v[k]}` / 두 번째 `{r.values_b[k]}`")
    elif not r.ok:
        st.warning("금액이나 기한을 찾지 못했어요. 고지서 전체가 나오게 다시 찍어 주세요.")
    else:
        kind = DOC_TYPES[v["doc_type"]]
        st.markdown(
            f'<div class="card"><div class="field">종류: <b>{kind}</b> — {html.escape(f.get("title") or "")}</div>'
            f'<div class="field">금액: <b>{v["amount"]:,}원</b></div>'
            f'<div class="field">{html.escape(f.get("deadline_kind") or "기한")}: <b>{v["due_date"]}</b></div>'
            f'<div class="field">문의: <b>{html.escape(f.get("phone") or "없음")}</b></div></div>',
            unsafe_allow_html=True)
        if st.session_state.get("saved_id") is None:
            c1, c2 = st.columns(2)
            if c1.button("✅ 사진과 같아요", type="primary", use_container_width=True):
                title = pipeline.doc_title(v["doc_type"], f.get("title"))
                st.session_state["saved_id"] = add_deadline(conn, hh, v["doc_type"], title, v["amount"],
                                                            v["due_date"], v["phone"])
                st.rerun()
            if c2.button("❌ 달라요 (다시 찍기)", use_container_width=True):
                st.session_state.update(reading=None, digest=None)
                st.rerun()

# --- 3. 쉬운 말 설명 ---------------------------------------------------------

if r is not None and st.session_state.get("saved_id") is not None:
    st.subheader("3. 쉬운 말로 하면")
    if st.session_state.get("explained") is None:
        with pipeline.slot() as ok:
            if not ok:
                st.error("지금 사람이 많아요. 잠시 뒤에 새로고침해 주세요.")
                st.stop()
            with st.spinner("법령을 찾아 쉬운 말로 바꾸는 중이에요… (20~40초)"):
                try:
                    text, state = pipeline.explain(r, hh)
                except Exception:  # noqa: BLE001
                    text, state = None, None
        lines = pipeline.complete_lines(pipeline.clean_lines(text), r)
        st.session_state["explained"] = {"lines": lines or pipeline.fallback_lines(r),
                                         "fallback": not lines,
                                         "blocks": getattr(state, "blocks", 0)}
    ex = st.session_state["explained"]
    st.markdown('<div class="card">' + "".join(f'<p class="big">{html.escape(l)}</p>' for l in ex["lines"])
                + "</div>", unsafe_allow_html=True)
    if ex["fallback"]:
        st.caption("설명에 고지서와 맞지 않는 숫자가 섞여 있어, 확인된 내용만 보여 드려요.")
    elif ex["blocks"]:
        st.caption(f"고지서에 없는 숫자를 {ex['blocks']}번 걸러 냈어요. 숫자는 고지서와 법령 계산으로만 보여 드려요.")
    v = r.values
    st.download_button("📅 휴대폰 달력에 기한 넣기 (7·3·1일 전 알림)",
                       pipeline.make_ics(DOC_TYPES[v["doc_type"]], v["due_date"], v["amount"], r.fields.get("phone")),
                       file_name=f"chaenggim-{v['due_date']}.ics", mime="text/calendar", use_container_width=True)
    st.success("우리 집 기한 목록에 저장했어요. 아래에서 볼 수 있어요.")

    # --- 4. 감면 판별 (규칙 표, 모델 없음) ---------------------------------
    st.subheader("4. 우리 집이 덜 낼 수 있는지 볼까요?")
    st.caption("해당하는 것을 모두 고르세요. 고른 내용은 저장하지 않아요.")
    keys = reductions.RELEVANT.get(v["doc_type"], [])
    picked = [k for k in keys if st.checkbox(reductions.CONDITIONS[k], key=f"cond-{k}")]
    if st.button("받을 수 있는 감면 확인하기", type="primary", use_container_width=True):
        items = reductions.check(v["doc_type"], picked, v["amount"])
        if not items:
            st.info("고른 상황으로는 이 고지서에서 받을 수 있는 감면·감경을 찾지 못했어요. 기한 안에 내는 것이 가장 덜 내는 방법이에요.")
        for it in items:
            amt = f'<p class="big">예상: {html.escape(it["amount"])}</p>' if it["amount"] else ""
            how = f'<div class="field">할 일: {html.escape(it["how"])}</div>' if it["how"] else ""
            if it.get("steps"):
                how += ('<div class="field"><b>신청 방법</b><ol>' + "".join(
                    f'<li><b>{html.escape(lbl)}</b>: {html.escape(txt)}</li>' for lbl, txt in it["steps"]) + "</ol></div>")
            st.markdown(f'<div class="card"><p class="big">{"ℹ️" if it["applies"] is None else ("✅" if it["applies"] else "⛔")} {html.escape(it["name"])}</p>'
                        f'<div class="field">{html.escape(it["why"])}</div>{amt}{how}'
                        f'<div class="muted">근거: {html.escape(it["law"])}</div></div>', unsafe_allow_html=True)
        if items:
            st.caption("'해당할 수 있다'는 판별이에요. 실제 적용은 신청과 기관 확인이 필요해요.")

# --- 5. 다가오는 기한 --------------------------------------------------------

st.divider()
st.subheader("🗓️ 우리 집 다가오는 기한")
rows = list_deadlines(conn, hh, dt.date.today())
if not rows:
    st.caption("아직 저장한 기한이 없어요.")
BADGE = {"overdue": "기한 지남", "today": "오늘까지", "D-1": "내일까지", "D-3": "3일 안", "D-7": "일주일 안"}
for row in rows:
    paid = row["status"] == "paid"
    alert = row["alert"]
    badge = ('<span class="badge b-paid">냈어요</span>' if paid else
             f'<span class="badge b-{alert}">{BADGE[alert]}</span>' if alert else "")
    left = row["days_left"]
    when = "오늘" if left == 0 else (f"{left}일 남음" if left > 0 else f"{-left}일 지남")
    c1, c2 = st.columns([4, 1])
    c1.markdown(f'<div class="field">{badge} <b>{html.escape(row["title"])}</b> {row["amount"]:,}원 · '
                f'{row["due_date"]} ({when})</div>', unsafe_allow_html=True)
    if not paid and c2.button("냈어요", key=f"paid-{row['id']}"):
        mark_paid(conn, hh, row["id"])
        st.rerun()

st.divider()
st.caption("챙김은 사진을 저장하지 않아요. 주민등록번호·계좌번호는 가린 뒤 처리하고, 저장하는 것은 종류·금액·기한·문의 전화뿐이에요. "
           "숫자는 고지서와 법령 계산식에서만 가져오고, 맞지 않는 숫자는 자동으로 걸러 냅니다. "
           "샘플 고지서는 지어낸 가상 문서예요.")
