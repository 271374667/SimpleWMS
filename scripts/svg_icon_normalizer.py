"""svg_icon_normalizer.py

归一化 SVG 图标文件，使可见内容填满统一的目标尺寸，
消除不一致的留白，避免图标看起来大小不一。

用法（命令行，默认处理当前项目的 ``assets/images/icons``）：
    uv run python scripts/svg_icon_normalizer.py [folder] [--size 24] [--padding 0.02] [--no-recursive]

用法（API）：
    from scripts.svg_icon_normalizer import normalize_svg_icons
    normalize_svg_icons("assets/images/icons", target_size=24, padding_ratio=0.02)
"""
from __future__ import annotations

import argparse
import math
import re
import sys
from pathlib import Path
from typing import Callable, List, Optional, Sequence, Tuple
from xml.etree import ElementTree as ET

ROOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_ICON_DIR = ROOT_DIR / "assets" / "images" / "icons"
DEFAULT_ICON_SIZE = 24.0
# 只保留极窄的抗锯齿安全边距，使内容占画布约 96%，小尺寸渲染时不会显得偏小
DEFAULT_PADDING_RATIO = 0.02

# ---------------------------------------------------------------------------
# 公开 API
# ---------------------------------------------------------------------------

def normalize_svg_icons(
    folder: str,
    target_size: float = DEFAULT_ICON_SIZE,
    padding_ratio: float = DEFAULT_PADDING_RATIO,
    recursive: bool = True,
) -> None:
    """遍历 *folder* 下的所有 SVG 文件并归一化其视觉尺寸。

    计算每个图标实际绘制内容的最小包围矩形，然后调整 SVG 的 ``viewBox``，
    使内容居中并缩放到 ``target_size`` x ``target_size`` 像素，四周留白均匀。

    Args:
        folder:        包含 SVG 图标文件的目录。
        target_size:   最终 SVG 的输出像素尺寸（宽 = 高）。
        padding_ratio: 每侧留白占 target_size 的比例。
                       默认 0.02 表示每侧留白 2%，内容约占 96%。
        recursive:     为 True 时同时处理子目录中的 SVG。
    """
    folder_path = Path(folder)
    if not folder_path.is_dir():
        raise NotADirectoryError(f"Not a directory: {folder}")

    pattern = "**/*.svg" if recursive else "*.svg"
    svg_files = sorted(folder_path.glob(pattern))

    if not svg_files:
        print(f"No SVG files found in {folder}")
        return

    success = skipped = 0
    for svg_file in svg_files:
        try:
            if _normalize_single(svg_file, target_size, padding_ratio):
                print(f"  [ok]    {svg_file.name}")
                success += 1
            else:
                print(f"  [skip]  {svg_file.name}  — no drawable content detected")
                skipped += 1
        except Exception as exc:
            print(f"  [error] {svg_file.name}  — {exc}")
            skipped += 1

    print(f"\nDone: {success} normalized, {skipped} skipped.")


# ---------------------------------------------------------------------------
# 内部：归一化单个文件
# ---------------------------------------------------------------------------

def _normalize_single(path: Path, target_size: float, padding_ratio: float) -> bool:
    """归一化单个 SVG 文件，使可见内容居中并缩放填满目标尺寸。

    解析 SVG 并计算绘制内容的包围盒，取包围盒最大边长作为统一尺度，结合留白比例
    反推完整 viewBox，使图标的可见内容占满目标尺寸的绝大部分；随后设置 width、height
    与新 viewBox 并移除 preserveAspectRatio，最后写回文件。

    Args:
        path: 待处理的 SVG 文件路径。
        target_size: 输出 SVG 的像素宽高。
        padding_ratio: 每侧留白占目标尺寸的比例。

    Returns:
        检测到可绘制内容并成功写回时返回 True，否则返回 False。

    Note:
        不使用包围盒对角线缩放，否则正方形图标的内容边长会缩小到画布的约 57%，
        在 16px 等小尺寸渲染时明显偏小；按最大边长适配并把默认留白降到 0.02，
        既保持视觉占比约 96%，又留出极窄的抗锯齿安全边距。
    """
    _register_namespaces()
    tree = ET.parse(path)
    root = tree.getroot()

    bbox = _content_bbox(root)
    if bbox is None:
        return False

    xmin, ymin, xmax, ymax = bbox
    cw = xmax - xmin
    ch = ymax - ymin
    if cw <= 0 or ch <= 0:
        return False

    cx = (xmin + xmax) / 2
    cy = (ymin + ymax) / 2
    # 取内容包围盒的最大边长作为适配尺度，保证图标可见内容占满固定比例，
    # 避免按对角线缩放时正方形图标被缩得过小。
    max_dim = max(cw, ch)

    content_fraction = 1.0 - 2.0 * padding_ratio
    total = max_dim / content_fraction

    vb_x = cx - total / 2
    vb_y = cy - total / 2

    root.set("width", _f(target_size))
    root.set("height", _f(target_size))
    root.set("viewBox", f"{_f(vb_x)} {_f(vb_y)} {_f(total)} {_f(total)}")
    root.attrib.pop("preserveAspectRatio", None)

    tree.write(str(path), encoding="unicode", xml_declaration=False)
    return True


def _register_namespaces() -> None:
    for prefix, uri in [
        ("", "http://www.w3.org/2000/svg"),
        ("xlink", "http://www.w3.org/1999/xlink"),
    ]:
        ET.register_namespace(prefix, uri)


def _f(v: float) -> str:
    s = f"{v:.6f}".rstrip("0").rstrip(".")
    return "0" if s in ("", "-0") else s


# ---------------------------------------------------------------------------
# 包围盒计算
# ---------------------------------------------------------------------------

_BBox = Tuple[float, float, float, float]
_Pts = List[Tuple[float, float]]
_Updater = Callable[[_Pts], None]


def _content_bbox(root) -> Optional[_BBox]:
    """计算 SVG 根元素下所有可绘制内容的包围盒。

    递归遍历元素树，跳过 defs，对每个图形元素按变换矩阵计算角点并更新
    全局最小/最大值；未找到任何有限坐标时返回 None。

    Args:
        root: SVG 文档的根元素。

    Returns:
        ``(xmin, ymin, xmax, ymax)`` 四元组，无内容时为 None。
    """
    xmin = ymin = math.inf
    xmax = ymax = -math.inf

    def update(pts: _Pts) -> None:
        nonlocal xmin, ymin, xmax, ymax
        for x, y in pts:
            if math.isfinite(x) and math.isfinite(y):
                xmin = min(xmin, x)
                ymin = min(ymin, y)
                xmax = max(xmax, x)
                ymax = max(ymax, y)

    _walk(root, _IDENTITY, update)
    return None if math.isinf(xmin) else (xmin, ymin, xmax, ymax)


def _walk(elem, tf: "_Matrix", update: _Updater) -> None:
    """递归遍历 SVG 元素树并将各图形元素角点交给回调更新。

    跳过 defs 子树；把当前元素的 transform 与父级矩阵合成后按 local tag
    分派到对应处理函数，再以合成后的矩阵递归处理所有子元素。

    Args:
        elem: 当前遍历到的 SVG 元素。
        tf: 父级累积的仿射变换矩阵。
        update: 接收角点列表以更新包围盒的回调函数。
    """
    tag = _local_tag(elem.tag)

    if tag == "defs":
        return

    local_tf = _parse_transform(elem.get("transform", ""))
    # SVG：父变换在本地变换之后应用
    # world_coord = parent_tf * local_tf * point
    tf = _compose(local_tf, tf)

    handler = _HANDLERS.get(tag)
    if handler is not None:
        handler(elem, tf, update)

    for child in elem:
        _walk(child, tf, update)


# ---------------------------------------------------------------------------
# 仿射变换计算
#
#  矩阵存储为 (a, b, c, d, e, f)：
#    | a  c  e |
#    | b  d  f |    ->   x' = a*x + c*y + e
#    | 0  0  1 |         y' = b*x + d*y + f
# ---------------------------------------------------------------------------

_Matrix = Tuple[float, float, float, float, float, float]
_IDENTITY: _Matrix = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)


def _apply(m: _Matrix, x: float, y: float) -> Tuple[float, float]:
    a, b, c, d, e, f = m
    return a * x + c * y + e, b * x + d * y + f


def _compose(m1: _Matrix, m2: _Matrix) -> _Matrix:
    """返回先应用 *m1*、再应用 *m2* 的矩阵（即 m2 * m1）。"""
    a1, b1, c1, d1, e1, f1 = m1
    a2, b2, c2, d2, e2, f2 = m2
    return (
        a2 * a1 + c2 * b1,
        b2 * a1 + d2 * b1,
        a2 * c1 + c2 * d1,
        b2 * c1 + d2 * d1,
        a2 * e1 + c2 * f1 + e2,
        b2 * e1 + d2 * f1 + f2,
    )


_TF_RE = re.compile(
    r"(matrix|translate|scale|rotate|skewX|skewY)\s*\(([^)]*)\)",
    re.IGNORECASE,
)


def _parse_transform(s: str) -> _Matrix:
    m = _IDENTITY
    for match in _TF_RE.finditer(s):
        func = match.group(1).lower()
        args = [float(v) for v in re.split(r"[\s,]+", match.group(2).strip()) if v]
        m = _compose(m, _tf_to_matrix(func, args))
    return m


def _tf_to_matrix(func: str, args: List[float]) -> _Matrix:
    """解析单个 SVG transform 函数并返回对应的仿射变换矩阵。

    支持 matrix、translate、scale、rotate（含绕指定中心旋转）、skewX 与
    skewY；参数个数不足时按 SVG 默认值补齐，未知函数返回单位矩阵。

    Args:
        func: 小写的变换函数名。
        args: 该函数已解析为浮点的参数列表。

    Returns:
        形如 ``(a, b, c, d, e, f)`` 的仿射变换矩阵。
    """
    if func == "matrix" and len(args) == 6:
        a, b, c, d, e, f = args
        return (a, b, c, d, e, f)

    if func == "translate":
        tx = args[0] if args else 0.0
        ty = args[1] if len(args) > 1 else 0.0
        return (1.0, 0.0, 0.0, 1.0, tx, ty)

    if func == "scale":
        sx = args[0] if args else 1.0
        sy = args[1] if len(args) > 1 else sx
        return (sx, 0.0, 0.0, sy, 0.0, 0.0)

    if func == "rotate":
        angle = math.radians(args[0])
        cos_a, sin_a = math.cos(angle), math.sin(angle)
        rot: _Matrix = (cos_a, sin_a, -sin_a, cos_a, 0.0, 0.0)
        if len(args) == 3:
            cx, cy = args[1], args[2]
            t_neg: _Matrix = (1.0, 0.0, 0.0, 1.0, -cx, -cy)
            t_pos: _Matrix = (1.0, 0.0, 0.0, 1.0, cx, cy)
            return _compose(_compose(t_neg, rot), t_pos)
        return rot

    if func == "skewx":
        return (1.0, 0.0, math.tan(math.radians(args[0])), 1.0, 0.0, 0.0)

    if func == "skewy":
        return (1.0, math.tan(math.radians(args[0])), 0.0, 1.0, 0.0, 0.0)

    return _IDENTITY


# ---------------------------------------------------------------------------
# 逐元素包围盒处理函数
# ---------------------------------------------------------------------------

def _local_tag(tag: str) -> str:
    return tag.split("}")[-1] if "}" in tag else tag


def _get_stroke_expand(elem) -> float:
    """若元素有可见描边，返回描边宽度的一半。"""
    stroke = elem.get("stroke", "none")
    if stroke == "none" or stroke == "":
        style = elem.get("style", "")
        m = re.search(r"stroke\s*:\s*([^;]+)", style)
        if not m or m.group(1).strip() in ("none", ""):
            return 0.0
    sw = elem.get("stroke-width")
    if not sw:
        style = elem.get("style", "")
        m = re.search(r"stroke-width\s*:\s*([\d.]+)", style)
        if m:
            sw = m.group(1)
    if sw:
        try:
            return float(sw) / 2.0
        except ValueError:
            pass
    # 存在描边但未显式给出宽度 -> SVG 默认值为 1
    if stroke and stroke != "none":
        return 0.5
    return 0.0


def _expand_bbox(pts: _Pts, expand: float) -> _Pts:
    """将一组包围盒角点按统一量向外扩展。"""
    if expand <= 0 or not pts:
        return pts
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    xmin, xmax = min(xs) - expand, max(xs) + expand
    ymin, ymax = min(ys) - expand, max(ys) + expand
    return [(xmin, ymin), (xmax, ymin), (xmin, ymax), (xmax, ymax)]


def _handle_path(elem, tf: _Matrix, update: _Updater) -> None:
    """计算 path 元素的包围盒角点并更新全局包围盒。

    优先用 svgpathtools 解析路径获取 bbox，失败时回退到内置路径解析器；
    若元素带可见描边则按描边宽度向外扩展角点，最后应用变换矩阵后交给回调。

    Args:
        elem: path 元素。
        tf: 累积的仿射变换矩阵。
        update: 接收角点列表以更新包围盒的回调函数。
    """
    d = elem.get("d", "")
    if not d:
        return
    try:
        from svgpathtools import parse_path
        path = parse_path(d)
        if not path:
            return
        x0, x1, y0, y1 = path.bbox()  # (xmin, xmax, ymin, ymax)
        corners: _Pts = [(x0, y0), (x1, y0), (x0, y1), (x1, y1)]
    except Exception:
        corners = _handle_path_fallback(d)
        if not corners:
            return

    expand = _get_stroke_expand(elem)
    if expand > 0:
        corners = _expand_bbox(corners, expand)
    update([_apply(tf, x, y) for x, y in corners])


def _handle_path_fallback(d: str) -> _Pts:
    """解析路径数据，兼容相对/绝对命令。"""
    pts: _Pts = []
    cur_x, cur_y = 0.0, 0.0
    start_x, start_y = 0.0, 0.0

    tokens = re.findall(r"[A-Za-z]|[-+]?\d*\.?\d+(?:[eE][-+]?\d+)?", d)
    i = 0
    cmd = "M"

    def _next_float() -> float:
        nonlocal i
        while i < len(tokens) and re.match(r"[A-Za-z]", tokens[i]):
            i += 1
        if i >= len(tokens):
            return 0.0
        val = float(tokens[i])
        i += 1
        return val

    while i < len(tokens):
        token = tokens[i]
        if re.match(r"[A-Za-z]", token):
            cmd = token
            i += 1
        # 否则：隐式重复上一条命令

        is_rel = cmd.islower()
        c = cmd.upper()

        if c == "M":
            x, y = _next_float(), _next_float()
            if is_rel:
                cur_x += x
                cur_y += y
            else:
                cur_x, cur_y = x, y
            start_x, start_y = cur_x, cur_y
            pts.append((cur_x, cur_y))
            # moveto 之后隐式接续 lineto
            cmd = "l" if is_rel else "L"

        elif c == "L":
            x, y = _next_float(), _next_float()
            if is_rel:
                cur_x += x
                cur_y += y
            else:
                cur_x, cur_y = x, y
            pts.append((cur_x, cur_y))

        elif c == "H":
            x = _next_float()
            cur_x = cur_x + x if is_rel else x
            pts.append((cur_x, cur_y))

        elif c == "V":
            y = _next_float()
            cur_y = cur_y + y if is_rel else y
            pts.append((cur_x, cur_y))

        elif c == "C":
            x1, y1 = _next_float(), _next_float()
            x2, y2 = _next_float(), _next_float()
            x, y = _next_float(), _next_float()
            if is_rel:
                pts.append((cur_x + x1, cur_y + y1))
                pts.append((cur_x + x2, cur_y + y2))
                cur_x += x
                cur_y += y
            else:
                pts.append((x1, y1))
                pts.append((x2, y2))
                cur_x, cur_y = x, y
            pts.append((cur_x, cur_y))

        elif c == "S":
            x2, y2 = _next_float(), _next_float()
            x, y = _next_float(), _next_float()
            if is_rel:
                pts.append((cur_x + x2, cur_y + y2))
                cur_x += x
                cur_y += y
            else:
                pts.append((x2, y2))
                cur_x, cur_y = x, y
            pts.append((cur_x, cur_y))

        elif c == "Q":
            x1, y1 = _next_float(), _next_float()
            x, y = _next_float(), _next_float()
            if is_rel:
                pts.append((cur_x + x1, cur_y + y1))
                cur_x += x
                cur_y += y
            else:
                pts.append((x1, y1))
                cur_x, cur_y = x, y
            pts.append((cur_x, cur_y))

        elif c == "T":
            x, y = _next_float(), _next_float()
            if is_rel:
                cur_x += x
                cur_y += y
            else:
                cur_x, cur_y = x, y
            pts.append((cur_x, cur_y))

        elif c == "A":
            _next_float()  # rx
            _next_float()  # ry
            _next_float()  # x-rotation
            _next_float()  # large-arc
            _next_float()  # sweep
            x, y = _next_float(), _next_float()
            if is_rel:
                cur_x += x
                cur_y += y
            else:
                cur_x, cur_y = x, y
            pts.append((cur_x, cur_y))

        elif c == "Z":
            cur_x, cur_y = start_x, start_y

        else:
            i += 1

    return pts


def _handle_rect(elem, tf: _Matrix, update: _Updater) -> None:
    """计算 rect 元素的四个角点并更新全局包围盒。

    读取 x、y、width、height，宽高均为正时生成四角；带可见描边时先向外
    扩展，再应用变换矩阵后交给回调。

    Args:
        elem: rect 元素。
        tf: 累积的仿射变换矩阵。
        update: 接收角点列表以更新包围盒的回调函数。
    """
    x = float(elem.get("x", 0))
    y = float(elem.get("y", 0))
    w = float(elem.get("width", 0))
    h = float(elem.get("height", 0))
    if w > 0 and h > 0:
        corners: _Pts = [(x, y), (x + w, y), (x, y + h), (x + w, y + h)]
        expand = _get_stroke_expand(elem)
        if expand > 0:
            corners = _expand_bbox(corners, expand)
        update([_apply(tf, px, py) for px, py in corners])


def _handle_circle(elem, tf: _Matrix, update: _Updater) -> None:
    cx = float(elem.get("cx", 0))
    cy = float(elem.get("cy", 0))
    r = float(elem.get("r", 0))
    if r > 0:
        expand = _get_stroke_expand(elem)
        r += expand
        _sample_ellipse(cx, cy, r, r, tf, update)


def _handle_ellipse(elem, tf: _Matrix, update: _Updater) -> None:
    cx = float(elem.get("cx", 0))
    cy = float(elem.get("cy", 0))
    rx = float(elem.get("rx", 0))
    ry = float(elem.get("ry", 0))
    if rx > 0 and ry > 0:
        expand = _get_stroke_expand(elem)
        rx += expand
        ry += expand
        _sample_ellipse(cx, cy, rx, ry, tf, update)


def _sample_ellipse(
    cx: float, cy: float, rx: float, ry: float,
    tf: _Matrix, update: _Updater,
) -> None:
    step = math.tau / 32
    pts: _Pts = [
        (cx + rx * math.cos(i * step), cy + ry * math.sin(i * step))
        for i in range(32)
    ]
    update([_apply(tf, x, y) for x, y in pts])


def _handle_line(elem, tf: _Matrix, update: _Updater) -> None:
    pts: _Pts = [
        (float(elem.get("x1", 0)), float(elem.get("y1", 0))),
        (float(elem.get("x2", 0)), float(elem.get("y2", 0))),
    ]
    expand = _get_stroke_expand(elem)
    if expand > 0:
        pts = _expand_bbox(pts, expand)
    update([_apply(tf, x, y) for x, y in pts])


def _handle_poly(elem, tf: _Matrix, update: _Updater) -> None:
    """计算 polyline/polygon 元素的顶点包围盒并更新全局包围盒。

    解析 points 属性中的坐标对生成顶点列表；带可见描边时先向外扩展，
    再应用变换矩阵后交给回调；无有效顶点时不作处理。

    Args:
        elem: polyline 或 polygon 元素。
        tf: 累积的仿射变换矩阵。
        update: 接收角点列表以更新包围盒的回调函数。
    """
    raw = elem.get("points", "")
    if not raw:
        return
    nums = [float(v) for v in re.split(r"[\s,]+", raw.strip()) if v]
    pts: _Pts = [(nums[i], nums[i + 1]) for i in range(0, len(nums) - 1, 2)]
    if pts:
        expand = _get_stroke_expand(elem)
        if expand > 0:
            pts = _expand_bbox(pts, expand)
        update([_apply(tf, x, y) for x, y in pts])


def _handle_text(elem, tf: _Matrix, update: _Updater) -> None:
    """估算 text 元素的包围盒并更新全局包围盒。

    读取坐标与字号，统计文本内容长度并以 0.6 倍字号估算字符宽度，
    根据 text-anchor 调整水平起点，按基线上下延伸估算高度，生成四角后
    应用变换矩阵交给回调。

    Args:
        elem: text 元素。
        tf: 累积的仿射变换矩阵。
        update: 接收角点列表以更新包围盒的回调函数。
    """
    x = float(elem.get("x", 0))
    y = float(elem.get("y", 0))

    font_size = 16.0
    fs_attr = elem.get("font-size")
    if fs_attr:
        try:
            font_size = float(re.sub(r"[a-z]+$", "", fs_attr))
        except ValueError:
            pass

    text = elem.text or ""
    for child in elem:
        text += child.text or ""
        text += child.tail or ""
    char_count = max(len(text.strip()), 1)

    # 经验估算：平均字符宽度约为 0.6 * font_size
    text_width = char_count * font_size * 0.6
    text_height = font_size

    anchor = elem.get("text-anchor", "start")
    if anchor == "middle":
        x -= text_width / 2
    elif anchor == "end":
        x -= text_width

    # y 为基线；上伸约 0.8*font_size，下伸约 0.2*font_size
    top = y - text_height * 0.8
    corners: _Pts = [(x, top), (x + text_width, top),
                     (x, top + text_height), (x + text_width, top + text_height)]
    update([_apply(tf, px, py) for px, py in corners])


_HANDLERS: dict = {
    "path":     _handle_path,
    "rect":     _handle_rect,
    "circle":   _handle_circle,
    "ellipse":  _handle_ellipse,
    "line":     _handle_line,
    "polyline": _handle_poly,
    "polygon":  _handle_poly,
    "text":     _handle_text,
}


# ---------------------------------------------------------------------------
# CLI 入口
# ---------------------------------------------------------------------------

def _parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    """解析命令行参数。

    Args:
        argv: 待解析的参数列表，默认读取 ``sys.argv``。

    Returns:
        含 ``folder``、``size``、``padding``、``no_recursive`` 的命名空间。
    """
    parser = argparse.ArgumentParser(
        description="按视觉大小归一化项目 SVG 图标，默认处理 assets/images/icons。"
    )
    parser.add_argument(
        "folder",
        nargs="?",
        default=str(DEFAULT_ICON_DIR),
        help="待处理的 SVG 图标目录，默认为项目 assets/images/icons",
    )
    parser.add_argument(
        "--size",
        type=float,
        default=DEFAULT_ICON_SIZE,
        help="输出 SVG 的像素宽高，默认 24（Fluent 2 标准图标尺寸）",
    )
    parser.add_argument(
        "--padding",
        type=float,
        default=DEFAULT_PADDING_RATIO,
        help="每侧留白占目标尺寸的比例，默认 0.02（内容占 96%）",
    )
    parser.add_argument(
        "--no-recursive",
        action="store_true",
        help="只处理目录顶层的 SVG，不递归子目录",
    )
    return parser.parse_args(argv)


def main(argv: Optional[Sequence[str]] = None) -> None:
    """命令行入口。

    Args:
        argv: 待解析的参数列表，默认读取 ``sys.argv``。
    """
    args = _parse_args(argv)
    normalize_svg_icons(
        folder=args.folder,
        target_size=args.size,
        padding_ratio=args.padding,
        recursive=not args.no_recursive,
    )


if __name__ == "__main__":
    sys.exit(main())
