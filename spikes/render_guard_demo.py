"""eval/guard-demo.json → docs/screens/05-guard.png (README용 숫자 차단 장면). Windows 맑은 고딕 사용."""
import json
import textwrap
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
F = "C:/Windows/Fonts/malgun.ttf"
FB = "C:/Windows/Fonts/malgunbd.ttf"
W = 1200


def font(size, bold=False):
    return ImageFont.truetype(FB if bold else F, size)


def wrap(text, width=52):
    out = []
    for line in text.splitlines() or [""]:
        out += textwrap.wrap(line, width) or [""]
    return out


def main():
    d = json.loads((ROOT / "eval" / "guard-demo-fine-01.json").read_text(encoding="utf-8"))
    v = d["values"]
    blocks = []  # (title, color, lines)
    blocks.append(("고지서 (가상 샘플)", "#334e68", [f"과태료 {v['amount']:,}원 · 의견제출 기한 {v['due_date']}"]))
    blocks.append(("가족이 덧붙인 말 (실제로는 고지서에 없음)", "#8d2b0b", wrap(d["request"])))
    blocks.append((f"① 실제 실행: Claude 답 → 통과 (훅 차단 {d['blocks']}번)", "#2f855a",
                   sum((wrap(x) for x in d["final_lines"]), [])))
    r = d["replay"]
    blocks.append(("② 실수 재현: 같은 답에 '하루마다 5,000원'을 넣으면 → Stop 훅이 막음", "#c53030",
                   sum((wrap(x) for x in r["answer"].splitlines()), []) + [""] + wrap("막은 이유: " + r["blocked_reason"])))
    lh, pad = 34, 24
    h = 120 + sum(60 + lh * len(ls) + pad for _, _, ls in blocks)
    img = Image.new("RGB", (W, h), "white")
    g = ImageDraw.Draw(img)
    g.text((40, 36), "챙김 숫자 검사 훅: 근거 없는 숫자는 내보내지 않는다", font=font(34, True), fill="#102a43")
    y = 110
    for title, color, lines in blocks:
        bh = 50 + lh * len(lines) + 10
        g.rounded_rectangle([30, y, W - 30, y + bh], 14, outline=color, width=3)
        g.text((50, y + 12), title, font=font(26, True), fill=color)
        for j, ln in enumerate(lines):
            g.text((50, y + 52 + j * lh), ln, font=font(23), fill="#1f2933")
        y += bh + pad
    out = ROOT / "docs" / "screens" / "05-guard.png"
    img.save(out)
    print("wrote", out, img.size)


if __name__ == "__main__":
    main()
