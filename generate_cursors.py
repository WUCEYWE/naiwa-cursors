#!/usr/bin/env python3
"""从 1024px PNG 母版重新生成项目中的多尺寸 Windows .cur 文件。

用法：
    python generate_cursors.py
    python generate_cursors.py --check
    python generate_cursors.py --output /path/to/output
    python generate_cursors.py --force

设计：
- 读取 manifest.json 的 states / static_cur_sizes / hotspot_256
- 每个 .cur 包含 32/48/64/128/256 五档 32bpp 静态图像
- PNG 使用 LANCZOS 缩放到目标尺寸
- 每帧为 BITMAPINFOHEADER + BGRA XOR 位图 + 1bpp AND mask
- alpha == 0 的像素在 AND mask 中置 1
- 每档热点 = round(hotspot_256 * size / 256)
"""

from __future__ import annotations

import argparse
import json
import struct
import sys
from pathlib import Path

try:
    from PIL import Image
except ImportError:
    raise SystemExit(
        "缺少依赖 Pillow。请先安装：python -m pip install Pillow"
    ) from None


ROOT = Path(__file__).resolve().parent
MANIFEST_PATH = ROOT / "manifest.json"
MASTERS_DIR = ROOT / "cursor_assets" / "masters"
DEFAULT_SIZES = [32, 48, 64, 128, 256]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="从 PNG 母版和 manifest.json 生成多尺寸 Windows CUR 文件。"
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=ROOT,
        help="生成 .cur 的目录，默认是项目根目录。",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="只校验现有 .cur 的目录、尺寸、格式和热点，不写文件。",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="允许覆盖 --output 中已存在的 .cur 文件；--check 时忽略。",
    )
    parser.add_argument(
        "--sizes",
        default="",
        help="逗号分隔的自定义尺寸列表，例如 16,32,48,64,128,256。",
    )
    return parser.parse_args()


def parse_hotspot(value, size: int):
    """把 manifest 中基于 256 画布的热点换算到目标尺寸。"""
    if not isinstance(value, (list, tuple)) or len(value) != 2:
        raise ValueError(f"hotspot_256 必须是两个数字，实际为 {value!r}")

    result = []
    for component in value:
        if isinstance(component, bool) or not isinstance(component, (int, float)):
            raise ValueError(f"hotspot_256 含非数字：{value!r}")
        scaled = int(round(float(component) * size / 256.0))
        if not 0 <= scaled < 65536:
            raise ValueError(f"换算后的热点超出 16 位范围：{value!r} @ {size}")
        result.append(scaled)
    return result[0], result[1]


def make_and_mask(alpha: bytes, size: int) -> bytes:
    """alpha == 0 -> mask bit 1；每行按 4 字节对齐，位序 MSB 先。"""
    row_stride = ((size + 31) // 32) * 4
    mask = bytearray(row_stride * size)
    for y in range(size):
        row = alpha[y * size : (y + 1) * size]
        out_offset = y * row_stride
        for x, a in enumerate(row):
            if a == 0:
                mask[out_offset + (x >> 3)] |= 0x80 >> (x & 7)
    return bytes(mask)


def make_frame(image: Image.Image, size: int) -> bytes:
    """生成一帧：BITMAPINFOHEADER + BGRA XOR + AND mask。"""
    resized = image.resize((size, size), Image.Resampling.LANCZOS)
    rgba = resized.convert("RGBA")
    r, g, b, a = rgba.split()

    # 32bpp BMP 预期通道顺序为 BGRA，且扫描行自下而上。
    bgra = Image.merge("RGBA", (b, g, r, a))
    pixels = bgra.tobytes()
    xor = b"".join(
        pixels[y * size * 4 : (y + 1) * size * 4]
        for y in range(size - 1, -1, -1)
    )

    xor_size = size * size * 4
    and_mask = make_and_mask(a.tobytes(), size)
    image_size = xor_size + len(and_mask)

    # BITMAPINFOHEADER: size, width, height(XOR+AND), planes, bpp,
    # compression, image size, ppm x/y, colors used/important。
    header = struct.pack(
        "<IiiHHIIiiII",
        40,
        size,
        size * 2,
        1,
        32,
        0,
        image_size,
        0,
        0,
        0,
        0,
    )
    return header + xor + and_mask


def build_cursor(image: Image.Image, sizes: list[int], hotspot_256) -> bytes:
    frames = [make_frame(image, size) for size in sizes]

    header = struct.pack("<HHH", 0, 2, len(frames))
    offset = len(header) + 16 * len(frames)
    entries = bytearray()
    data = bytearray()

    for size, frame in zip(sizes, frames):
        hx, hy = parse_hotspot(hotspot_256, size)
        # 规范用 0 表示 256。
        width_byte = 0 if size == 256 else size
        height_byte = 0 if size == 256 else size
        entries.extend(
            struct.pack(
                "<BBBBHHII",
                width_byte,
                height_byte,
                0,
                0,
                hx,
                hy,
                len(frame),
                offset,
            )
        )
        data.extend(frame)
        offset += len(frame)

    return bytes(header) + bytes(entries) + bytes(data)


def parse_cursor(data: bytes):
    """解析 CUR 的目录和帧头，用于校验。"""
    if len(data) < 6:
        raise ValueError("文件太短，缺少 ICONDIR")
    reserved, cursor_type, count = struct.unpack_from("<HHH", data)
    if reserved != 0 or cursor_type != 2:
        raise ValueError(f"不是 CUR 文件：reserved={reserved}, type={cursor_type}")
    if len(data) < 6 + 16 * count:
        raise ValueError("目录项不完整")

    entries = []
    for i in range(count):
        (
            width_byte,
            height_byte,
            color_count,
            reserved_byte,
            hx,
            hy,
            bytes_in_res,
            image_offset,
        ) = struct.unpack_from("<BBBBHHII", data, 6 + 16 * i)

        width = 256 if width_byte == 0 else width_byte
        height = 256 if height_byte == 0 else height_byte
        if width != height:
            raise ValueError(f"第 {i} 帧不是正方形：{width}x{height}")
        if color_count != 0 or reserved_byte != 0:
            raise ValueError(f"第 {i} 帧的颜色数或保留字节不为 0")
        if image_offset + bytes_in_res > len(data):
            raise ValueError(f"第 {i} 帧数据越界")

        header = struct.unpack_from("<IiiHHIIiiII", data, image_offset)
        if header[:6] != (40, width, height * 2, 1, 32, 0):
            raise ValueError(f"第 {i} 帧位图头不符合 32bpp DIB 结构：{header[:6]}")

        expected_bytes = 40 + width * width * 4 + ((width + 31) // 32) * 4 * width
        if bytes_in_res != expected_bytes:
            raise ValueError(
                f"第 {i} 帧数据长度异常：实际 {bytes_in_res}，应为 {expected_bytes}"
            )

        entries.append((width, (hx, hy)))
    return entries


def load_manifest(sizes_arg: str):
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    states = manifest.get("states")
    if not isinstance(states, list) or not states:
        raise ValueError("manifest.json 缺少非空 states 数组")

    sizes = manifest.get("static_cur_sizes", DEFAULT_SIZES)
    if sizes_arg.strip():
        sizes = [int(part.strip()) for part in sizes_arg.split(",") if part.strip()]
    if not sizes or any(size <= 0 or size > 256 for size in sizes):
        raise ValueError("尺寸必须是 1 到 256 之间的整数")

    for state in states:
        for key in ("file", "master", "hotspot_256"):
            if key not in state:
                raise ValueError(f"manifest 条目缺少 {key}：{state!r}")
        master_path = MASTERS_DIR / state["master"]
        if not master_path.is_file():
            raise FileNotFoundError(f"找不到母版：{master_path}")
    return states, sizes


def main() -> int:
    args = parse_args()
    try:
        states, sizes = load_manifest(args.sizes)
    except (ValueError, FileNotFoundError, json.JSONDecodeError) as exc:
        print(f"读取配置失败：{exc}", file=sys.stderr)
        return 1

    output_dir = args.output.resolve()
    if not args.check:
        output_dir.mkdir(parents=True, exist_ok=True)

    failures = []
    for state in states:
        filename = state["file"]
        path = output_dir / filename
        try:
            if args.check:
                if not path.is_file():
                    raise FileNotFoundError(f"找不到 {path}")
                entries = parse_cursor(path.read_bytes())
                got_sizes = [size for size, _ in entries]
                if got_sizes != sizes:
                    raise ValueError(f"尺寸档位不符：{got_sizes} != {sizes}")
                for size, hotspot in entries:
                    expected = parse_hotspot(state["hotspot_256"], size)
                    if hotspot != expected:
                        raise ValueError(
                            f"{size}px 热点不符：{hotspot} != {expected}"
                        )
                print(f"OK   {filename}")
            else:
                if path.exists() and not args.force:
                    raise FileExistsError(
                        f"{path} 已存在；确认覆盖请加 --force"
                    )
                with Image.open(MASTERS_DIR / state["master"]) as source:
                    image = source.convert("RGBA")
                payload = build_cursor(image, sizes, state["hotspot_256"])
                path.write_bytes(payload)
                print(f"写入 {path} ({len(payload)} bytes)")
        except (OSError, ValueError, struct.error) as exc:
            failures.append(f"{filename}: {exc}")
            print(f"FAIL {filename}: {exc}", file=sys.stderr)

    if failures:
        print(f"\n完成，但有 {len(failures)} 个失败项。", file=sys.stderr)
        return 1

    action = "校验通过" if args.check else "生成完成"
    print(f"\n{action}：{len(states)} 个光标，尺寸 {sizes}。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
