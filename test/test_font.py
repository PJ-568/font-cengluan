#!/usr/bin/env python3
# pyright: reportMissingImports=false
"""cengluan 构建产物验收测试。

纯 assert 风格，不依赖 pytest；直接运行 ``python3 test/test_font.py``。
失败时打印全部原因并返回非零退出码。
"""

import sys
from pathlib import Path
from random import Random

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from bdflib import reader  # noqa: E402
from font_metrics import glyph_bbox, read_psf2  # noqa: E402


SQUARE_PSF = ROOT / "output/cengluan.psf"
TALL_PSF = ROOT / "output/cengluan-tall.psf"
LEGACY_PSF = ROOT / "output/cengluan-legacy.psf"
LEGACY_WIDE_PSF = ROOT / "output/cengluan-legacy-wide.psf"
BDF_PATH = ROOT / "output/cengluan.bdf"
PINYIN_REFERENCE = ROOT / "original/references/pinyin_hanzi"
OTHER_REFERENCE = ROOT / "original/references/other_characters_new"
# 传统方形方案沿用 3.x 的映射表，行首为全角字形，与 other_characters_new 相反
OTHER_REFERENCE_LEGACY = ROOT / "original/references/other_characters"

PSF2_MAGIC = b"\x72\xb5\x4a\x86"
EXPECTED_LENGTH = 512
SAMPLE_SIZE = 200

SPACE_CHARS = (
    "\u0020\u00a0\u2000\u2001\u2002\u2003\u2004\u2005"
    "\u2006\u2007\u2008\u2009\u200a\u202f\u3000"
)

REPRESENTATIVE_CHARS = ("啊", "中", "的", "国", "一", "A", "a", "g", "i", "0", "，", "。")
TALL_SCALE_CHARS = ("啊", "中", "的", "国", "一")
BASELINE_DESCENDERS = ("g", "p", "q", "y")

# 3.1.1 发布产物的实测 ink bbox (left, top, right, bottom)。
# legacy 与 3.1.1 位图逐字节一致；legacy-wide 的这组样本（汉字与半角）同样复刻，
# 被修正的 7 个全角符号由 LEGACY_WIDE_FIXED_BOXES 单独钉住。
GOLDEN_BOXES = {
    "legacy": {"啊": (0, 1, 10, 11), "a": (3, 4, 7, 9), "A": (3, 2, 7, 9)},
    "legacy-wide": {"啊": (0, 7, 10, 17), "a": (0, 8, 9, 19), "A": (0, 4, 9, 19)},
}

# 3.1.1 曾把非中文行首的 7 个全角符号（├ ┤ ┴ █ ░ ▒ ▓）误按半角缩放，
# 导致 ├ 的竖线被推到最右两列、横臂丢失；legacy-wide 现按全角渲染
# （纵向 2 倍、横向 1:1，与 tall 一致）。其中 █ 为实心块，
# 新旧算法同构，实际产生位图差异的是其余 6 个。
LEGACY_WIDE_FIXED_BOXES = {
    "├": (5, 0, 11, 23),
    "┤": (0, 0, 5, 23),
    "┴": (0, 0, 11, 13),
    "█": (0, 0, 11, 23),
    "░": (0, 0, 10, 21),
    "▒": (0, 0, 11, 23),
    "▓": (0, 0, 11, 23),
}

failures = []


def check(condition, message):
    if not condition:
        failures.append(message)


def pinyin_codepoints():
    codepoints = []
    with PINYIN_REFERENCE.open(encoding="utf-8") as stream:
        for line in stream:
            if line.startswith("#"):
                continue
            parts = line.split()
            if len(parts) >= 2:
                codepoints.extend(ord(character) for character in parts[1])
    return codepoints


def all_mapped_codepoints(reference):
    codepoints = {ord(character) for character in SPACE_CHARS}
    codepoints.update(pinyin_codepoints())
    with reference.open(encoding="utf-8") as stream:
        for line in stream:
            if not line.strip():
                continue
            codepoints.update(ord(character) for character in line.split()[0])
    return codepoints


def bbox_of(font, character):
    return glyph_bbox(font, ord(character))


def ink_size(font, character):
    box = bbox_of(font, character)
    if box is None:
        return 0, 0
    return box[2] - box[0] + 1, box[3] - box[1] + 1


def check_magic(path):
    check(path.exists(), f"缺少产物 {path}（请先运行 bash build.bash）。")
    if not path.exists():
        return
    head = path.read_bytes()[:4]
    check(head == PSF2_MAGIC, f"{path} 的 PSF2 魔数不正确：{head.hex()}。")


def check_header(name, font, width, height):
    check(font["kind"] == "psf2", f"{name} 不是 PSF2 字体。")
    check(font["version"] == 0, f"{name} 的 Version 应为 0，实际为 {font['version']}。")
    check(font["flags"] == 1, f"{name} 的 Flags 应为 1，实际为 {font['flags']}。")
    check(
        font["length"] == EXPECTED_LENGTH,
        f"{name} 的 Length 应为 {EXPECTED_LENGTH}，实际为 {font['length']}。",
    )
    check(
        font["cell_width"] == width,
        f"{name} 的 Width 应为 {width}，实际为 {font['cell_width']}。",
    )
    check(
        font["cell_height"] == height,
        f"{name} 的 Height 应为 {height}，实际为 {font['cell_height']}。",
    )
    check(
        len(font["glyphs"]) == EXPECTED_LENGTH,
        f"{name} 的字形数应为 {EXPECTED_LENGTH}，实际为 {len(font['glyphs'])}。",
    )


def check_space(name, font):
    glyph_index = font["codepoint_to_glyph"].get(0x20)
    check(
        glyph_index == 32,
        f"{name} 中 U+0020 应映射到 glyph 32，实际为 {glyph_index}。",
    )
    if glyph_index is None:
        return
    grid = font["glyphs"][glyph_index]["grid"]
    check(
        not any(any(row) for row in grid),
        f"{name} 的 glyph 32（空格）必须全空，实际存在墨点。",
    )


def check_mapping(name, font, other_reference):
    codepoints = pinyin_codepoints()
    check(len(codepoints) >= SAMPLE_SIZE, "pinyin_hanzi 的码位不足 200 个。")

    sample = Random(20261125).sample(codepoints, SAMPLE_SIZE)
    missing_sample = [
        codepoint for codepoint in sample if codepoint not in font["codepoint_to_glyph"]
    ]
    check(
        not missing_sample,
        f"{name} 有 {len(missing_sample)} 个抽样码位缺少字形，例如 "
        + "、".join(f"U+{codepoint:04X}" for codepoint in missing_sample[:5])
        + "。",
    )

    empty = [
        codepoint
        for codepoint in sample
        if codepoint in font["codepoint_to_glyph"]
        and bbox_of(font, chr(codepoint)) is None
    ]
    check(
        not empty,
        f"{name} 有 {len(empty)} 个抽样码位对应的字形为空，例如 "
        + "、".join(f"U+{codepoint:04X}" for codepoint in empty[:5])
        + "。",
    )

    # 全量覆盖：保证 txt2psf 的超长 Unicode 行截断不会悄悄丢码位。
    expected = all_mapped_codepoints(other_reference)
    missing_all = sorted(
        codepoint for codepoint in expected if codepoint not in font["codepoint_to_glyph"]
    )
    check(
        not missing_all,
        f"{name} 有 {len(missing_all)} 个映射码位缺失（期望 {len(expected)} 个），例如 "
        + "、".join(f"U+{codepoint:04X}" for codepoint in missing_all[:5])
        + "。",
    )


def check_representatives(name, font):
    for character in REPRESENTATIVE_CHARS:
        box = bbox_of(font, character)
        check(box is not None, f"{name} 的代表字 {character!r} 缺少字形或 ink 为空。")
        if box is None:
            continue
        left, top, right, bottom = box
        check(
            0 <= left <= right < font["cell_width"]
            and 0 <= top <= bottom < font["cell_height"],
            f"{name} 的代表字 {character!r} 的 ink 越界：{box}。",
        )


def check_tall_scaling(square, tall):
    for character in TALL_SCALE_CHARS:
        square_box = bbox_of(square, character)
        tall_box = bbox_of(tall, character)
        if square_box is None or tall_box is None:
            continue
        square_height = square_box[3] - square_box[1] + 1
        tall_height = tall_box[3] - tall_box[1] + 1
        check(
            tall_height >= 1.8 * square_height,
            f"tall 中 {character!r} 的 ink 高 {tall_height} 未达到 "
            f"square 的 1.8 倍（{1.8 * square_height:.1f}）。",
        )


def check_baseline(name, font):
    full_box = bbox_of(font, "啊")
    descender_boxes = [
        box
        for box in (bbox_of(font, character) for character in BASELINE_DESCENDERS)
        if box
    ]
    if full_box is None or not descender_boxes:
        check(False, f"{name} 缺少基线检查所需的样本字形（啊 与 g/p/q/y）。")
        return
    full_bottom = full_box[3]
    baseline = max(box[3] for box in descender_boxes)
    check(
        abs(full_bottom - baseline) <= 2,
        f"{name} 全角 ink 底行 {full_bottom} 与半角基线行（降部底线）{baseline} "
        f"相差 {abs(full_bottom - baseline)} 行，超过 2 行。",
    )


def check_golden_boxes(name, font):
    """传统变体必须复刻 3.1.1 的几何，不是「接近」。"""
    for character, want in GOLDEN_BOXES[name].items():
        got = bbox_of(font, character)
        check(
            got == want,
            f"{name} 的 {character!r} 几何应为 {want}（3.1.1 实测基准），实际为 {got}。",
        )


def check_legacy_wide_symbol_fix(legacy_wide, tall):
    """钉住 7 个全角符号的修正结果：几何精确，且与 tall 渲染完全一致。"""
    for character, want in LEGACY_WIDE_FIXED_BOXES.items():
        got = bbox_of(legacy_wide, character)
        check(
            got == want,
            f"legacy-wide 的 {character!r} 几何应为 {want}（全角修正基准），实际为 {got}。",
        )
        codepoint = ord(character)
        wide_grid = legacy_wide["glyphs"][legacy_wide["codepoint_to_glyph"][codepoint]]["grid"]
        tall_grid = tall["glyphs"][tall["codepoint_to_glyph"][codepoint]]["grid"]
        check(
            wide_grid == tall_grid,
            f"legacy-wide 的 {character!r} 应与 tall 的渲染完全一致。",
        )


def check_variant_discrimination(square, tall, legacy, legacy_wide):
    """四种变体必须彼此可区分，防止某一侧退化成另一侧。"""
    legacy_half_width, _ = ink_size(legacy, "a")
    check(
        legacy_half_width <= 6,
        f"legacy 的 'a' ink 宽应保持 1:1（≤6），实际为 {legacy_half_width}。",
    )
    square_half_width, _ = ink_size(square, "a")
    check(
        square_half_width >= 9,
        f"square 的 'a' ink 宽应经横向 2 倍（≥9），实际为 {square_half_width}。",
    )
    _, legacy_wide_full_height = ink_size(legacy_wide, "啊")
    check(
        legacy_wide_full_height <= 12,
        f"legacy-wide 的 '啊' ink 高应保持 1:1（≤12），实际为 {legacy_wide_full_height}。",
    )
    _, tall_full_height = ink_size(tall, "啊")
    check(
        tall_full_height >= 20,
        f"tall 的 '啊' ink 高应经纵向 2 倍（≥20），实际为 {tall_full_height}。",
    )


def check_bdf():
    if not BDF_PATH.exists():
        return
    with BDF_PATH.open("rb") as stream:
        font = reader.read_bdf(stream)
    if font is None:
        check(False, "输出的 BDF 无法被 bdflib 回读。")
        return
    for character, expected in (("啊", 12), ("中", 12), ("A", 6), ("a", 6)):
        glyph = font.glyphs_by_codepoint.get(ord(character))
        if glyph is None:
            check(False, f"BDF 缺少字符 {character!r} 的字形。")
            continue
        check(
            glyph.advance == expected,
            f"BDF 中 {character!r} 的 DWIDTH 应为 {expected}，实际为 {glyph.advance}。",
        )


def run():
    artifacts = (SQUARE_PSF, TALL_PSF, LEGACY_PSF, LEGACY_WIDE_PSF)
    for path in artifacts:
        check_magic(path)
    check(BDF_PATH.exists(), f"缺少产物 {BDF_PATH}（请先运行 bash build.bash）。")

    if not all(path.exists() for path in artifacts):
        return

    square = read_psf2(SQUARE_PSF)
    tall = read_psf2(TALL_PSF)
    legacy = read_psf2(LEGACY_PSF)
    legacy_wide = read_psf2(LEGACY_WIDE_PSF)

    check_header("square", square, 12, 12)
    check_header("tall", tall, 12, 24)
    check_header("legacy", legacy, 12, 12)
    check_header("legacy-wide", legacy_wide, 12, 24)

    for name, font in (
        ("square", square),
        ("tall", tall),
        ("legacy", legacy),
        ("legacy-wide", legacy_wide),
    ):
        check_space(name, font)
        check_representatives(name, font)

    # 传统方形方案的非中文字形来自 other_characters，其余变体用 other_characters_new
    check_mapping("square", square, OTHER_REFERENCE)
    check_mapping("tall", tall, OTHER_REFERENCE)
    check_mapping("legacy", legacy, OTHER_REFERENCE_LEGACY)
    check_mapping("legacy-wide", legacy_wide, OTHER_REFERENCE)

    check_tall_scaling(square, tall)
    check_baseline("square", square)
    check_baseline("tall", tall)
    check_baseline("legacy", legacy)
    # legacy-wide 的汉字垂直居中于 24 行、半角放大到底部，基线天然不同，不做该检查

    check_golden_boxes("legacy", legacy)
    check_golden_boxes("legacy-wide", legacy_wide)
    check_legacy_wide_symbol_fix(legacy_wide, tall)
    check_variant_discrimination(square, tall, legacy, legacy_wide)
    check_bdf()


def main():
    try:
        run()
    except Exception as error:  # noqa: BLE001 - 测试入口需要把异常转成失败信息
        failures.append(f"运行时异常：{type(error).__name__}: {error}")

    if failures:
        print("测试失败：", file=sys.stderr)
        for item in failures:
            print(f"  - {item}", file=sys.stderr)
        print(f"共 {len(failures)} 项失败。", file=sys.stderr)
        return 1

    print("全部测试通过。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
