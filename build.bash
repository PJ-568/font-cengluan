#!/bin/bash

path=$(pwd)

# 品牌名称，可通过第一个参数覆盖
if [ $# -ge 1 ]; then
  case "$1" in
    -h|--help)
      echo "用法: $0 [品牌名称]"
      echo "生成指定品牌的字体文件。"
      echo "如果不提供参数，默认使用 'cengluan'。"
      exit 0
      ;;
    *)
      brand="$1"
      ;;
  esac
else
  brand="cengluan"
fi

# 创建必要的目录
mkdir -p "$path/temp"
mkdir -p "$path/output"

# 检查字体包是否已经存在
if [ ! -f "$path/temp/fusion-pixel-12px-monospaced-zh_hans.bdf" ]; then
  # 下载 fusion-pixel-12px-monospaced-zh_hans 的压缩包
  download_url="https://github.com/TakWolf/fusion-pixel-font/releases/download/2026.11.10/fusion-pixel-font-12px-monospaced-bdf-v2026.11.10.zip"
  wget "$download_url" -O "$path/temp/font.zip"

  # 检查下载是否成功
  if [ $? -ne 0 ]; then
    echo "错误: 下载文件失败。"
    exit 1
  fi

  # 解压下载的压缩包到 $path/temp
  unzip "$path/temp/font.zip" -d "$path/temp"

  # 检查解压是否成功
  if [ $? -ne 0 ]; then
    echo "错误: 解压文件失败。"
    exit 1
  fi

  # 列出解压后的目录内容
  ls "$path/temp/"
else
  echo "字体包已存在，跳过下载和解压。"
fi

bdf="$path/temp/fusion-pixel-12px-monospaced-zh_hans.bdf"

# 生成方形变体（12×12）文本，供 txt2psf 转换
python3 "$path/scripts/build_font.py" --bdf "$bdf" --variant square --brand "$brand" --out "$path/output/$brand.txt"
if [ $? -ne 0 ]; then
  echo "错误: 生成方形变体失败。"
  exit 1
fi

# 生成瘦高变体（12×24）文本
python3 "$path/scripts/build_font.py" --bdf "$bdf" --variant tall --brand "$brand" --out "$path/output/$brand-tall.txt"
if [ $? -ne 0 ]; then
  echo "错误: 生成瘦高变体失败。"
  exit 1
fi

# 生成真双宽 BDF，供支持双宽位图的 GUI 终端使用
python3 "$path/scripts/build_font.py" --bdf "$bdf" --variant bdf --brand "$brand" --out "$path/output/$brand.bdf"
if [ $? -ne 0 ]; then
  echo "错误: 生成 BDF 失败。"
  exit 1
fi

# 生成传统方形方案（12×12，3.x 的全角映射）文本
python3 "$path/scripts/build_font.py" --bdf "$bdf" --variant legacy --brand "$brand" --out "$path/output/$brand-legacy.txt"
if [ $? -ne 0 ]; then
  echo "错误: 生成传统方形变体失败。"
  exit 1
fi

# 生成传统瘦高方案（12×24，3.x 的半角放大）文本
python3 "$path/scripts/build_font.py" --bdf "$bdf" --variant legacy-wide --brand "$brand" --out "$path/output/$brand-legacy-wide.txt"
if [ $? -ne 0 ]; then
  echo "错误: 生成传统瘦高变体失败。"
  exit 1
fi

# 检查 psftools 是否已经编译
if [ ! -f "$path/temp/psftools-1.0.14/tools/txt2psf" ]; then
  # 下载并编译 psftools
  wget https://www.seasip.info/Unix/PSF/psftools-1.0.14.tar.gz -O "$path/temp/psftools-1.0.14.tar.gz"
  tar -xf "$path/temp/psftools-1.0.14.tar.gz" -C "$path/temp/"
  cd "$path/temp/psftools-1.0.14" && \
  ./configure && \
  make
  if [ $? -ne 0 ]; then
    echo "错误: 下载并编译 psftools 失败。"
    exit 1
  fi
  cd "$path/"
else
  echo "psftools 已编译，跳过下载和编译。"
fi

# 将 txt 文件转换为 psf 文件
"$path/temp/psftools-1.0.14/tools/txt2psf" "$path/output/$brand.txt" "$path/output/$brand.psf"
if [ $? -ne 0 ]; then
  echo "错误: 转换方形变体失败。"
  exit 1
fi

"$path/temp/psftools-1.0.14/tools/txt2psf" "$path/output/$brand-tall.txt" "$path/output/$brand-tall.psf"
if [ $? -ne 0 ]; then
  echo "错误: 转换瘦高变体失败。"
  exit 1
fi

"$path/temp/psftools-1.0.14/tools/txt2psf" "$path/output/$brand-legacy.txt" "$path/output/$brand-legacy.psf"
if [ $? -ne 0 ]; then
  echo "错误: 转换传统方形变体失败。"
  exit 1
fi

"$path/temp/psftools-1.0.14/tools/txt2psf" "$path/output/$brand-legacy-wide.txt" "$path/output/$brand-legacy-wide.psf"
if [ $? -ne 0 ]; then
  echo "错误: 转换传统瘦高变体失败。"
  exit 1
fi

# psftools 1.0.14 的 txt2psf 只有 2000 字节行缓冲，一个字形的 Unicode 行超过约
# 181 个码位时会被静默截断。这里按同一份映射补齐 PSF2 的 Unicode 目录，位图仍由
# txt2psf 生成，避免「字段内全部字符映射到同一字形」的语义丢码位。
python3 "$path/scripts/build_font.py" --bdf "$bdf" --variant square --brand "$brand" --out "$path/output/$brand.psf" --patch-unicode
if [ $? -ne 0 ]; then
  echo "错误: 补齐方形变体的 Unicode 目录失败。"
  exit 1
fi

python3 "$path/scripts/build_font.py" --bdf "$bdf" --variant tall --brand "$brand" --out "$path/output/$brand-tall.psf" --patch-unicode
if [ $? -ne 0 ]; then
  echo "错误: 补齐瘦高变体的 Unicode 目录失败。"
  exit 1
fi

python3 "$path/scripts/build_font.py" --bdf "$bdf" --variant legacy --brand "$brand" --out "$path/output/$brand-legacy.psf" --patch-unicode
if [ $? -ne 0 ]; then
  echo "错误: 补齐传统方形变体的 Unicode 目录失败。"
  exit 1
fi

python3 "$path/scripts/build_font.py" --bdf "$bdf" --variant legacy-wide --brand "$brand" --out "$path/output/$brand-legacy-wide.psf" --patch-unicode
if [ $? -ne 0 ]; then
  echo "错误: 补齐传统瘦高变体的 Unicode 目录失败。"
  exit 1
fi

# 压缩 psf 文件
gzip -c "$path/output/$brand.psf" > "$path/output/$brand.psfu.gz"
gzip -c "$path/output/$brand-tall.psf" > "$path/output/$brand-tall.psfu.gz"
gzip -c "$path/output/$brand-legacy.psf" > "$path/output/$brand-legacy.psfu.gz"
gzip -c "$path/output/$brand-legacy-wide.psf" > "$path/output/$brand-legacy-wide.psfu.gz"

# 检查压缩是否成功
if [ $? -ne 0 ]; then
  echo "错误: 文件压缩失败。"
  exit 1
fi
