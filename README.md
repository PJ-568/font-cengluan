# ![演示](assets/display.png)

> [ENGLISH](README.en.md) | 简体中文

## font-cengluan（层峦字体）

cengluan 是一个为 Linux 设计的中文 TTY 字体，旨在在不安装诸如 [cjktty](https://github.com/zhmars/cjktty-patches) 等内核补丁，
且不安装 [kmscon](http://www.freedesktop.org/wiki/Software/kmscon)、[fbterm](https://salsa.debian.org/debian/fbterm)
或 [zhcon](https://zhcon.sourceforge.net/) 等第三方软件的环境下仅在字体层面提供 TTY 中文显示支持。

本项目的灵感来源自 [syllazh](https://github.com/oldherl/syllazh/) 字体，并在其基础上做了多项显示优化。

### 表音文字

在使用本字体时，您可能注意到——读音相近的汉字会被统一显示为同一个汉字，如：“用永勇拥擁涌湧咏詠蛹雍踊庸踴泳”中的任意一个汉字会被会统一显示为“用”。

这是因为 Linux TTY 上的字体一般用 kbd 软件包的 setfont 工具更换。
它最多支持 512 个字形（glyph），但单个字形可以映射到多个 Unicode 码位。
因此，层峦字体将所有忽略声调的音节相同的汉字都会被映射到同一个字形上，以实现在有限字形数下的汉字显示。

### 终端图形程序显示优化

本字体还针对终端部分常用的图形符号进行优化映射，使其更适合终端使用。
下面分别是原符号、优化前（无法正常显示）和优化后的部分字符显示示例：

```plaintext
┌───┬───┐   ?????????   r---T---7
│   │   │   ?   ?   ?   |   |   |
├───┼───┤   ?????????   ├---+---┤
│   │   │   ?   ?   ?   |   |   |
└───┴───┘   ?????????   L---┴---J
```

其中，`┌` 被映射为字母 `r`，`┬` 被映射为字母 `T`，`┘` 被映射为字母 `J` 等。
此类映射在尽量不占用更多字形的情况下最大程度地改善了显示效果（:-D）。

### 字宽显示优化

在常规情景的文本显示中：

- **全角字符**（如 GB2312 中的汉字和中文符号）的显示宽度为二个单位（占用两个字符位置），高度为一个字符行；
- **半角字符**（如英文字母、阿拉伯数字、ASCII 标点符号）的显示宽度为一个单位，高度同为一个字符行。

也就是说：GB2312 编码中的汉字和中文符号为全角，而 ASCII 字符和英文符号（如逗号、句点）通常为半角。

然而，PC Screen Font 2（PSF2）是一个固定宽度的位图字体格式，不支持在单个字体中存在不同宽高的字符。
导致，若：

- 所有字符以宽一个单位显示：全角字符仅显示左半截，右半截显示为字体中的[第三十二个字符](#第三十二个字符)；
- 所有字符以宽二个单位显示：所有半角字符占满两行，但视觉宽仅一单位，导致[两个半角字符间有大空隙](assets/preview-legacy.png)。

鉴于寻找和设计“瘦高半角等宽汉字等字体”或“适配的全角英文字母等字体”的高难度，层峦字体的终端版本采取四种设计方案：

1. 将所有的半角字符宽度拉伸至原先的两倍以消除两个半角字符间的空隙，改善长半角字符单词的可读性。
   但半角字符段落的可读性降低。

   ![半角拉伸方案演示](assets/preview-square.png)
   ![半角拉伸方案在 btop 下的表现](assets/btop_new.png)

2. 将所有半角字符整数缩放二倍显示，全角字符高度拉伸至原先的两倍以消除上下空位。
   优先保全了半角字符的可读性。

   ![全角拉伸方案演示](assets/preview-tall.png)

3. 将所有英文字母、阿拉伯数字、ASCII 标点符号等字映射为 UTF-8 高位的全角字符；
   结果半角字符之间的间隔仍略大，长半角字符单词的可读性较低。

   ![全全角方案演示](assets/preview-legacy.png)
   ![全全角方案在 btop 下的表现](assets/btop_old.png)

4. 将所有半角字符整数缩放二倍显示，全角字符在补全上下空位的情况下以原缩放比例显示。

   ![半角放大、全角补全](assets/Half-width_characters_extended__full-width_characters_complemented.svg)
   ![半角放大、全角补全方案演示](assets/preview-legacy-wide.png)
   ![半角放大、全角补全方案在 btop 下的表现](assets/btop.png)

虽每个全角字符右侧仍被一个[第三十二个字符](#第三十二个字符)隔开，层峦字体在总体视觉上达到相对平衡。

### 第三十二个字符

Linux TTY 默认字体中的第三十二个字符为 `U+0020`，即空格。这个位置的字符被用来填充背景中没有字符的位置。

截止 2026 年 12 月 2 日，内核的虚拟终端把全角字符固定视为两个字符单元。
若判断所打印的字符是全角，在打印完第一个单元后执行：

```c
/* A space is printed in the second column */
tc = conv_uni_to_pc(vc, ' ');
```

也就是说，第二个单元由内核硬编码写入空格的字形。无法在字体层做修复。

## 获取字体

### 下载

- [下载最新版本](https://github.com/PJ-568/font-cengluan/releases/latest)

### 构建

1. 克隆仓库：

   ```shellscript
   git clone https://github.com/PJ-568/font-cengluan.git
   cd font-cengluan
   ```

2. 安装依赖项：

   ```shellscript
   pip install -r requirements.txt
   ```

3. 构建字体：

   ```shellscript
   bash build.bash
   ```

   构建过程会下载上游 fusion-pixel 字体、编译 `psftools`，再调用 `scripts/build_font.py` 生成四种 PSF2 方案与一个 BDF。

构建完成后，`output/` 中会有：

| 产物                                       | 单元  | 全角字形      | 半角字形                 | 特点                   |
| ------------------------------------------ | ----- | ------------- | ------------------------ | ---------------------- |
| `cengluan.psfu.gz`（方形）                 | 12×12 | 1:1 原样      | 左侧 6 列横向 2 倍       | 同屏信息较多           |
| `cengluan-tall.psfu.gz`（瘦高）            | 12×24 | 纵向 2 倍     | 横向、纵向各 2 倍        | 部分场景下观感好       |
| `cengluan-legacy.psfu.gz`（传统方形）      | 12×12 | 1:1 原样      | 1:1 原样（显示全角字形） | 3.x 旧观感             |
| `cengluan-legacy-wide.psfu.gz`（传统瘦高） | 12×24 | 1:1，垂直居中 | 横向、纵向各 2 倍        | 3.x 旧瘦高观感         |
| `cengluan.bdf`（真双宽）                   | 12×12 | 字宽 12       | 字宽 6                   | 支持双宽位图的图形终端 |

### 验证

```shellscript
python3 test/test_font.py
python3 scripts/font_metrics.py output/cengluan.psf output/cengluan-tall.psf \
  output/cengluan-legacy.psf output/cengluan-legacy-wide.psf
python3 scripts/preview_font.py output/cengluan-tall.psf output/preview-tall.png
```

## 使用字体

> 请确保 `setfont` 命令的版本为 `2.6rc1` 或更高。
> 此版本之前的 setfont 不支持压缩前大于 65535 字节（约 64KB）的字体。
> 在 `2.6rc1` 之后，上述限制放宽到了 4194304 字节（约 4MB）。
>
> 执行 `setfont -V` 以检查版本。

将目标方案的 `.psfu.gz` 放入 `consolefonts` 目录下（在 Debian 中位于 `/usr/share/consolefonts/`、在 Arch Linux 中位于 `/usr/share/kbd/consolefonts/`），再执行 `setfont` 加对应文件名。
例如 `setfont cengluan-tall`（瘦高）或 `setfont cengluan`（方形）。
用 `setfont -d` 可切换到两倍大小的字体。

## 许可协议

> 感谢 **[oldherl](https://github.com/oldherl)** 的前瞻技术探索项目 [syllazh](https://github.com/oldherl/syllazh/)；
>
> 感谢 **[TakWolf](https://github.com/TakWolf)** 及其团队提供的 [fusion-pixel-font](https://github.com/TakWolf/fusion-pixel-font) 字体。

本仓库中的脚本文件 `build.bash` 和 `scripts/` 中的所有文件遵循 [GNU GENERAL PUBLIC LICENSE Version 3 许可协议](LICENSE)，
`original/references/` 目录下的 `original/references/pinyin_hanzi` 遵循 GNU Lesser General Public License (LGPL) 2.1，其余参照文件遵循 [Unlicense 许可协议](original/references/LICENSE)。

本项目生成的字体文件遵循 [SIL OPEN FONT LICENSE Version 1.1 许可协议](SIL-LICENSE)，保留字体名为 `cengluan`。直接上游 fusion-pixel-font 以 OFL 1.1 发布，允许商用与再分发，但要求衍生字体沿用同一许可、且不得使用上游的保留字体名；其组成字体的许可（Ark Pixel、Cubic 11、Galmuri 等）详见 [`FONT-LICENSE/`](FONT-LICENSE/) 下文件。

## 做出贡献

请参照[贡献指北](CONTRIBUTING.md)。
