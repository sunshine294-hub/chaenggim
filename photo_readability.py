"""정규화한 문서 사진의 조명이 고르지 않을 때만 밝기와 가장자리를 보정한다."""
from __future__ import annotations

import io

import numpy as np
from PIL import Image, ImageFilter


def enhance_photo(png: bytes) -> bytes:
    """원본 픽셀의 위치와 크기는 그대로 두며, 균일한 사진은 재인코딩하지 않는다."""
    with Image.open(io.BytesIO(png)) as source:
        w, h = source.size
        if min(w, h) < 128:
            return png
        image = source.convert("RGB")

    # 각 구역에서 잉크보다 밝은 종이 쪽을 추정한다. 축소는 조명 추정에만 쓴다.
    nx, ny = min(36, max(8, w // 40)), min(36, max(8, h // 40))
    thumb = image.convert("L").resize((nx * 12, ny * 12), Image.Resampling.BOX)
    tiles = np.asarray(thumb).reshape(ny, 12, nx, 12)
    background = np.percentile(tiles, 85, axis=(1, 3))
    # 테두리의 책상이나 스캔 여백만으로 보정이 켜지지 않게 내부 밝기를 비교한다.
    x, y = max(1, nx // 6), max(1, ny // 6)
    low, high = np.percentile(background[y:-y, x:-x], (10, 90))
    if high < 110 or high - low < 44:
        return png

    light = Image.fromarray(background.astype(np.uint8)).filter(ImageFilter.GaussianBlur(0.85))
    # 같은 배율을 세 채널에 적용하고, 어두운 구역의 압축 잡음 증폭을 제한한다.
    gain = np.asarray(light.resize((w, h), Image.Resampling.BILINEAR), dtype=np.float32)
    np.maximum(gain, 1, out=gain)
    np.divide(232, gain, out=gain)
    np.clip(gain, 1, 2.6, out=gain)
    rgb = np.asarray(image, dtype=np.float32)
    rgb *= gain[:, :, None]
    np.clip(rgb, 0, 255, out=rgb)
    corrected = Image.fromarray(rgb.astype(np.uint8))
    corrected = corrected.filter(ImageFilter.UnsharpMask(radius=1.6, percent=85, threshold=5))
    out = io.BytesIO()
    corrected.save(out, format="PNG")
    return out.getvalue()
