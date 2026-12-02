# ![Demo](assets/display.png)

> ENGLISH | [简体中文](README.md)

## font-cengluan (Cengluan Font)

cengluan is a Chinese TTY font designed for Linux, aiming to provide TTY Chinese display support at the font level only, without installing kernel patches such as [cjktty](https://github.com/zhmars/cjktty-patches), nor third-party software such as [kmscon](http://www.freedesktop.org/wiki/Software/kmscon), [fbterm](https://salsa.debian.org/debian/fbterm), or [zhcon](https://zhcon.sourceforge.net/).

This project is inspired by the [syllazh](https://github.com/oldherl/syllazh/) font and makes several display optimizations on top of it.

### Phonetic Characters

When using this font, you may notice that Chinese characters with similar pronunciations are displayed as the same character. For example, any character from "用永勇拥擁涌湧咏詠蛹雍踊庸踴泳" will be uniformly displayed as "用".

This is because fonts on Linux TTY are generally changed using the setfont tool from the kbd package.
It supports up to 512 glyphs, but a single glyph can be mapped to multiple Unicode code points.
Therefore, Cengluan maps all Chinese characters with the same syllable (ignoring tones) to the same glyph, enabling Chinese display with a limited number of glyphs.

### Terminal Graphic Program Display Optimization

This font also optimizes the mapping of commonly used graphic symbols in terminals to make them more suitable for terminal use.
The following shows some character display examples of the original symbols, before optimization (cannot be displayed correctly), and after optimization:

```plaintext
┌───┬───┐   ?????????   r---T---7
│   │   │   ?   ?   ?   |   |   |
├───┼───┤   ?????????   ├---+---┤
│   │   │   ?   ?   ?   |   |   |
└───┴───┘   ?????????   L---┴---J
```

Here, `┌` is mapped to the letter `r`, `┬` to `T`, `┘` to `J`, etc.
Such mappings improve the display as much as possible while using as few additional glyphs as practical (:-D).

### Character Width Display Optimization

In conventional text display scenarios:

- **Full-width characters** (such as Chinese characters and symbols in GB2312) have a display width of two units (occupying two character positions) and a height of one character row;
- **Half-width characters** (such as English letters, Arabic numerals, and ASCII punctuation) have a display width of one unit and the same height of one character row.

That is, Chinese characters and symbols in GB2312 encoding are full-width, while ASCII characters and English symbols (such as commas and periods) are usually half-width.

However, PC Screen Font 2 (PSF2) is a fixed-width bitmap font format and does not support characters of different widths and heights within a single font.
As a result:

- If all characters are displayed with a width of one unit: full-width characters show only the left half, and the right half is displayed as the [32nd character](#the-32nd-character) in the font;
- If all characters are displayed with a width of two units: all half-width characters fill two rows, but they are visually only one unit wide, resulting in [large gaps between two half-width characters](assets/preview-legacy.png).

Given the high difficulty of finding or designing "tall, narrow half-width monospaced Chinese character fonts" or "compatible full-width English letter fonts", the terminal version of Cengluan adopts four design approaches:

1. Stretch the width of all half-width characters to twice the original to eliminate the gap between two half-width characters and improve the readability of long half-width words.
   However, the readability of half-width paragraphs decreases.

   ![Half-width stretching approach preview](assets/preview-square.png)
   ![Half-width stretching approach in btop](assets/btop_new.png)

2. Display all half-width characters with integer scaling doubled, and stretch full-width characters vertically to twice the original height to eliminate the top and bottom gaps.
   This prioritizes the readability of half-width characters.

   ![Full-width stretching approach preview](assets/preview-tall.png)

3. Map all English letters, Arabic numerals, ASCII punctuation, and similar characters to full-width characters in the UTF-8 high range;
   as a result, the spacing between half-width characters is still slightly large, and the readability of long half-width words is lower.

   ![All-full-width approach preview](assets/preview-legacy.png)
   ![All-full-width approach in btop](assets/btop_old.png)

4. Display all half-width characters with integer scaling doubled, and display full-width characters at their original scale with top and bottom padding.

   ![Half-width scaling, full-width complement](assets/Half-width_characters_extended__full-width_characters_complemented.svg)
   ![Half-width scaling, full-width complement approach preview](assets/preview-legacy-wide.png)
   ![Half-width scaling, full-width complement approach in btop](assets/btop.png)

Although each full-width character is still separated on the right by a [32nd character](#the-32nd-character), Cengluan achieves a relatively balanced appearance overall.

### The 32nd Character

In the default font of Linux TTY, the 32nd character is `U+0020`, i.e., a space. This position is used to fill positions in the background where no character is present.

As of December 2, 2026, the kernel virtual terminal always treats full-width characters as two character cells.
If the printed character is determined to be full-width, after printing the first cell it runs:

```c
/* A space is printed in the second column */
tc = conv_uni_to_pc(vc, ' ');
```

That is, the second cell is hard-coded by the kernel to write the glyph of a space. This cannot be fixed at the font level.

## Get the Font

### Download

- [Download the latest release](https://github.com/PJ-568/font-cengluan/releases/latest)

### Build

1. Clone the repository:

   ```shellscript
   git clone https://github.com/PJ-568/font-cengluan.git
   cd font-cengluan
   ```

2. Install dependencies:

   ```shellscript
   pip install -r requirements.txt
   ```

3. Build the font:

   ```shellscript
   bash build.bash
   ```

   The build downloads the upstream fusion-pixel font, compiles `psftools`, and then calls `scripts/build_font.py` to generate four PSF2 variants and one BDF.

After building, `output/` contains:

| Product                                      | Cell  | Full-width glyphs       | Half-width glyphs               | Notes                                              |
| -------------------------------------------- | ----- | ----------------------- | ------------------------------- | -------------------------------------------------- |
| `cengluan.psfu.gz` (square)                  | 12×12 | 1:1 as-is               | left 6 columns, 2× horizontally | more content per screen                            |
| `cengluan-tall.psfu.gz` (tall)               | 12×24 | 2× vertically           | 2× both axes                    | looks good in some scenarios                       |
| `cengluan-legacy.psfu.gz` (legacy square)    | 12×12 | 1:1 as-is               | 1:1 as-is (full-width glyphs)   | 3.x look                                           |
| `cengluan-legacy-wide.psfu.gz` (legacy tall) | 12×24 | 1:1, vertically centred | 2× both axes                    | 3.x tall look                                      |
| `cengluan.bdf` (true double-width)           | 12×12 | 12px advance            | 6px advance                     | graphical terminals with dual-width bitmap support |

### Verification

```shellscript
python3 test/test_font.py
python3 scripts/font_metrics.py output/cengluan.psf output/cengluan-tall.psf \
  output/cengluan-legacy.psf output/cengluan-legacy-wide.psf
python3 scripts/preview_font.py output/cengluan-tall.psf output/preview-tall.png
```

## Using the Font

> Ensure the `setfont` command is version `2.6rc1` or higher.
> Versions before `2.6rc1` do not support fonts larger than 65535 bytes (≈64KB) before compression.
> After `2.6rc1`, this limit was raised to 4194304 bytes (≈4MB).
>
> Run `setfont -V` to check the version.

Place the `.psfu.gz` of the target variant into the `consolefonts` directory (located at `/usr/share/consolefonts/` in Debian, `/usr/share/kbd/consolefonts/` in Arch Linux), then run `setfont` with the corresponding file name.
For example, `setfont cengluan-tall` (tall) or `setfont cengluan` (square).
Use `setfont -d` to switch to a double-sized font.

## License

> Thanks to **[oldherl](https://github.com/oldherl)** for the forward-looking technical exploration project [syllazh](https://github.com/oldherl/syllazh/);
>
> Thanks to **[TakWolf](https://github.com/TakWolf)** and their team for providing the [fusion-pixel-font](https://github.com/TakWolf/fusion-pixel-font) font.

The script files `build.bash` and all files in `scripts/` in this repository follow the [GNU GENERAL PUBLIC LICENSE Version 3](LICENSE).
`original/references/pinyin_hanzi` in the `original/references/` directory follows the GNU Lesser General Public License (LGPL) 2.1, while other reference files follow the [Unlicense](original/references/LICENSE).

The font files generated by this project follow the [SIL OPEN FONT LICENSE Version 1.1](SIL-LICENSE), with the Reserved Font Name `cengluan`. The direct upstream fusion-pixel-font is released under OFL 1.1, which permits commercial use and redistribution but requires derivative fonts to keep the same license and not to use the upstream Reserved Font Names; the licenses of its component fonts (Ark Pixel, Cubic 11, Galmuri, etc.) are listed under [`FONT-LICENSE/`](FONT-LICENSE/).

## Contributing

Refer to the [Contribution Guide](CONTRIBUTING.md).
