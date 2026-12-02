#!/usr/bin/env python3
"""解析 PSF2 与 BDF 字体并打印可量化指标，不依赖图片。

输出的指标包括：单元宽高、字形数、Unicode 码位数；代表字的 ink bbox、填充率与四边
留白；全角与半角 ink 的尺寸及占单元比例；全角 ink 底行与半角基线行（降部底线）的
差值；相邻全角 ink 的水平间隙比；以及越界与贴边裁切检测。

两种格式的差别只在「一个全角字形实际占据多宽」：PSF2 是全局定宽，汉字占两格，
第二格由内核用 U+0020 填充；BDF 是真双宽，汉字自己就声明了 12 像素 advance。
"""

import struct
import sys
from pathlib import Path

from bdflib import reader


PSF2_MAGIC = b"\x72\xb5\x4a\x86"
PSF2_HEADER_SIZE = 32
UNICODE_TERMINATOR = 0xFF

REPRESENTATIVE_CHARS = ("啊", "中", "的", "国", "一", "A", "a", "g", "i", "0", "，", "。")
FULLWIDTH_SAMPLES = ("啊", "中", "的", "国", "一")
HALFWIDTH_SAMPLES = ("A", "a", "g", "i", "0", "m", "W")
BASELINE_DESCENDERS = ("g", "p", "q", "y")

# 源 BDF 的字体度量：FONT_ASCENT 10、FONT_DESCENT 2，合计 12 行。
DEFAULT_ASCENT = 10
DEFAULT_DESCENT = 2


def read_font(path):
    """按文件内容分派到 PSF2 或 BDF 解析器。"""
    target = Path(path)
    data = target.read_bytes()[:4]
    if data == PSF2_MAGIC:
        return read_psf2(target)
    return read_bdf(target)


def read_psf2(path):
    """读入 PSF2 文件，返回统一的字体字典。"""
    data = Path(path).read_bytes()
    if data[:4] != PSF2_MAGIC:
        raise ValueError(f"{path} 不是 PSF2 文件（magic 不匹配）。")
    if len(data) < PSF2_HEADER_SIZE:
        raise ValueError(f"{path} 头部长度不足 {PSF2_HEADER_SIZE} 字节。")

    # 内核 struct psf2_header 的字段顺序为 charsize、height、width，注意 height 在前。
    (
        version,
        header_size,
        flags,
        length,
        char_size,
        height,
        width,
    ) = struct.unpack("<7I", data[4:PSF2_HEADER_SIZE])
    if header_size != PSF2_HEADER_SIZE:
        raise ValueError(f"{path} 头部长度字段为 {header_size}，应为 {PSF2_HEADER_SIZE}。")

    bytes_per_row = (width + 7) // 8
    if char_size != bytes_per_row * height:
        raise ValueError(
            f"{path} 每字形字节数 {char_size} 与 {bytes_per_row}×{height} 不符。"
        )

    glyphs = []
    for index in range(length):
        start = header_size + index * char_size
        grid = []
        for row in range(height):
            offset = start + row * bytes_per_row
            row_bytes = data[offset : offset + bytes_per_row]
            grid.append(
                [
                    bool(row_bytes[column // 8] & (0x80 >> (column % 8)))
                    for column in range(width)
                ]
            )
        glyphs.append({"grid": grid, "advance": width})

    unicode_map = read_psf2_unicode(data, header_size + length * char_size, length)
    return {
        "path": Path(path),
        "kind": "psf2",
        "version": version,
        "flags": flags,
        "length": length,
        "cell_width": width,
        "cell_height": height,
        "dual_width": False,
        "glyphs": glyphs,
        "unicode": unicode_map,
        "codepoint_to_glyph": build_codepoint_index(unicode_map),
        "out_of_cell": 0,
    }


def read_psf2_unicode(data, start, length):
    """解出 PSF2 的 Unicode 目录：每个字形一串以 0xFF 终止的 UTF-8 码位。"""
    position = start
    unicode_map = {}
    for index in range(length):
        codepoints = []
        while data[position] != UNICODE_TERMINATOR:
            lead = data[position]
            if lead >= 0xF0:
                size = 4
            elif lead >= 0xE0:
                size = 3
            elif lead >= 0xC0:
                size = 2
            else:
                size = 1
            codepoints.append(ord(data[position : position + size].decode("utf-8")))
            position += size
        position += 1
        unicode_map[index] = codepoints
    return unicode_map


def read_bdf(path):
    """读入 BDF，按 ascent 把字形画进统一的单元网格。"""
    with Path(path).open("rb") as stream:
        font = reader.read_bdf(stream)
    if font is None:
        raise ValueError(f"{path} 无法解析为 BDF 字体。")

    ascent = int(font.properties.get(b"FONT_ASCENT", DEFAULT_ASCENT))
    descent = int(font.properties.get(b"FONT_DESCENT", DEFAULT_DESCENT))
    cell_height = ascent + descent

    glyphs = []
    unicode_map = {}
    codepoint_to_glyph = {}
    out_of_cell = 0
    for glyph in font.glyphs:
        bb_x, bb_y, bb_w, bb_h = glyph.get_bounding_box()
        width = max(glyph.advance, bb_x + bb_w, 1)
        grid = [[False] * width for _ in range(cell_height)]
        for offset, row in enumerate(glyph.iter_pixels()):
            y = bb_y + bb_h - 1 - offset
            target_row = ascent - 1 - y
            for column, value in enumerate(row):
                if not value:
                    continue
                target_column = bb_x + column
                if 0 <= target_row < cell_height and 0 <= target_column < width:
                    grid[target_row][target_column] = True
                else:
                    out_of_cell += 1
        index = len(glyphs)
        glyphs.append({"grid": grid, "advance": glyph.advance})
        if glyph.codepoint >= 0:
            unicode_map[index] = [glyph.codepoint]
            codepoint_to_glyph.setdefault(glyph.codepoint, index)

    max_advance = max((glyph["advance"] for glyph in glyphs), default=0)
    return {
        "path": Path(path),
        "kind": "bdf",
        "version": 0,
        "flags": 1,
        "length": len(glyphs),
        "cell_width": max_advance,
        "cell_height": cell_height,
        "dual_width": True,
        "glyphs": glyphs,
        "unicode": unicode_map,
        "codepoint_to_glyph": codepoint_to_glyph,
        "out_of_cell": out_of_cell,
    }


def build_codepoint_index(unicode_map):
    index = {}
    for glyph_index, codepoints in unicode_map.items():
        for codepoint in codepoints:
            index.setdefault(codepoint, glyph_index)
    return index


def glyph_for_codepoint(font, codepoint):
    glyph_index = font["codepoint_to_glyph"].get(codepoint)
    if glyph_index is None:
        return None
    return font["glyphs"][glyph_index]


def ink_bbox(grid):
    """返回 (左，上，右，下) 的 ink 包围盒，全空返回 None。"""
    xs = []
    ys = []
    for row_index, row in enumerate(grid):
        for column, value in enumerate(row):
            if value:
                xs.append(column)
                ys.append(row_index)
    if not xs:
        return None
    return (min(xs), min(ys), max(xs), max(ys))


def ink_count(grid):
    return sum(1 for row in grid for value in row if value)


def glyph_bbox(font, codepoint):
    glyph = glyph_for_codepoint(font, codepoint)
    if glyph is None:
        return None
    return ink_bbox(glyph["grid"])


def occupied_width(font, advance):
    """该字形在终端里实际占用的横向像素数。"""
    if font["dual_width"]:
        return advance
    return 2 * font["cell_width"]


def print_header(font):
    print(f"=== {font['path']} ({font['kind'].upper()}) ===")
    print(
        f"单元：{font['cell_width']}×{font['cell_height']}，"
        f"字形数：{len(font['glyphs'])}，"
        f"Unicode 码位数：{len(font['codepoint_to_glyph'])}"
    )
    if font["out_of_cell"]:
        print(f"越界墨点：{font['out_of_cell']} 个（构造阶段已被裁切）")


def print_representatives(font):
    print("代表字：")
    for character in REPRESENTATIVE_CHARS:
        glyph = glyph_for_codepoint(font, ord(character))
        if glyph is None:
            print(f"  {character}: 缺少字形")
            continue
        grid = glyph["grid"]
        box = ink_bbox(grid)
        if box is None:
            print(f"  {character}: 全空")
            continue
        left, top, right, bottom = box
        height = len(grid)
        width = len(grid[0]) if grid else 0
        fill = ink_count(grid) / max(width * height, 1)
        print(
            f"  {character}: bbox=({left},{top})-({right},{bottom}) "
            f"上留白={top} 下留白={height - 1 - bottom} "
            f"左留白={left} 右留白={width - 1 - right} "
            f"墨水占比={fill:.2%}"
        )


def print_fullwidth_stats(font):
    boxes = [
        (character, glyph_bbox(font, ord(character)))
        for character in FULLWIDTH_SAMPLES
    ]
    boxes = [(character, box) for character, box in boxes if box]
    if not boxes:
        print("全角：缺少样本字形")
        return
    widths = [box[2] - box[0] + 1 for _character, box in boxes]
    heights = [box[3] - box[1] + 1 for _character, box in boxes]
    cell_width = font["cell_width"]
    cell_height = font["cell_height"]
    print(
        f"全角：ink 宽 {min(widths)}–{max(widths)}/{cell_width}，"
        f"占单元宽 {max(widths) / cell_width:.0%}；"
        f"ink 高 {min(heights)}–{max(heights)}/{cell_height}，"
        f"占单元高 {max(heights) / cell_height:.0%}"
    )
    top_margins = [box[1] for _character, box in boxes]
    bottom_margins = [cell_height - 1 - box[3] for _character, box in boxes]
    print(
        f"全角：上留白 {min(top_margins)}–{max(top_margins)} 行，"
        f"下留白 {min(bottom_margins)}–{max(bottom_margins)} 行"
    )
    sample_glyph = glyph_for_codepoint(font, ord(FULLWIDTH_SAMPLES[0]))
    if sample_glyph is None:
        return
    occupied = occupied_width(font, sample_glyph["advance"])
    ink_width = max(widths)
    gap = occupied - ink_width
    print(
        f"相邻全角 ink 水平间隙：{gap}px / ink 宽 {ink_width} "
        f"→ 间隙比 {gap / ink_width:.2f}"
    )


def print_halfwidth_stats(font):
    widths = []
    heights = []
    for character in HALFWIDTH_SAMPLES:
        box = glyph_bbox(font, ord(character))
        if box is None:
            continue
        widths.append(box[2] - box[0] + 1)
        heights.append(box[3] - box[1] + 1)
    if not widths:
        print("半角：缺少样本字形")
        return
    print(
        f"半角：ink 宽 {min(widths)}–{max(widths)}/{font['cell_width']}，"
        f"ink 高 {min(heights)}–{max(heights)}/{font['cell_height']}"
    )


def print_baseline_gap(font):
    full_box = glyph_bbox(font, ord("啊"))
    baseline_boxes = [
        box
        for box in (glyph_bbox(font, ord(character)) for character in BASELINE_DESCENDERS)
        if box
    ]
    if full_box is None or not baseline_boxes:
        print("基线差：缺少样本字形")
        return
    full_bottom = full_box[3]
    baseline = max(box[3] for box in baseline_boxes)
    print(
        f"全角 ink 底行 {full_bottom}，半角基线行（降部底线）{baseline}，"
        f"相差 {abs(full_bottom - baseline)} 行"
    )


def print_clip_risk(font):
    if font["out_of_cell"]:
        print(f"越界：检测到 {font['out_of_cell']} 个墨点落在单元之外。")
    else:
        print("越界：无")

    touching = 0
    for glyph in font["glyphs"]:
        grid = glyph["grid"]
        if not grid:
            continue
        box = ink_bbox(grid)
        if box is None:
            continue
        height = len(grid)
        width = len(grid[0])
        if box[0] == 0 or box[1] == 0 or box[2] == width - 1 or box[3] == height - 1:
            touching += 1
    print(
        f"贴边字形：{touching}/{len(font['glyphs'])}（贴边不等于裁切，"
        "需结合留白判断；tall 变体的全角字形应保留上下留白）"
    )


def print_metrics(path):
    font = read_font(path)
    print_header(font)
    print_representatives(font)
    print_fullwidth_stats(font)
    print_halfwidth_stats(font)
    print_baseline_gap(font)
    print_clip_risk(font)
    return font


def main(argv):
    if not argv:
        print(
            "用法：python3 scripts/font_metrics.py <psf 或 bdf 文件> [更多文件]",
            file=sys.stderr,
        )
        return 2
    for path in argv:
        print_metrics(path)
        print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
