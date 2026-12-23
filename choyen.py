#!/usr/bin/env python3
"""5000兆円风格中文迷因图生成器（纯 Python，透明背景输出）。

Modified from pcrbot/5000choyen and poly000/5000choyen.
Copyright (C) 2022 poly000 and upstream pcrbot/5000choyen contributors.
Copyright (C) 2026 LadyTequila (modified on 2026-12-23: removed Rust/PyO3 wrapper and
numpy dependency, fixed text measurement/clipping/alpha compositing bugs, added
Chinese Bold/Black font defaults, alignment modes, and hard 0/255 alpha output).

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU Affero General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.

This program is distributed in the hope that it will be useful,
but WITHOUT ANY WARRANTY; without even the implied warranty of
MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
GNU Affero General Public License for more details.

You should have received a copy of the GNU Affero General Public License
along with this program.  If not, see <https://www.gnu.org/licenses/>.
"""

from __future__ import annotations

import argparse
import sys
from decimal import Decimal, ROUND_HALF_UP
from math import ceil, radians, tan
from pathlib import Path
from typing import Mapping, Sequence

from PIL import Image, ImageDraw, ImageFont


def get_res_dir() -> Path:
    """定位资源目录，同时兼容源码运行与 PyInstaller 打包后的目录结构。"""
    if getattr(sys, "frozen", False):
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            candidate = Path(meipass) / "res"
            if candidate.is_dir():
                return candidate
        return Path(sys.executable).resolve().parent / "res"
    return Path(__file__).resolve().parent / "res"


RES_DIR = get_res_dir()

DEFAULT_UPPER_FONT = RES_DIR / "NotoSansSC-Bold.ttf"
DEFAULT_LOWER_FONT = RES_DIR / "NotoSerifSC-Black.ttf"

DEFAULT_TOP_TEXT = "5000兆円"
DEFAULT_BOTTOM_TEXT = "欲しい!"
DEFAULT_HEIGHT = 750
DEFAULT_ANGLE = 25.0
VALID_ALIGNS = ("default", "left", "right")

ColorRGB = tuple[int, int, int]
GradientStops = Mapping[float, ColorRGB]
LayerSpec = tuple[tuple[int, int], int, str]

GRADIENTS: dict[str, dict[float, ColorRGB]] = {
    "downerSilver": {
        0.00: (0, 15, 36),
        0.10: (255, 255, 255),
        0.18: (55, 58, 59),
        0.25: (55, 58, 59),
        0.50: (200, 200, 200),
        0.75: (55, 58, 59),
        0.85: (25, 20, 31),
        0.91: (240, 240, 240),
        0.95: (166, 175, 194),
        1.00: (50, 50, 50),
    },
    "gold": {
        0.00: (253, 241, 0),
        0.25: (245, 253, 187),
        0.40: (255, 255, 255),
        0.75: (253, 219, 9),
        0.90: (127, 53, 0),
        1.00: (243, 196, 11),
    },
    "strokeRed": {
        0.00: (255, 100, 0),
        0.50: (123, 0, 0),
        0.51: (240, 0, 0),
        1.00: (5, 0, 0),
    },
    "red": {
        0.00: (230, 0, 0),
        0.50: (123, 0, 0),
        0.51: (240, 0, 0),
        1.00: (5, 0, 0),
    },
    "silver2": {
        0.00: (245, 246, 248),
        0.15: (255, 255, 255),
        0.35: (195, 213, 220),
        0.50: (160, 190, 201),
        0.51: (160, 190, 201),
        0.52: (196, 215, 222),
        1.00: (255, 255, 255),
    },
    "strokeNavy": {
        0.00: (16, 25, 58),
        0.03: (255, 255, 255),
        0.08: (16, 25, 58),
        0.20: (16, 25, 58),
        1.00: (16, 25, 58),
    },
}

SOLID_COLORS: dict[str, ColorRGB] = {
    "baseStrokeBlack": (0, 0, 0),
    "strokeBlack": (16, 25, 58),
    "strokeWhite": (221, 221, 221),
    "baseStrokeWhite": (255, 255, 255),
}

UPPER_LAYERS: tuple[LayerSpec, ...] = (
    ((4, 4), 22, "baseStrokeBlack"),
    ((4, 4), 20, "downerSilver"),
    ((0, 0), 16, "baseStrokeBlack"),
    ((0, 0), 9, "gold"),
    ((2, -3), 5, "baseStrokeBlack"),
    ((0, -3), 4, "baseStrokeWhite"),
    ((0, -3), 1, "strokeRed"),
    ((0, -3), 0, "red"),
)

LOWER_LAYERS: tuple[LayerSpec, ...] = (
    ((5, 2), 22, "baseStrokeBlack"),
    ((5, 2), 19, "downerSilver"),
    ((0, 0), 17, "strokeBlack"),
    ((0, 0), 8, "strokeWhite"),
    ((0, 0), 7, "strokeNavy"),
    ((0, -3), 0, "silver2"),
)

_RESAMPLE_BICUBIC = (
    Image.Resampling.BICUBIC if hasattr(Image, "Resampling") else Image.BICUBIC
)
_RESAMPLE_NEAREST = (
    Image.Resampling.NEAREST if hasattr(Image, "Resampling") else Image.NEAREST
)
_TRANSFORM_AFFINE = (
    Image.Transform.AFFINE if hasattr(Image, "Transform") else Image.AFFINE
)


def _round(value: float) -> int:
    return int(Decimal(str(value)).quantize(Decimal("0"), rounding=ROUND_HALF_UP))


def _load_font(
    font_path: str | Path, size: int, preferred_weight: str = "Black"
) -> ImageFont.FreeTypeFont:
    path = Path(font_path)
    if not path.is_file():
        raise FileNotFoundError(f"找不到字体文件: {path}")
    font = ImageFont.truetype(str(path), size)
    # 若用户传入可变字体，自动切换到指定字重
    try:
        names = font.get_variation_names()
        target = preferred_weight.encode("ascii")
        if target in names:
            font.set_variation_by_name(preferred_weight)
    except (AttributeError, OSError, ValueError):
        pass
    return font


def create_linear_gradient(
    steps: GradientStops,
    width: int,
    height: int,
    y_start: float,
    y_end: float,
) -> Image.Image:
    """沿垂直方向按精确行坐标生成 RGB 线性渐变底图，避免分段取整导致的黑边。"""
    sorted_items = sorted(steps.items(), key=lambda item: item[0])
    stops = [k for k, _ in sorted_items]
    colors = [v for _, v in sorted_items]
    last_idx = len(stops) - 1
    span = max(float(y_end - y_start), 1.0)

    column: list[ColorRGB] = []
    seg = 0
    for y in range(height):
        t = (y - y_start) / span
        if t <= stops[0]:
            column.append(colors[0])
            continue
        if t >= stops[last_idx]:
            column.append(colors[last_idx])
            continue
        while seg < last_idx - 1 and t > stops[seg + 1]:
            seg += 1
        s0, s1 = stops[seg], stops[seg + 1]
        ratio = (t - s0) / (s1 - s0) if s1 > s0 else 0.0
        c0, c1 = colors[seg], colors[seg + 1]
        column.append(
            (
                max(0, min(255, int(round(c0[0] + (c1[0] - c0[0]) * ratio)))),
                max(0, min(255, int(round(c0[1] + (c1[1] - c0[1]) * ratio)))),
                max(0, min(255, int(round(c0[2] + (c1[2] - c0[2]) * ratio)))),
            )
        )

    strip = Image.new("RGB", (1, height))
    strip.putdata(column)
    return strip.resize((width, height), resample=_RESAMPLE_NEAREST)


def _build_textures(
    names: Sequence[str],
    width: int,
    height: int,
    y_start: float,
    y_end: float,
) -> dict[str, Image.Image]:
    textures: dict[str, Image.Image] = {}
    for name in set(names):
        if name in GRADIENTS:
            textures[name] = create_linear_gradient(
                GRADIENTS[name], width, height, y_start, y_end
            )
        elif name in SOLID_COLORS:
            textures[name] = Image.new("RGB", (width, height), SOLID_COLORS[name])
        else:
            raise KeyError(f"未知的材质名称: {name}")
    return textures


def _tilt_image(img: Image.Image, angle: float) -> Image.Image:
    """沿水平方向施加仿射错切（正角度向右上方倾斜）。"""
    if angle == 0:
        return img
    if abs(angle) >= 60:
        raise ValueError("倾斜角度绝对值必须小于 60 度")

    shear = tan(radians(angle))
    dist = img.height * abs(shear)
    extra_w = ceil(dist)
    out_w = img.width + extra_w

    if shear > 0:
        # 顶边向右平移 dist，底边留在 x=0
        matrix = (1.0, shear, -dist, 0.0, 1.0, 0.0)
    else:
        # 顶边留在 x=0，底边向右平移 dist
        matrix = (1.0, shear, 0.0, 0.0, 1.0, 0.0)

    expanded = Image.new("RGBA", (out_w, img.height), (0, 0, 0, 0))
    expanded.paste(img, (0, 0))
    return expanded.transform(
        expanded.size, _TRANSFORM_AFFINE, matrix, resample=_RESAMPLE_BICUBIC
    )


def _layout_chars(
    text: str, font: ImageFont.FreeTypeFont, tracking_px: int
) -> list[tuple[str, int]]:
    """计算逐字符横向偏移位置，用于为粗描边汉字增加微调字距。"""
    positions: list[tuple[str, int]] = []
    cursor_x = 0.0
    for ch in text:
        positions.append((ch, _round(cursor_x)))
        cursor_x += font.getlength(ch) + tracking_px
    return positions


def _measure_text_bbox(
    draw: ImageDraw.ImageDraw,
    origin: tuple[int, int],
    text: str,
    font: ImageFont.FreeTypeFont,
    stroke_width: int,
    char_positions: Sequence[tuple[str, int]] | None,
) -> tuple[float, float, float, float] | None:
    ox, oy = origin
    if char_positions is None:
        bx0, by0, bx1, by1 = draw.textbbox(
            (ox, oy), text, font=font, stroke_width=stroke_width
        )
        return (bx0, by0, bx1, by1) if (bx1 > bx0 and by1 > by0) else None

    min_x = float("inf")
    min_y = float("inf")
    max_x = float("-inf")
    max_y = float("-inf")
    for ch, cx in char_positions:
        if not ch.strip():
            continue
        bx0, by0, bx1, by1 = draw.textbbox(
            (ox + cx, oy), ch, font=font, stroke_width=stroke_width
        )
        if bx1 > bx0 and by1 > by0:
            min_x = min(min_x, bx0)
            min_y = min(min_y, by0)
            max_x = max(max_x, bx1)
            max_y = max(max_y, by1)
    if max_x <= min_x or max_y <= min_y:
        return None
    return (min_x, min_y, max_x, max_y)


def _draw_text(
    draw: ImageDraw.ImageDraw,
    origin: tuple[int, int],
    text: str,
    font: ImageFont.FreeTypeFont,
    stroke_width: int,
    char_positions: Sequence[tuple[str, int]] | None,
) -> None:
    ox, oy = origin
    if char_positions is None:
        draw.text((ox, oy), text, font=font, fill=255, stroke_width=stroke_width)
        return
    for ch, cx in char_positions:
        if not ch.strip():
            continue
        draw.text((ox + cx, oy), ch, font=font, fill=255, stroke_width=stroke_width)


def _render_line(
    text: str,
    font: ImageFont.FreeTypeFont,
    layers: Sequence[LayerSpec],
    scale: float,
    angle: float,
    tracking_em: float = 0.0,
) -> Image.Image:
    """渲染单行立体金属描边文字，并按实际字形边界自适应画布与渐变位置。"""
    dummy_draw = ImageDraw.Draw(Image.new("L", (1, 1), 0))
    char_positions = (
        _layout_chars(text, font, _round(font.size * tracking_em))
        if tracking_em > 0 and len(text) > 1
        else None
    )

    scaled_layers: list[tuple[int, int, int, str]] = []
    min_x = float("inf")
    min_y = float("inf")
    max_x = float("-inf")
    max_y = float("-inf")

    for (dx, dy), stroke, texture_name in layers:
        s_dx = _round(dx * scale)
        s_dy = _round(dy * scale)
        s_stroke = max(0, _round(stroke * scale))
        scaled_layers.append((s_dx, s_dy, s_stroke, texture_name))

        bbox = _measure_text_bbox(
            dummy_draw, (s_dx, s_dy), text, font, s_stroke, char_positions
        )
        if bbox is not None:
            bx0, by0, bx1, by1 = bbox
            min_x = min(min_x, bx0)
            min_y = min(min_y, by0)
            max_x = max(max_x, bx1)
            max_y = max(max_y, by1)

    if max_x <= min_x or max_y <= min_y:
        raise ValueError(f"无法渲染空白文本: {text!r}")

    pad = max(12, _round(16 * scale))
    canvas_w = int(ceil(max_x - min_x)) + 2 * pad
    canvas_h = int(ceil(max_y - min_y)) + 2 * pad
    origin_x = pad - int(min_x)
    origin_y = pad - int(min_y)

    # 根据主填充层（无描边）的实际墨迹垂直范围对齐金属渐变，避免不同字体基线差异导致色带偏移
    fill_dx, fill_dy, _, _ = scaled_layers[-1]
    fill_bbox = _measure_text_bbox(
        dummy_draw,
        (origin_x + fill_dx, origin_y + fill_dy),
        text,
        font,
        0,
        char_positions,
    )
    assert fill_bbox is not None
    _, fy0, _, fy1 = fill_bbox
    glyph_h = max(1, fy1 - fy0)
    grad_y_start = fy0 - 0.05 * glyph_h
    grad_y_end = fy1 + 0.08 * glyph_h

    textures = _build_textures(
        [name for _, _, _, name in scaled_layers],
        canvas_w,
        canvas_h,
        grad_y_start,
        grad_y_end,
    )

    canvas: Image.Image | None = None
    for s_dx, s_dy, s_stroke, texture_name in scaled_layers:
        mask = Image.new("L", (canvas_w, canvas_h), 0)
        _draw_text(
            ImageDraw.Draw(mask),
            (origin_x + s_dx, origin_y + s_dy),
            text,
            font,
            s_stroke,
            char_positions,
        )
        # 直接使用 putalpha 保持直通 RGBA，避免 paste 透明底造成的暗边发灰
        layer = textures[texture_name].copy()
        layer.putalpha(mask)
        if canvas is None:
            canvas = layer
        else:
            canvas.alpha_composite(layer)

    assert canvas is not None
    tilted = _tilt_image(canvas, angle)
    bbox = tilted.getbbox()
    if bbox is None:
        raise ValueError(f"渲染结果为空: {text!r}")
    return tilted.crop(bbox)


def _harden_alpha(img: Image.Image, threshold: int = 128) -> Image.Image:
    """将透明通道二值化为纯 0/255，彻底去除外边缘半透明像素。"""
    r, g, b, a = img.split()
    hard_a = a.point(lambda v: 255 if v >= threshold else 0)
    zero = Image.new("L", img.size, 0)
    return Image.merge(
        "RGBA",
        (
            Image.composite(r, zero, hard_a),
            Image.composite(g, zero, hard_a),
            Image.composite(b, zero, hard_a),
            hard_a,
        ),
    )


def generate_image(
    top: str = DEFAULT_TOP_TEXT,
    bottom: str = DEFAULT_BOTTOM_TEXT,
    *,
    height: int = DEFAULT_HEIGHT,
    align: str = "default",
    subset: int = 250,
    angle: float = DEFAULT_ANGLE,
    padding: int = 50,
    line_gap: int | None = None,
    upper_font_path: str | Path = DEFAULT_UPPER_FONT,
    lower_font_path: str | Path = DEFAULT_LOWER_FONT,
) -> Image.Image:
    """生成透明背景（RGBA）的 5000兆円 风格迷因图。"""
    if height <= 0:
        raise ValueError("height 必须为正整数")
    if align not in VALID_ALIGNS:
        raise ValueError(f"align 必须是 {VALID_ALIGNS} 之一，当前值: {align!r}")
    if padding < 0:
        raise ValueError("padding 不能为负数")

    has_top = bool(top and top.strip())
    has_bottom = bool(bottom and bottom.strip())
    if not has_top and not has_bottom:
        raise ValueError("上排和下排文字不能同时为空")

    scale = height / 500.0
    font_size = max(12, _round(160 * scale))
    pad_px = _round(padding * scale)

    top_img = (
        _render_line(
            top,
            _load_font(upper_font_path, font_size, preferred_weight="Bold"),
            UPPER_LAYERS,
            scale,
            angle,
            tracking_em=0.04,
        )
        if has_top
        else None
    )
    bottom_img = (
        _render_line(
            bottom,
            _load_font(lower_font_path, font_size, preferred_weight="Black"),
            LOWER_LAYERS,
            scale,
            angle,
        )
        if has_bottom
        else None
    )

    if top_img is not None and bottom_img is not None:
        gap_px = _round(18 * scale) if line_gap is None else _round(line_gap * scale)
        subset_px = _round(subset * scale)
        top_w, top_h = top_img.size
        bot_w, bot_h = bottom_img.size

        if align == "left":
            top_x = 0
            bottom_x = 0
            content_w = max(top_w, bot_w)
        elif align == "right":
            content_w = max(top_w, bot_w)
            top_x = content_w - top_w
            bottom_x = content_w - bot_w
        else:
            top_x = 0
            if top_w > bot_w + subset_px:
                bottom_x = top_w - bot_w
            else:
                bottom_x = min(subset_px, _round(top_w * 0.7))
            content_w = max(top_w, bottom_x + bot_w)

        content_h = max(top_h, top_h + gap_px + bot_h)

        final_img = Image.new(
            "RGBA", (content_w + 2 * pad_px, content_h + 2 * pad_px), (0, 0, 0, 0)
        )
        final_img.alpha_composite(top_img, (pad_px + top_x, pad_px))
        final_img.alpha_composite(bottom_img, (pad_px + bottom_x, pad_px + top_h + gap_px))
        return _harden_alpha(final_img)

    single = top_img if top_img is not None else bottom_img
    assert single is not None
    final_img = Image.new(
        "RGBA", (single.width + 2 * pad_px, single.height + 2 * pad_px), (0, 0, 0, 0)
    )
    final_img.alpha_composite(single, (pad_px, pad_px))
    return _harden_alpha(final_img)


def save_image(
    top: str = DEFAULT_TOP_TEXT,
    bottom: str = DEFAULT_BOTTOM_TEXT,
    output_path: str | Path = "output.png",
    **kwargs,
) -> Path:
    """生成并保存透明背景迷因图。"""
    out = Path(output_path)
    if out.suffix.lower() in {".jpg", ".jpeg", ".bmp"}:
        raise ValueError(f"透明背景图片不支持保存为 {out.suffix} 格式，请使用 .png 或 .webp")
    if out.parent and not out.parent.exists():
        out.parent.mkdir(parents=True, exist_ok=True)

    img = generate_image(top=top, bottom=bottom, **kwargs)
    img.save(out)
    return out


# 兼容旧函数名
genImage = generate_image
genImage_to = save_image


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="5000兆元风格中文迷因图生成器（透明背景 PNG 输出）"
    )
    parser.add_argument(
        "top",
        nargs="?",
        default=DEFAULT_TOP_TEXT,
        help=f"上排红金文字（默认: {DEFAULT_TOP_TEXT}）",
    )
    parser.add_argument(
        "bottom",
        nargs="?",
        default=DEFAULT_BOTTOM_TEXT,
        help=f"下排银蓝文字（默认: {DEFAULT_BOTTOM_TEXT}）",
    )
    parser.add_argument(
        "-o",
        "--output",
        default="output.png",
        help="输出文件路径（默认: output.png，需支持透明通道如 .png / .webp）",
    )
    parser.add_argument(
        "--height",
        type=int,
        default=DEFAULT_HEIGHT,
        help=f"基准渲染高度（默认: {DEFAULT_HEIGHT}，对应字号 240px，等比缩放描边与间距）",
    )
    parser.add_argument(
        "--align",
        choices=VALID_ALIGNS,
        default="default",
        help="两行文字对齐方式: default（默认错开）/ left（左对齐）/ right（右对齐）",
    )
    parser.add_argument(
        "--subset",
        type=int,
        default=250,
        help="下排文字相对上排的基准右移像素（默认: 250）",
    )
    parser.add_argument(
        "--angle",
        type=float,
        default=DEFAULT_ANGLE,
        help=f"文字倾斜角度，范围 (-60, 60)（默认: {DEFAULT_ANGLE}）",
    )
    parser.add_argument(
        "--padding",
        type=int,
        default=50,
        help="输出图像四周留白像素（默认: 50）",
    )
    parser.add_argument(
        "--line-gap",
        type=int,
        default=None,
        help="上下排文字间距像素（默认按基准高度自动计算）",
    )
    parser.add_argument(
        "--upper-font",
        default=str(DEFAULT_UPPER_FONT),
        help="自定义上排字体路径",
    )
    parser.add_argument(
        "--lower-font",
        default=str(DEFAULT_LOWER_FONT),
        help="自定义下排字体路径",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_arg_parser()
    args = parser.parse_args(argv)
    out = save_image(
        top=args.top,
        bottom=args.bottom,
        output_path=args.output,
        height=args.height,
        align=args.align,
        subset=args.subset,
        angle=args.angle,
        padding=args.padding,
        line_gap=args.line_gap,
        upper_font_path=args.upper_font,
        lower_font_path=args.lower_font,
    )
    print(f"已生成: {out.resolve()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
