"""SVG 图标归一化脚本与项目图标资产测试。"""

from __future__ import annotations

from pathlib import Path
from xml.etree import ElementTree as ET

import pytest

from scripts.svg_icon_normalizer import DEFAULT_PADDING_RATIO, normalize_svg_icons
from src.core.theme import Theme

ICON_DIR = Path(__file__).resolve().parents[2] / "assets" / "images" / "icons"


class TestSvgIconNormalizer:
    def test_normalize_svg_centers_and_sizes_content(self, tmp_path: Path):
        icon_dir = tmp_path / "icons"
        icon_dir.mkdir()
        svg = icon_dir / "box.svg"
        svg.write_text(
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100">'
            '<rect x="40" y="40" width="20" height="20"/></svg>',
            encoding="utf-8",
        )
        normalize_svg_icons(str(icon_dir), target_size=24.0)
        root = ET.parse(svg).getroot()
        assert root.get("width") == "24"
        assert root.get("height") == "24"
        view_box = [float(v) for v in root.get("viewBox", "").split()]
        assert len(view_box) == 4
        assert view_box[2] == view_box[3]
        # 内容最大边长占目标尺寸的 (1 - 2 * padding)，且中心保持在 (50, 50)
        assert DEFAULT_PADDING_RATIO == 0.02
        assert view_box[0] + view_box[2] / 2 == pytest.approx(50.0, abs=1e-4)
        assert view_box[1] + view_box[3] / 2 == pytest.approx(50.0, abs=1e-4)
        assert view_box[2] == pytest.approx(
            20 / (1 - 2 * DEFAULT_PADDING_RATIO), abs=1e-4
        )

    def test_project_svg_icons_are_square_and_normalized(self):
        files = sorted(ICON_DIR.glob("*.svg"))
        assert files
        size = str(Theme.Icon.M)
        for path in files:
            root = ET.parse(path).getroot()
            assert root.get("width") == size, path.name
            assert root.get("height") == size, path.name
            view_box = [float(v) for v in root.get("viewBox", "").split()]
            assert len(view_box) == 4, path.name
            assert view_box[2] == view_box[3], path.name
