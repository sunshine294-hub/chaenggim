"""샘플 고지서 8장으로 판독·해설 정확도를 잰다 (실제 Bedrock 호출, 비용 발생).

사용: python eval_samples.py                 # 판독만 (깨끗한 이미지)
      python eval_samples.py --explain       # 해설까지 (숫자 검사 차단·포기 횟수 포함)
      python eval_samples.py --photo normal  # 휴대폰 사진처럼 바꿔서 판독 (photo_sim.py), hard도 가능
결과: eval/results.md (사진 모드는 eval/results-photo-<수준>.md)
"""
from __future__ import annotations

import datetime as dt
import sys
import tempfile
import time
from pathlib import Path

import pipeline
from canon import unsupported
from notice_server import connect, create_household

ROOT = Path(__file__).resolve().parent
EXPECTED = {
    "fine-01.png": {"doc_type": "fine", "amount": 40000, "due_date": "2026-12-30", "phone": "021234567"},
    "fine-02.png": {"doc_type": "fine", "amount": 40000, "due_date": "2026-12-26", "phone": "0312223333"},
    "local-01.png": {"doc_type": "local_tax", "amount": 253500, "due_date": "2026-12-31", "phone": "15880000"},
    "local-02.png": {"doc_type": "local_tax", "amount": 614400, "due_date": "2027-01-15", "phone": "027778888"},
    "health-01.png": {"doc_type": "health_insurance", "amount": 91710, "due_date": "2026-12-10", "phone": "15771000"},
    "elec-01.png": {"doc_type": "electricity", "amount": 48620, "due_date": "2026-12-25", "phone": "15887700"},
    "gas-01.png": {"doc_type": "gas", "amount": 67749, "due_date": "2026-12-31", "phone": "15440000"},
    "court-01.png": {"doc_type": "other"},  # 지원하지 않는 문서: 설명하지 않아야 한다
}
EXPECTED_STAGE = {"fine-01.png": "opinion", "court-01.png": "unknown"}


def main(explain: bool, photo: str | None = None) -> int:
    client = pipeline.bedrock_client()
    rows, correct, total = [], 0, 0
    db = str(Path(tempfile.mkdtemp()) / "eval.db")
    hh = create_household(connect(db))
    for name, exp in EXPECTED.items():
        t = time.time()
        raw = (ROOT / "samples" / name).read_bytes()
        if photo:
            from photo_sim import phone_photo
            raw = phone_photo(raw, photo, seed=sum(map(ord, name)))
        r = pipeline.read_notice(pipeline.normalize_image(raw), client)
        secs = time.time() - t
        checks = {k: r.values.get(k) == exp[k] for k in exp}
        stage = pipeline.stage_of(r)
        checks["stage"] = stage == EXPECTED_STAGE.get(name, "payment")
        correct += sum(checks.values())
        total += len(checks)
        refused_ok = (exp["doc_type"] == "other") == (not r.supported)
        row = {"name": name, "values": r.values, "stage": stage, "checks": checks, "mismatches": r.mismatches,
               "ok": r.ok, "refused_ok": refused_ok, "secs": secs}
        if explain and r.supported and r.ok:
            t = time.time()
            text, state = pipeline.explain(r, hh, db)
            raw = pipeline.clean_lines(text)
            lines = pipeline.complete_lines(raw, r)
            row.update(filled=4 - len(raw) if raw else 0)
            row.update(explain_secs=time.time() - t, blocks=state.blocks, gave_up=state.gave_up,
                       block_reasons=[why for _, why in state.attempts if why],
                       lines=lines, four_lines=len(lines) == 4,
                       residual=unsupported("\n".join(lines), state.sources) if lines else ["(대체 문구)"])
        rows.append(row)
        print(name, "OK" if all(checks.values()) and refused_ok else "FAIL", r.values, r.mismatches, flush=True)

    out = ROOT / "eval" / (f"results-photo-{photo}.md" if photo else "results.md")
    out.parent.mkdir(exist_ok=True)
    cond = f", 휴대폰 사진 조건 '{photo}' (photo_sim.py)" if photo else ""
    md = [f"# 샘플 평가 결과 ({dt.datetime.now():%Y-%m-%d %H:%M}, 모델 {pipeline.MODEL}{cond})", "",
          f"항목 정확도: **{correct}/{total}** (종류·금액·기한·전화·기한 종류, 법원 문서는 종류·기한 종류만)", "",
          "| 샘플 | 종류 | 금액 | 기한 | 전화 | 기한 종류 | 2회 판독 불일치 | 지원 판단 | 판독 초 |" + (" 해설 4줄 | 숫자 차단 | 포기 | 남은 미근거 숫자 |" if explain else ""),
          "|---|---|---|---|---|---|---|---|---|" + ("---|---|---|---|" if explain else "")]
    mark = lambda c: "—" if c is None else ("✅" if c else "❌")  # noqa: E731
    for r in rows:
        c = r["checks"]
        line = (f"| {r['name']} | {mark(c.get('doc_type'))} {r['values']['doc_type']} | {mark(c.get('amount'))} "
                f"{r['values']['amount']} | {mark(c.get('due_date'))} {r['values']['due_date']} | "
                f"{mark(c.get('phone'))} {r['values']['phone']} | {mark(c['stage'])} {r['stage']} | "
                f"{', '.join(r['mismatches']) or '없음'} | "
                f"{'✅' if r['refused_ok'] else '❌'} | {r['secs']:.1f} |")
        if explain:
            if "lines" in r:
                line += (f" {'✅' if r['four_lines'] else '❌'} | {r['blocks']} | {'예' if r['gave_up'] else '아니오'} | "
                         f"{', '.join(r['residual']) or '없음'} |")
            else:
                line += " — | — | — | — |"
        md.append(line)
    if explain:
        md += ["", "## 해설 원문", ""]
        for r in rows:
            if r.get("lines"):
                md += [f"**{r['name']}**", ""] + [f"- {l}" for l in r["lines"]] + [""]
                md += [f"> 훅이 막은 이유: {why}" for why in r.get("block_reasons", [])] + ([""] if r.get("block_reasons") else [])
    out.write_text("\n".join(md) + "\n", encoding="utf-8")
    print("\n".join(md[:3]))
    return 0 if correct == total and all(r["refused_ok"] and not r["mismatches"] for r in rows) else 1


if __name__ == "__main__":
    photo = sys.argv[sys.argv.index("--photo") + 1] if "--photo" in sys.argv else None
    sys.exit(main("--explain" in sys.argv, photo))
