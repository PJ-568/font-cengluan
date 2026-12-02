#!/usr/bin/env python3
"""cengluan 字体构建脚本。

从上游 BDF 生成五种几何变体：

- ``square``：12×12 方形单元。全角字形 1:1 原样放置，保持源位的方形观感；
  半角字形取左 6 列后横向 2 倍放大到 12 列、纵向不变。
- ``tall``：12×24 瘦高单元。所有字形纵向 2 倍，半角再叠加横向 2 倍，使汉字在
  等宽终端里呈现「层峦」式的窄高观感。
- ``legacy``：12×12，复刻 3.x 的「全角映射」方案。所有字形 1:1 原样放置，不做
  任何缩放；非中文的展示字形取 ``other_characters`` 行首的全角字符。
- ``legacy-wide``：12×24，复刻 3.x 的瘦高方案。汉字 1:1 原样、上下各补 6 行空白；
  半角字形取左 6 列后横向 2 倍、整行纵向 2 倍。非中文展示字形取
  ``other_characters_new`` 行首的半角字符（与 square/tall 一致）；行首本身是
  全角的少数符号（├ ┤ ┴ █ ░ ▒ ▓）按全角处理：纵向 2 倍、横向 1:1——旧脚本
  曾把它们误按半角腰斩，本实现已修正。
- ``bdf``：真双宽 BDF（全角 DWIDTH 12、半角 DWIDTH 6），字形沿用源位图，仅套用
  本项目的 Unicode 重映射。用途：xterm、mlterm 等支持双宽位图字体的 GUI 终端可以
  据此让汉字真正无空隙地占满两格宽度——这一点是 PSF2 全局定宽无法做到的，因为
  内核会把双宽字形的第二格用 U+0020 空格字形填充，字体层无法消除那整格空白。

字符集、字形顺序与 Unicode 映射合并逻辑与历史上的 ``build_font_from_bdf.py`` 及
``build_font_from_bdf_new.py`` 完全一致：先放 pinyin_hanzi 的 32 个音节行，第 33 个
音节行之前插入空格字形（glyph 索引 32）与 other_characters_new 的全部行，随后继续
剩余音节行。每个字段的首字符用作展示字形，字段内所有字符都映射到该字形。
"""

import argparse
import struct
import sys
from pathlib import Path

from bdflib import model, reader, writer


REPO_ROOT = Path(__file__).resolve().parent.parent

# 源 BDF 的可见区域由 FONTBOUNDINGBOX 12 12 0 -2 决定，纵向覆盖 y = -2..9。
VIEW_BB_Y = -2
VIEW_BB_H = 12
VIEW_TOP_Y = VIEW_BB_Y + VIEW_BB_H - 1

# 空白字符集，首字符 U+0020 用作展示字形，因此空格必须落在 glyph 索引 32。
SPACE_CHARS = (
    "\u0020\u00a0\u2000\u2001\u2002\u2003\u2004\u2005"
    "\u2006\u2007\u2008\u2009\u200a\u202f\u3000"
)

PINYIN_REFERENCE = REPO_ROOT / "original/references/pinyin_hanzi"
OTHER_REFERENCE = REPO_ROOT / "original/references/other_characters_new"
# 3.x 的方形方案用的是行首为全角字形的旧映射表
OTHER_REFERENCE_LEGACY = REPO_ROOT / "original/references/other_characters"

# 全角字形在源 BDF 中的 advance 为 12，半角为 6。
FULLWIDTH_ADVANCE = 12
HALFWIDTH_ADVANCE = 6

# 音节行达到该数量后插入空格与其它字符，对应旧脚本的 count == 32 判断。
NON_CHINESE_INSERT_INDEX = 32

# 预期的字形条目总数：409 音节 + 1 空格 + 101 其它字符。
EXPECTED_ENTRY_COUNT = 511

# PSF2 头部中的字形总数，索引 511 留空。
PSF2_LENGTH = 512

PSF2_MAGIC = b"\x72\xb5\x4a\x86"
PSF2_HEADER_SIZE = 32
UNICODE_TERMINATOR = 0xFF


def variant_cell_size(variant):
    """返回变体对应的单元宽高。"""
    if variant in ("square", "legacy"):
        return 12, 12
    if variant in ("tall", "legacy-wide"):
        return 12, 24
    raise ValueError(f"未知变体：{variant}")


def load_pinyin_fields():
    """按旧脚本语义读出 pinyin_hanzi 的有效行第二字段。"""
    fields = []
    with PINYIN_REFERENCE.open(encoding="utf-8") as stream:
        for line in stream:
            if line.startswith("#"):
                continue
            parts = line.split()
            if len(parts) >= 2:
                fields.append(parts[1])
    return fields


def load_other_fields(reference):
    """读出映射表每行的第一字段，作为该类的展示字形。"""
    fields = []
    with reference.open(encoding="utf-8") as stream:
        for line in stream:
            if not line.strip():
                continue
            fields.append(line.split()[0])
    return fields


def make_entry(font, field, is_chinese):
    """把一个字段变成 (代表字，码位列表，源字形，是否中文字段) 四元组。"""
    representative = field[0]
    try:
        glyph = font[ord(representative)]
    except KeyError as error:
        raise SystemExit(
            f"错误：字符 {representative!r}（U+{ord(representative):04X}）在 BDF 中缺失。"
        ) from error
    if glyph.advance not in (FULLWIDTH_ADVANCE, HALFWIDTH_ADVANCE):
        raise SystemExit(
            f"错误：字符 {representative!r} 的 advance 为 {glyph.advance}，"
            f"只支持 {FULLWIDTH_ADVANCE}（全角）或 {HALFWIDTH_ADVANCE}（半角）。"
        )
    return representative, [ord(character) for character in field], glyph, is_chinese


def build_entries(font, variant):
    """构造与旧脚本索引完全一致的字形条目序列。"""
    pinyin_fields = load_pinyin_fields()
    # legacy 使用行首为全角字形的旧映射表，其余变体沿用 other_characters_new
    reference = OTHER_REFERENCE_LEGACY if variant == "legacy" else OTHER_REFERENCE
    other_fields = load_other_fields(reference)

    entries = []
    for index, field in enumerate(pinyin_fields):
        if index == NON_CHINESE_INSERT_INDEX:
            entries.append(make_entry(font, SPACE_CHARS, False))
            for other in other_fields:
                entries.append(make_entry(font, other, False))
        entries.append(make_entry(font, field, True))
    return entries


def source_ink(glyph):
    """返回源字形 ink 像素坐标 (x, y)，坐标系为 BDF 的原点坐标。"""
    bb_x, bb_y, _bb_w, bb_h = glyph.get_bounding_box()
    ink = []
    for offset, row in enumerate(glyph.iter_pixels()):
        y = bb_y + bb_h - 1 - offset
        for column, value in enumerate(row):
            if value:
                ink.append((bb_x + column, y))
    return ink


def render_glyph(glyph, variant, is_chinese):
    """把源字形渲染成目标单元的字符网格（'#' 为墨、'-' 为空）。

    返回 ``(grid, dropped)``；``dropped`` 是落到单元外的墨点数量，正常应为 0。
    """
    width, height = variant_cell_size(variant)
    is_fullwidth = glyph.advance == FULLWIDTH_ADVANCE
    grid = [["-"] * width for _ in range(height)]
    pixels = source_ink(glyph)

    # tall 默认上移 1 行，让 11 行汉字 ink 变成 R=1..22，上下各留 1 行空白。
    # 少数满格符号（如 █ ├）的 ink 顶到源设计框第 0 行，上移会切掉半行墨，因此
    # 退回 0 偏移，让它们照旧无缝平铺整个单元。
    if variant == "tall" and pixels:
        ink_top = min(VIEW_TOP_Y - y for _x, y in pixels)
        shift = -1 if ink_top >= 1 else 0
    else:
        shift = 0

    dropped = 0
    for x, y in pixels:
        source_row = VIEW_TOP_Y - y
        if variant == "legacy":
            # 3.x 方形方案：所有字形一律 1:1 原样，不做任何缩放
            target_rows = [source_row]
            target_columns = [x]
        elif variant == "legacy-wide":
            if is_chinese:
                # 汉字保持原尺寸，垂直居中于 24 行单元（上下各 6 行空白）
                target_rows = [6 + source_row]
                target_columns = [x]
            elif is_fullwidth:
                # 非中文行里少数全角符号（├ ┤ ┴ █ ░ ▒ ▓）按全角渲染：纵向 2 倍、
                # 横向 1:1，与 tall 一致。旧脚本曾把它们误按半角腰斩（取左 6 列
                # 放大），导致 ├ 的竖线被推到最右、横臂丢失，已在此修正。
                target_rows = [2 * source_row, 2 * source_row + 1]
                target_columns = [x]
            else:
                # 半角字形：左 6 列横向 2 倍、逐行纵向 2 倍
                target_rows = [2 * source_row, 2 * source_row + 1]
                target_columns = [2 * x, 2 * x + 1]
        elif variant == "square":
            target_rows = [source_row]
            target_columns = [x] if is_fullwidth else [2 * x, 2 * x + 1]
        else:  # tall
            target_rows = [2 * source_row + shift, 2 * source_row + shift + 1]
            target_columns = [x] if is_fullwidth else [2 * x, 2 * x + 1]

        for row in target_rows:
            for column in target_columns:
                if 0 <= row < height and 0 <= column < width:
                    grid[row][column] = "#"
                else:
                    dropped += 1
    return grid, dropped


def write_psf2_text(entries, variant, out_path):
    """写出 txt2psf 可解析的 PSF2 文本。"""
    width, height = variant_cell_size(variant)
    lines = [
        "%PSF2",
        "Version: 0",
        "Flags: 1",
        f"Length: {PSF2_LENGTH}",
        f"Width: {width}",
        f"Height: {height}",
    ]

    total_dropped = 0
    for index, (representative, codepoints, glyph, is_chinese) in enumerate(entries):
        grid, dropped = render_glyph(glyph, variant, is_chinese)
        total_dropped += dropped
        lines.append("%")
        lines.append(f"// {index} {representative}")
        for row_index, row in enumerate(grid):
            body = "".join(row)
            prefix = "Bitmap: " if row_index == 0 else ""
            suffix = "" if row_index == height - 1 else " \\"
            lines.append(f"{prefix}{body}{suffix}")
        unicode_body = "".join(f"[{codepoint:08x}];" for codepoint in codepoints)
        lines.append(f"Unicode: {unicode_body}")

    if total_dropped:
        raise SystemExit(
            f"错误：{out_path} 有 {total_dropped} 个墨点落到单元之外，会被裁切。"
        )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def build_unicode_directory(entries, length):
    """构造 PSF2 Unicode 目录：每个字形登记字段内全部码位，以 0xFF 结束。

    同一字段内的重复码位只登记一次，减少目录体积但不改变映射语义。
    """
    table = []
    for _representative, codepoints, _glyph, _is_chinese in entries[:length]:
        seen = set()
        row = []
        for codepoint in codepoints:
            if codepoint not in seen:
                seen.add(codepoint)
                row.append(codepoint)
        table.append(row)
    while len(table) < length:
        table.append([])

    payload = bytearray()
    for row in table:
        for codepoint in row:
            payload += chr(codepoint).encode("utf-8")
        payload.append(UNICODE_TERMINATOR)
    return bytes(payload)


def patch_psf_unicode(psf_path, entries):
    """用完整映射重写 PSF2 的 Unicode 目录，保留 txt2psf 生成的位图。

    psftools 1.0.14 的 txt2psf 用 2000 字节行缓冲读 ``Unicode:`` 行，一个字形
    超过 181 个码位时（``[xxxxxxxx];`` 每项 11 字节）多余部分会被静默丢弃。
    本字体有 24 个音节字段超过该上限，因此必须在 txt2psf 之后补齐目录，
    否则「字段内全部字符映射到同一字形」的语义会丢码位。
    """
    data = psf_path.read_bytes()
    if data[:4] != PSF2_MAGIC:
        raise SystemExit(f"错误：{psf_path} 不是 PSF2 文件，无法补齐 Unicode 目录。")
    _version, header_size, flags, length, char_size, _height, _width = struct.unpack(
        "<7I", data[4:PSF2_HEADER_SIZE]
    )
    if not flags & 1:
        raise SystemExit(f"错误：{psf_path} 的 Flags 未声明 Unicode 目录。")
    bitmap_end = header_size + length * char_size
    directory = build_unicode_directory(entries, length)
    psf_path.write_bytes(data[:bitmap_end] + directory)


def write_bdf(entries, brand, out_path):
    """写出真双宽 BDF：全角 DWIDTH 12、半角 DWIDTH 6。"""
    font_name = f"-pj568-{brand}-Regular-R-Normal--12-120-75-75-M-60-ISO10646-1"
    font = model.Font(font_name.encode(), 12, 75, 75)
    font[b"FONT_ASCENT"] = 10
    font[b"FONT_DESCENT"] = 2

    seen_codepoints = set()
    for _representative, codepoints, source, _is_chinese in entries:
        bb_x, bb_y, bb_w, bb_h = source.get_bounding_box()
        bitmap = list(source.data)
        advance = source.advance
        for codepoint in codepoints:
            if codepoint in seen_codepoints:
                continue
            seen_codepoints.add(codepoint)
            if codepoint <= 0xFFFF:
                glyph_name = f"uni{codepoint:04X}".encode()
            else:
                glyph_name = f"u{codepoint:05X}".encode()
            font.new_glyph_from_data(
                glyph_name,
                bitmap,
                bb_x,
                bb_y,
                bb_w,
                bb_h,
                advance,
                codepoint,
            )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("wb") as stream:
        writer.write_bdf(font, stream)


def parse_args(argv):
    parser = argparse.ArgumentParser(description="生成 cengluan 字体产物。")
    parser.add_argument("--bdf", required=True, type=Path, help="上游 BDF 文件路径")
    parser.add_argument(
        "--variant",
        choices=("square", "tall", "legacy", "legacy-wide", "bdf"),
        help="几何变体（使用 --patch-unicode 时仍须指定，用于选择映射表）",
    )
    parser.add_argument("--brand", default="cengluan", help="品牌名称，用于 BDF 字体名")
    parser.add_argument("--out", required=True, type=Path, help="输出文件路径")
    parser.add_argument(
        "--patch-unicode",
        action="store_true",
        help="重写 --out 指向的 PSF2 的 Unicode 目录（需先由 txt2psf 生成位图）",
    )
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)

    with args.bdf.open("rb") as stream:
        source_font = reader.read_bdf(stream)

    if args.patch_unicode and args.variant is None:
        print("错误：补齐 Unicode 目录时必须指定 --variant。", file=sys.stderr)
        return 2

    entries = build_entries(source_font, args.variant)
    if len(entries) != EXPECTED_ENTRY_COUNT:
        raise SystemExit(
            f"错误：字形条目数为 {len(entries)}，应为 {EXPECTED_ENTRY_COUNT}。"
        )

    if args.patch_unicode:
        patch_psf_unicode(args.out, entries)
        print(f"已补齐 {args.out} 的 Unicode 目录", file=sys.stderr)
        return 0

    if args.variant is None:
        print("错误：生成字体时必须指定 --variant。", file=sys.stderr)
        return 2

    if args.variant == "bdf":
        write_bdf(entries, args.brand, args.out)
    else:
        write_psf2_text(entries, args.variant, args.out)

    print(
        f"已生成 {args.out}（{args.variant}，{len(entries)} 个字形）",
        file=sys.stderr,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
