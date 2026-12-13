"""개인 달력과 선택한 항목만 담는 우리 집 기한 목록."""
from __future__ import annotations

import datetime as dt

import streamlit as st

import pipeline
from notice_server import (DOC_TYPES, PROGRESS_LABELS, STAGE_LABELS, add_deadline, create_household,
                           list_deadlines, set_completed, set_progress)


def _date_label(day: dt.date) -> str:
    return f"{day.year}년 {day.month}월 {day.day}일 ({'월화수목금토일'[day.weekday()]})"


def calendar_buttons(doc: str, stage: str, due: str, today: dt.date, key: str):
    kind = DOC_TYPES.get(doc, "고지서")
    deadline = dt.date.fromisoformat(due)
    if stage != "unknown" and deadline >= today:
        st.write(f"**{STAGE_LABELS[stage]}**  {_date_label(deadline)}")
        st.download_button("내 달력에 기한 넣기",
                           pipeline.make_ics(kind, due, 0, stage=stage, hide_amount=True),
                           file_name=f"chaenggim-{due}.ics", mime="text/calendar", key=f"due-{key}")
    elif stage == "unknown":
        st.write("어떤 기한인지 확인한 뒤, 다시 살펴볼 날을 정해 주세요.")
    else:
        st.write(f"{STAGE_LABELS[stage]}이 지났어요. 다시 살펴볼 날을 정할 수 있어요.")
    date = st.date_input("신청 결과나 다음 고지서를 확인할 날 (선택)", value=None, min_value=today,
                         key=f"date-{key}", format="YYYY-MM-DD")
    if date:
        st.download_button(f"{_date_label(date)} 확인 일정 받기",
                           pipeline.make_ics(kind, date.isoformat(), 0, stage=stage,
                                             hide_amount=True, follow_up=True),
                           file_name=f"check-{date}.ics", mime="text/calendar", key=f"follow-{key}")
    st.caption("받은 파일을 달력 앱에서 열어 주세요. 금액과 전화번호는 빠져요. 알림은 달력 설정에 따라 달라져요.")


def save_choice(conn, hh, reading, stage, today):
    v = reading.values
    calendar_buttons(v["doc_type"], stage, v["due_date"], today, "personal")
    if st.session_state.get("saved_id"):
        st.success("저장했어요. ‘우리 집 기한 보기’에서 진행 상황을 바꿀 수 있어요.")
        return
    with st.expander("우리 집 목록에도 저장하기 (선택)"):
        st.warning("이 페이지 주소를 아는 사람은 누구나 목록 전체를 보고 상태를 바꿀 수 있어요.")
        share = st.checkbox("금액도 함께 저장할게요", key="include_amount")
        amount = f"{v['amount']:,}원" if share else "금액 숨김"
        st.write(f"**{DOC_TYPES[v['doc_type']]}** · {amount}")
        st.write(f"{STAGE_LABELS[stage]} · {_date_label(dt.date.fromisoformat(v['due_date']))}")
        st.caption("사진, 문의 번호, 가족 상황은 목록에 남기지 않아요.")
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
        st.caption("직접 확인한 내용만 적어 주세요. 신청 상태와 기한 처리는 따로 관리해요.")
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
            st.caption("고지서에서 확인한 금액만 적어 주세요. 목록을 보는 사람에게도 보여요.")
        elif row["verified_saving"] is not None:
            st.warning("진행 상황을 바꾸면 이전에 입력한 할인액도 지워져요.")
        if st.button("진행 상황 저장", key=f"record-{rid}"):
            if set_progress(conn, hh, rid, state, saving):
                st.rerun()
            st.error("목록을 다시 열어 저장할 항목을 확인해 주세요.")
        calendar_buttons(row["doc_type"], row["stage"], row["due_date"], today, str(rid))


def family_list(conn, hh, today):
    if not hh:
        st.write("내 달력만 쓰셔도 돼요. 전에 저장한 목록은 그때 보관한 주소로 열어 주세요.")
        return
    rows = list_deadlines(conn, hh, today)
    if not rows:
        st.write("아직 저장한 기한이 없어요. 필요할 때 고지서에서 하나씩 추가해 보세요.")
        return
    st.caption("다시 보려면 이 페이지를 즐겨찾기하세요. 주소를 아는 누구나 목록을 보고 상태를 바꿀 수 있어요.")
    savings = [r["verified_saving"] for r in rows if r["verified_saving"] is not None]
    waiting = sum(r["progress"] in ("applied", "recheck") for r in rows)
    if waiting:
        st.write(f"신청 결과를 확인할 항목이 **{waiting}건** 있어요.")
    if savings:
        st.write(f"직접 확인해 적은 할인액 합계  **{sum(savings):,}원** · {len(savings)}건")
    for row in rows:
        rid, stage, done = row["id"], row["stage"], row["completed"]
        with st.container(border=True):
            st.text(row["title"])
            amount = "금액 숨김" if row["amount"] is None else f"{row['amount']:,}원"
            st.write(f"**{STAGE_LABELS[stage]}** · {_date_label(dt.date.fromisoformat(row['due_date']))}")
            st.write(amount)
            left = row["days_left"]
            if done:
                label = "납부 완료" if row["status"] == "paid" else (
                    "의견 제출 완료" if stage == "opinion" else "처리 완료")
                st.success(label + " · 목록에서 직접 표시한 내용이에요.")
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
