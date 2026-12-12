"""가상 고지서를 '휴대폰으로 찍은 사진'처럼 바꾼다 (판독 견고성 평가용, 실제 개인 고지서를 쓰지 않기 위해).

수준:
- normal: 식탁 위에 놓고 찍은 평범한 사진 — 약간 기울어짐(원근), 3도 안쪽 회전, 한쪽이 어두운 조명,
          가벼운 흔들림, 센서 잡음, JPEG 압축(품질 70)
- hard:   나쁜 조건 — 더 기울어짐, 6도 회전, 손 그림자, 더 흔들림, 어두움, 잡음, JPEG 품질 45
같은 seed면 같은 결과가 나온다.
"""
from __future__ import annotations

import io
import random

import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter

LEVELS = {
    "normal": dict(tilt=0.05, rot=3, light=0.35, shadow=False, blur=0.8, dark=0.95, noise=6, quality=70),
    "hard": dict(tilt=0.10, rot=6, light=0.55, shadow=True, blur=1.6, dark=0.80, noise=12, quality=45),
}


def _perspective_coeffs(src, dst):
    """dst 사각형 → src 사각형 변환 계수 (PIL Image.transform PERSPECTIVE용)."""
    a = []
    for (x, y), (u, v) in zip(dst, src):
        a.append([x, y, 1, 0, 0, 0, -u * x, -u * y])
        a.append([0, 0, 0, x, y, 1, -v * x, -v * y])
    b = np.array(src).reshape(8)
    return np.linalg.solve(np.array(a, dtype=float), b).tolist()


def phone_photo(png: bytes, level: str = "normal", seed: int = 0) -> bytes:
    p = LEVELS[level]
    rnd = random.Random(seed)
    doc = Image.open(io.BytesIO(png)).convert("RGB")
    w, h = doc.size
    # 1) 식탁(배경) 위에 문서를 놓고 원근 왜곡
    W, H = int(w * 1.25), int(h * 1.2)
    table = Image.new("RGB", (W, H), (rnd.randint(110, 150), rnd.randint(85, 115), rnd.randint(60, 90)))
    ox, oy = (W - w) // 2, (H - h) // 2
    t = p["tilt"]
    j = lambda s: rnd.uniform(0, t) * s  # noqa: E731
    dst = [(ox + j(w), oy + j(h)), (ox + w - j(w), oy + j(h) * 0.5),
           (ox + w - j(w) * 0.5, oy + h - j(h)), (ox + j(w) * 0.5, oy + h - j(h) * 0.5)]
    src = [(0, 0), (w, 0), (w, h), (0, h)]
    mask = Image.new("L", (W, H), 0)
    ImageDraw.Draw(mask).polygon(dst, fill=255)
    warped = doc.transform((W, H), Image.Transform.PERSPECTIVE, _perspective_coeffs(src, dst), Image.Resampling.BICUBIC)
    table.paste(warped, (0, 0), mask)
    img = table.rotate(rnd.uniform(-p["rot"], p["rot"]), resample=Image.Resampling.BICUBIC, expand=False,
                       fillcolor=table.getpixel((5, 5)))
    # 2) 한쪽이 어두운 조명 + (hard) 손 그림자
    arr = np.asarray(img).astype(np.float32)
    gx = np.linspace(1.0, 1.0 - p["light"], W)[None, :, None]
    if rnd.random() < 0.5:
        gx = gx[:, ::-1]
    arr *= gx * p["dark"]
    if p["shadow"]:
        sh = Image.new("L", (W, H), 0)
        cx, cy = rnd.uniform(0.6, 0.9) * W, rnd.uniform(0.6, 0.9) * H
        ImageDraw.Draw(sh).ellipse([cx - W * 0.35, cy - H * 0.25, cx + W * 0.35, cy + H * 0.25], fill=110)
        sh = np.asarray(sh.filter(ImageFilter.GaussianBlur(60))).astype(np.float32)[..., None] / 255
        arr *= 1 - sh
    # 3) 센서 잡음
    arr += np.random.default_rng(seed).normal(0, p["noise"], arr.shape)
    img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))
    # 4) 흔들림·초점, 약간 흐린 대비
    img = img.filter(ImageFilter.GaussianBlur(p["blur"]))
    img = ImageEnhance.Contrast(img).enhance(0.9)
    # 5) 휴대폰 JPEG
    out = io.BytesIO()
    img.save(out, "JPEG", quality=p["quality"])
    return out.getvalue()


if __name__ == "__main__":
    import sys
    from pathlib import Path

    src, level = Path(sys.argv[1]), (sys.argv[2] if len(sys.argv) > 2 else "normal")
    dst = src.with_name(f"{src.stem}-photo-{level}.jpg")
    dst.write_bytes(phone_photo(src.read_bytes(), level))
    print("wrote", dst)
