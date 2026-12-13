"""표와 선을 그린 합성 사진으로 조명 보정의 범위와 좌표 보존을 확인한다."""
import io

import numpy as np
import pytest
from PIL import Image, ImageDraw, ImageFilter

from photo_readability import enhance_photo


def png(image):
    data = io.BytesIO()
    image.save(data, "PNG")
    return data.getvalue()


def page(start, end):
    pixels = np.tile(np.linspace(start, end, 640, dtype=np.uint8), (480, 1))
    image = Image.fromarray(pixels).convert("RGB")
    draw = ImageDraw.Draw(image)
    for y in range(40, 440, 40):
        draw.line((20, y, 619, y), fill="black", width=2)
    for x in (65, 310, 575):
        draw.rectangle((x - 4, 120, x + 4, 350), fill="black")
    return image


@pytest.mark.parametrize("start,end", [(255, 255), (245, 230), (120, 120)])
def test_even_lighting_preserves_bytes(start, end):
    original = png(page(start, end))
    assert enhance_photo(original) == original


def test_shaded_page_preserves_lines_and_reduces_gradient():
    original = page(225, 80).filter(ImageFilter.GaussianBlur(1.3))
    before = np.asarray(original.convert("L"), dtype=float)
    with Image.open(io.BytesIO(enhance_photo(png(original)))) as result:
        assert result.size == original.size and result.mode == "RGB" and result.format == "PNG"
        after = np.asarray(result.convert("L"), dtype=float)
    assert abs(after[60, 90] - after[60, 550]) < abs(before[60, 90] - before[60, 550]) / 2
    assert after[220, 550] - after[220, 575] > before[220, 550] - before[220, 575]
    for center in (65, 310, 575):
        region = after[220, center - 12:center + 13]
        assert abs(np.argmin(region) - 12) <= 2
