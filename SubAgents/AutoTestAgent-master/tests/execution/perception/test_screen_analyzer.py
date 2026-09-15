"""perception.screen_analyzer 黑屏预检测试。

通过 base64 适配层实测 blackscreen 检测器行为：纯黑/带状态栏黑屏判定命中；
白屏、丰富内容、大面积亮区、黑底文字页不命中；异常输入 fail-open。
"""

import base64
from io import BytesIO

from PIL import Image, ImageDraw

from AutoTest.execution.perception.screen_analyzer import is_full_black_screen

SCREEN_SIZE = (1080, 2400)


def _b64(img: Image.Image) -> str:
    buffered = BytesIO()
    img.save(buffered, format="PNG")
    return base64.b64encode(buffered.getvalue()).decode("utf-8")


def _solid(color: tuple[int, int, int]) -> Image.Image:
    return Image.new("RGB", SCREEN_SIZE, color=color)


def _paint_status_bar(img: Image.Image) -> None:
    """顶部画少量亮色小块，模拟状态栏时间/信号/电量图标。"""
    draw = ImageDraw.Draw(img)
    for x0 in (40, 300, 600, 900):
        draw.rectangle([x0, 20, x0 + 39, 59], fill=(255, 255, 255))


def _paint_text_lines(img: Image.Image) -> None:
    """画 12 行灰色文字块（黑底可读文字页，如错误提示，不算黑屏）。"""
    draw = ImageDraw.Draw(img)
    for line in range(12):
        y0 = 300 + line * 120
        for i in range(20):
            x0 = 64 + i * 32
            draw.rectangle([x0, y0, x0 + 15, y0 + 47], fill=(80, 80, 80))


def test_pure_black_screen():
    assert is_full_black_screen(_b64(_solid((0, 0, 0)))) is True


def test_black_with_status_bar():
    img = _solid((0, 0, 0))
    _paint_status_bar(img)
    assert is_full_black_screen(_b64(img)) is True


def test_black_page_with_text_lines():
    img = _solid((0, 0, 0))
    _paint_text_lines(img)
    assert is_full_black_screen(_b64(img)) is False


def test_white_screen():
    assert is_full_black_screen(_b64(_solid((255, 255, 255)))) is False


def test_colorful_content():
    img = Image.new("RGB", SCREEN_SIZE)
    draw = ImageDraw.Draw(img)
    for y in range(0, SCREEN_SIZE[1], 60):
        for x in range(0, SCREEN_SIZE[0], 60):
            draw.rectangle([x, y, x + 59, y + 59], fill=((x * 255) // 1080, (y * 255) // 2400, 128))
    assert is_full_black_screen(_b64(img)) is False


def test_black_with_large_bright_area():
    # 底部 15% 亮区（如加载动画）：黑像素占比 ~85% < 90% 阈值，非黑屏
    img = _solid((0, 0, 0))
    draw = ImageDraw.Draw(img)
    draw.rectangle([0, 2040, 1079, 2399], fill=(200, 200, 200))
    assert is_full_black_screen(_b64(img)) is False


def test_jpeg_black_screen():
    # 真实截图经 PIL 转 JPEG，与 PNG 同判定
    buffered = BytesIO()
    _solid((0, 0, 0)).save(buffered, format="JPEG")
    b64 = base64.b64encode(buffered.getvalue()).decode("utf-8")
    assert is_full_black_screen(b64) is True


def test_invalid_base64_returns_false():
    assert is_full_black_screen("not-a-valid-base64!!!") is False


def test_empty_and_none_return_false():
    assert is_full_black_screen("") is False
    assert is_full_black_screen(None) is False
