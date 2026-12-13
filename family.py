"""가구별 기한, 가족에게 공개할 항목과 사용자가 확인한 신청 진행 상황."""
from __future__ import annotations

import datetime as dt

import streamlit as st

import pipeline
from notice_server import (DOC_TYPES, PROGRESS_LABELS, STAGE_LABELS, add_deadline, create_household,
                           list_deadlines, set_completed, set_progress)


def calendar_buttons(doc: str, stage: str, due: str, today: dt.date, key: str):
    kind = DOC_TYPES.get(doc, "고지서")
    if stage != "unknown" and due >= today.isoformat():
        st.download_button(f"{STAGE_LABELS[stage]} 달력에 넣기",
                           pipeline.make_ics(kind, due, 0, stage=stage, hide_amount=True),
                           file_name=f"chaenggim-{due}.ics", mime="text/calendar", key=f"due-{key}")
        st.caption("달력 앱에서 파일을 열어 주세요. 금액과 전화번호는 넣지 않아요. 알림은 달력 설정에 따라 달라져요.")
    date = st.date_input("신청 결과나 다음 고지서를 다시 확인할 날", value=None, min_value=today,
                         key=f"date-{key}", format="YYYY-MM-DD")
    if date:
        st.download_button("확인할 날을 달력에 넣기",
                           pipeline.make_ics(kind, date.isoformat(), 0, stage=stage,
                                             hide_amount=True, follow_up=True),
                           file_name=f"check-{date}.ics", mime="text/calendar", key=f"follow-{key}")


def save_choice(conn, hh, reading, stage, today):
    v = reading.values
    with st.expander("내 달력에만 기한이나 확인할 날 넣기"):
        calendar_buttons(v["doc_type"], stage, v["due_date"], today, "personal")
    if st.session_state.get("saved_id"):
        st.success("우리 집 목록에 저장했어요. 아래에서 진행 상황을 바꿀 수 있어요.")
        return
    with st.expander("우리 집 목록에 따로 저장하기"):
        st.warning("저장하면 이 집의 주소를 아는 누구나 목록 전체를 보고 처리 상태를 바꿀 수 있어요.")
        share = st.checkbox("금액도 함께 저장할게요", key="include_amount")
        summary = f"{DOC_TYPES[v['doc_type']]} · {STAGE_LABELS[stage]} · {v['due_date']}"
        st.write("공개할 내용  " + summary + (f" · {v['amount']:,}원" if share else " · 금액 숨김"))
        st.caption("사진, 문의 번호, 가족 상황은 목록에 남기지 않아요. 신청 진행 상황은 아래 목록에서 따로 기록할 수 있어요.")
        if st.button("우리 집 목록에 저장", key="save", type="primary"):
            if hh is None:
                hh = create_household(conn)
                st.query_params["h"] = hh
                st.session_state["context_hh"] = hh
            st.session_state.saved_id = add_deadline(
                conn, hh, v["doc_type"], DOC_TYPES[v["doc_type"]], v["amount"], v["due_date"],
                stage=stage, share_amount=share)
            st.rerun()


def progress_editor(conn, hh, row, today):
    rid = row["id"]
    with st.expander("신청 진행 상황과 다음 확인일", key=f"progress-{rid}"):
        st.caption("직접 확인한 내용만 가족에게 기록하세요. 신청과 기한 처리는 따로 관리돼요.")
        if row["doc_type"] in {"electricity", "gas"}:
            st.write("다음 청구서에서 할인 항목과 금액을 찾아보세요. 표시가 없으면 적용 시점을 문의하세요.")
        else:
            st.write("기관의 답변에서 신청 결과와 새 기한이 있는지 확인하세요.")
        choices = list(PROGRESS_LABELS)
        state = st.selectbox("진행 상황", choices, index=choices.index(row["progress"]),
                             format_func=PROGRESS_LABELS.get, key=f"prog-{rid}")
        saving = None
        if state == "confirmed" and row["share_amount"]:
            saving = st.number_input("실제 반영된 할인액 (원, 선택)", min_value=0, max_value=10_000_000_000,
                                     value=row["verified_saving"], step=1, key=f"amount-{rid}")
            st.caption("예상액은 제외하고 고지서에서 확인한 금액만 입력하세요. 가족에게도 표시돼요.")
        elif row["verified_saving"] is not None:
            st.warning("진행 상황을 바꾸면 이전에 입력한 할인액도 지워져요.")
        if st.button("진행 상황 저장", key=f"record-{rid}"):
            if set_progress(conn, hh, rid, state, saving):
                st.rerun()
            st.error("목록을 다시 열어 저장할 항목을 확인해 주세요.")
        calendar_buttons(row["doc_type"], row["stage"], row["due_date"], today, str(rid))


def family_list(conn, hh, today):
    st.divider()
    st.subheader("우리 집 기한과 신청 내역")
    if not hh:
        st.caption("아직 이 화면에서 가족과 공유한 기한이 없어요. 기존 목록은 저장해 둔 우리 집 주소로 열어 주세요.")
        return
    st.caption("다시 보려면 이 주소를 즐겨찾기하세요. 주소를 아는 누구나 목록을 보고 상태를 바꿀 수 있어요.")
    rows = list_deadlines(conn, hh, today)
    if not rows:
        st.caption("저장된 기한이 없어요.")
        return
    savings = [r["verified_saving"] for r in rows if r["verified_saving"] is not None]
    waiting = sum(r["progress"] in ("applied", "recheck") for r in rows)
    st.write(f"신청 결과 확인이 필요한 건 {waiting}건")
    if savings:
        st.write(f"가족이 직접 확인해 입력한 할인액 합계  **{sum(savings):,}원** · {len(savings)}건")
    for row in rows:
        rid, stage, done = row["id"], row["stage"], row["completed"]
        with st.container(border=True):
            st.text(row["title"])
            amount = "금액 숨김" if row["amount"] is None else f"{row['amount']:,}원"
            st.write(f"**{STAGE_LABELS[stage]}** · {row['due_date']} · {amount}")
            left = row["days_left"]
            if done:
                label = "납부 완료" if row["status"] == "paid" else (
                    "의견 제출 완료" if stage == "opinion" else "처리 완료")
                st.success(label + " · 가족이 표시한 내역이에요.")
            else:
                when = "오늘까지" if left == 0 else (f"{left}일 남음" if left > 0 else f"{-left}일 지남")
                (st.warning if left <= 3 else st.write)(when)
            if row["progress"] != "none":
                note = PROGRESS_LABELS[row["progress"]]
                if row["verified_saving"] is not None:
                    note += f" · 확인한 할인액 {row['verified_saving']:,}원"
                st.write("신청 상태  **" + note + "**")
            label = {"opinion": "의견을 제출했어요", "payment": "납부했어요", "unknown": "처리했어요"}[stage]
            if st.button("완료 표시 취소" if done else label, key=f"done-{rid}"):
                if set_completed(conn, hh, rid, not done):
                    st.rerun()
            progress_editor(conn, hh, row, today)
