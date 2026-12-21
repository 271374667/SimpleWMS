"""全局 Fluent 2 主题设计令牌测试。"""

from __future__ import annotations

import src.core.theme as theme_module
from qfluentwidgets import Theme as FluentTheme
from src.core.theme import Theme


class TestThemeTokens:
    def test_typography_tokens_and_font_factory(self):
        assert "Segoe UI Variable Text" in Theme.Typography.FONT_FAMILIES
        assert Theme.Typography.CAPTION < Theme.Typography.BODY < Theme.Typography.TITLE
        font = Theme.Typography.font(
            Theme.Typography.TITLE, Theme.Typography.WEIGHT_SEMIBOLD
        )
        assert font.pixelSize() == Theme.Typography.TITLE
        assert font.weight() == Theme.Typography.WEIGHT_SEMIBOLD
        assert list(font.families()) == list(Theme.Typography.FONT_FAMILIES)

        default_font = Theme.Typography.font()
        assert default_font.pixelSize() == Theme.Typography.BODY

    def test_spacing_and_color_tokens(self):
        assert Theme.Spacing.NONE == 0
        assert Theme.Spacing.XS < Theme.Spacing.S < Theme.Spacing.M < Theme.Spacing.L
        assert Theme.Spacing.L == Theme.Spacing.PAGE == Theme.Spacing.CARD
        assert Theme.Colors.BRAND == "#0f6cbd"
        assert Theme.Colors.BACKGROUND_CANVAS == "#fcfcfc"
        assert Theme.background_style() == "background-color: #fcfcfc"

    def test_layout_tokens(self):
        assert Theme.Layout.OPERATION_PANEL_WIDTH == 394

    def test_chart_tokens(self):
        assert Theme.Chart.WIDTH == "100%"
        assert Theme.Chart.HEIGHT == "440px"
        assert "Segoe UI" in Theme.Chart.FONT_FAMILY
        assert Theme.Chart.TITLE_SIZE > Theme.Chart.SUBTITLE_SIZE

    def test_icon_tokens_follow_typography_line_height(self):
        assert Theme.Icon.STANDARD_SIZES == (16, 20, 24, 28, 32, 48)
        pairs = (
            (Theme.Icon.CAPTION, Theme.Typography.CAPTION_LINE_HEIGHT),
            (Theme.Icon.BODY, Theme.Typography.BODY_LINE_HEIGHT),
            (Theme.Icon.BODY_LARGE, Theme.Typography.BODY_LARGE_LINE_HEIGHT),
            (Theme.Icon.SUBTITLE, Theme.Typography.SUBTITLE_LINE_HEIGHT),
            (Theme.Icon.TITLE, Theme.Typography.TITLE_LINE_HEIGHT),
            (Theme.Icon.TITLE_LARGE, Theme.Typography.TITLE_LARGE_LINE_HEIGHT),
            (Theme.Icon.DISPLAY, Theme.Typography.DISPLAY_LINE_HEIGHT),
        )
        for icon_size, line_height in pairs:
            expected = min(
                Theme.Icon.STANDARD_SIZES,
                key=lambda size: (abs(size - line_height), -size),
            )
            assert icon_size == expected
        assert Theme.Icon.INLINE == Theme.Icon.BODY
        assert Theme.Icon.INLINE == Theme.Typography.BODY_LINE_HEIGHT

    def test_apply_configures_fluent_widgets_and_app_font(self, qapp, monkeypatch):
        calls: list[tuple[str, object]] = []
        monkeypatch.setattr(
            theme_module, "setTheme", lambda theme: calls.append(("theme", theme))
        )
        monkeypatch.setattr(
            theme_module,
            "setThemeColor",
            lambda color: calls.append(("color", color)),
        )
        monkeypatch.setattr(
            theme_module,
            "setFontFamilies",
            lambda families: calls.append(("families", families)),
        )

        original_font = qapp.font()
        try:
            Theme.apply(qapp)
            applied_font = qapp.font()
        finally:
            qapp.setFont(original_font)

        assert calls == [
            ("theme", FluentTheme.LIGHT),
            ("color", Theme.Colors.BRAND),
            ("families", list(Theme.Typography.FONT_FAMILIES)),
        ]
        assert applied_font.pixelSize() == Theme.Typography.BODY

    def test_apply_without_app_raises(self):
        try:
            Theme.apply(None)
        except RuntimeError as exc:
            assert "QApplication" in str(exc)
        else:
            raise AssertionError("缺少 QApplication 时应抛出 RuntimeError")
