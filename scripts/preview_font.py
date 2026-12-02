#!/usr/bin/env python3
"""把 PSF2 字体渲染成 PNG 与 SVG 预览。

模拟真实 Linux 控制台：CJK 字符占两格，第二格用 U+0020 的字形填充（通常是全空），
从而把「汉字右侧整格空白」如实画出来。PNG 便于快速肉眼检查，SVG 用 1px 的 rect
拼出每个亮像素，便于文本审阅与 diff。
"""

import sys
import unicodedata
from pathlib import Path

from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent))
from font_metrics import glyph_for_codepoint, ink_bbox, read_psf2  # noqa: E402


PREVIEW_LINES = (
    # 预览用字需在表音映射后仍是自身，否则图上看到的与标注不符
    ("纯汉字", "山水日月天人和"),
    ("中英混排", "Font 山水 12px Test 42"),
    ("框线表格", "┼────┼────┼"),
    ("", "│山水│Text│"),
    ("", "┼────┼────┼"),
)

BACKGROUND = (0, 0, 0)
FOREGROUND = (230, 230, 230)
PNG_SCALE = 3
MARGIN = 8
BLANK_CODEPOINT = 0x20


def char_cells(character):
    """终端里该字符占用的格数。"""
    return 2 if unicodedata.east_asian_width(character) in ("W", "F") else 1


def grid_for(font, codepoint):
    glyph = glyph_for_codepoint(font, codepoint)
    if glyph is None:
        return None
    return glyph["grid"]


def draw_line(font, draw, text, origin_x, origin_y, scale):
    """把一行文本画到 PNG 上，返回行尾的 x 坐标。"""
    width = font["cell_width"]
    height = font["cell_height"]
    blank = grid_for(font, BLANK_CODEPOINT)
    cursor = origin_x
    for character in text:
        grid = grid_for(font, ord(character))
        for cell in range(char_cells(character)):
            current = grid if cell == 0 else blank
            if current is not None:
                for y in range(height):
                    for x in range(width):
                        if current[y][x]:
                            draw.rectangle(
                                [
                                    cursor + x * scale,
                                    origin_y + y * scale,
                                    cursor + (x + 1) * scale - 1,
                                    origin_y + (y + 1) * scale - 1,
                                ],
                                fill=FOREGROUND,
                            )
            cursor += width * scale
    return cursor


def preview_width(font):
    widest = max(sum(char_cells(ch) for ch in text) for _label, text in PREVIEW_LINES)
    return MARGIN * 2 + widest * font["cell_width"]


def verify_layout(font, image):
    """校验 PNG 每行都落在自己的带状区域内。

    行块内部按 PNG_SCALE 放大绘制，行距与左边距也必须同步放大；
    否则各行会挤在顶部互相重叠，而文件仍然「有墨」，只看像素总数发现不了。
    """
    scale = PNG_SCALE
    height = font["cell_height"]
    width_px, height_px = image.size
    # 画布是 RGB，逐像素取分量会得到元组；先转灰度再比阈值
    px = image.convert("L").load()

    def row_has_ink(top, bottom):
        return any(px[x, y] > 128 for y in range(top, bottom) for x in range(width_px))

    for row in range(len(PREVIEW_LINES)):
        top = (MARGIN + row * height) * scale
        bottom = top + height * scale
        if bottom > height_px:
            raise RuntimeError(f"第 {row + 1} 行的绘制区域越出画布")
        if not row_has_ink(top, bottom):
            raise RuntimeError(
                f"第 {row + 1} 行在 y={top}..{bottom - 1} 没有墨迹，行距可能未乘缩放系数"
            )


def render_png(font, out_path):
    width = font["cell_width"]
    height = font["cell_height"]
    image = Image.new(
        "RGB",
        (preview_width(font) * PNG_SCALE, (MARGIN * 2 + len(PREVIEW_LINES) * height) * PNG_SCALE),
        BACKGROUND,
    )
    draw = ImageDraw.Draw(image)
    margin = MARGIN * PNG_SCALE
    for row, (_label, text) in enumerate(PREVIEW_LINES):
        # 行块内部按 scale 放大，行距与左边距同样要放大，否则各行会重叠在顶部
        origin_y = (MARGIN + row * height) * PNG_SCALE
        draw_line(font, draw, text, margin, origin_y, PNG_SCALE)
    verify_layout(font, image)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    image.save(out_path)


def render_svg(font, out_path):
    width = font["cell_width"]
    height = font["cell_height"]
    image_width = preview_width(font)
    image_height = MARGIN * 2 + len(PREVIEW_LINES) * height
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{image_width}" '
        f'height="{image_height}" viewBox="0 0 {image_width} {image_height}">',
        f'<rect width="{image_width}" height="{image_height}" fill="#000000"/>',
    ]

    blank = grid_for(font, BLANK_CODEPOINT)
    for row, (label, text) in enumerate(PREVIEW_LINES):
        parts.append(f"  <!-- 第 {row + 1} 行（{label or '续行'}）：{text} -->")
        cursor = MARGIN
        origin_y = MARGIN + row * height
        for character in text:
            grid = grid_for(font, ord(character))
            for cell in range(char_cells(character)):
                current = grid if cell == 0 else blank
                if current is not None:
                    for y in range(height):
                        for x in range(width):
                            if current[y][x]:
                                parts.append(
                                    f'  <rect x="{cursor + x}" y="{origin_y + y}" '
                                    'width="1" height="1" fill="#e6e6e6"/>'
                                )
                cursor += width
    parts.append("</svg>")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(parts) + "\n", encoding="utf-8")


def ink_size(font, character):
    """返回某字符 ink 的（宽，高），缺失时返回（0，0）。"""
    glyph = glyph_for_codepoint(font, ord(character))
    if glyph is None:
        return 0, 0
    box = ink_bbox(glyph["grid"])
    if box is None:
        return 0, 0
    return box[2] - box[0] + 1, box[3] - box[1] + 1


def infer_variant(font):
    """按几何特征区分四种变体。

    12×12 里 square 会把半角横向放大（`a` 的 ink 宽约 10），legacy 保持 1:1（约 5）；
    12×24 里 tall 把汉字纵向放大（`啊` 的 ink 高约 22），legacy-wide 保持 11。
    """
    width, height = font["cell_width"], font["cell_height"]
    if width == 12 and height == 12:
        half_width, _ = ink_size(font, "a")
        return "square" if half_width >= 9 else "legacy"
    if width == 12 and height == 24:
        _, full_height = ink_size(font, "啊")
        return "tall" if full_height >= 20 else "legacy-wide"
    return f"{width}x{height}"


def main(argv):
    if len(argv) not in (1, 2):
        print(
            "用法：python3 scripts/preview_font.py <psf 文件> [输出 png 路径]",
            file=sys.stderr,
        )
        return 2

    psf_path = Path(argv[0])
    font = read_psf2(psf_path)
    variant = infer_variant(font)

    if len(argv) == 2:
        png_path = Path(argv[1])
    else:
        png_path = psf_path.parent / f"preview-{variant}.png"
    svg_path = png_path.with_suffix(".svg")

    render_png(font, png_path)
    render_svg(font, svg_path)
    print(f"变体 {variant}：已生成 {png_path} 与 {svg_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
