"""ChartPresenter 测试：初始化渲染、切换模式与绘制图表。"""

from __future__ import annotations

import pytest

from src.presenter.chart_presenter import ChartPresenter
from tests.presenters.helpers import MessageRecorder


@pytest.fixture
def chart_presenter(qapp):
    presenter = ChartPresenter()
    rec = MessageRecorder()
    rec.attach(presenter.get_view())
    return presenter, rec


class TestChartPresenter:
    def test_init_combos_and_description(self, chart_presenter):
        presenter, _ = chart_presenter
        view = presenter.get_view()
        assert view.get_plugin_select_comboBox().count() == 1
        assert view.get_plugin_select_comboBox().currentText() == "商品相关数据的统计"
        assert view.get_chart_select_comboBox().count() == 4
        assert view.get_description_label().text() == (
            "这里是品牌相关数据的统计, 这里会从多个角度展示品牌的数据"
        )

    def test_mode_changed_valid_and_invalid(self, chart_presenter):
        presenter, rec = chart_presenter
        view = presenter.get_view()
        plugin_combo = view.get_plugin_select_comboBox()
        plugin_combo.addItem("另一个统计模式")
        plugin_combo.setCurrentIndex(1)
        # 不存在的插件模式
        assert rec.has_infobar("error", "插件初始化失败")
        # 切回有效模式会重建图表下拉项并更新描述
        plugin_combo.setCurrentIndex(0)
        assert view.get_chart_select_comboBox().count() == 4
        assert view.get_description_label().text() != ""

    def test_submit_button_renders_selected_chart(self, chart_presenter, monkeypatch):
        presenter, _ = chart_presenter
        view = presenter.get_view()
        plugin = presenter._chart_plugin_manager.get_plugin_by_name(
            "商品相关数据的统计"
        )
        calls = []
        original_get_html = plugin.get_html

        def spy(index, max_items=None):
            calls.append((index, max_items))
            return original_get_html(index, max_items)

        monkeypatch.setattr(plugin, "get_html", spy)
        view.get_chart_select_comboBox().setCurrentIndex(2)
        view.get_max_display_count_spin_box().setValue(5)
        view.get_submit_button().click()
        assert calls == [(2, 5)]

    def test_initial_render_deferred_until_first_shown(
        self, chart_presenter, monkeypatch, qapp
    ):
        presenter, _ = chart_presenter
        view = presenter.get_view()
        plugin = presenter._chart_plugin_manager.get_plugin_by_name(
            "商品相关数据的统计"
        )
        calls = []

        def spy(index, max_items=None):
            calls.append((index, max_items))
            return "<html></html>"

        monkeypatch.setattr(plugin, "get_html", spy)
        assert calls == []
        view.show()
        qapp.processEvents()
        assert calls == [(0, 10)]
        view.hide()
        view.show()
        qapp.processEvents()
        assert calls == [(0, 10)]
        view.close()

    def test_init_plugins_errors(self, chart_presenter, monkeypatch):
        presenter, rec = chart_presenter
        manager = presenter._chart_plugin_manager
        monkeypatch.setattr(manager, "get_all_plugins", lambda: {})
        presenter._init_plugins()
        assert rec.has_infobar(
            "error", "插件初始化失败", "插件初始化失败,没有获取到任何插件"
        )

        plugin = manager.get_plugin_by_name("商品相关数据的统计")
        monkeypatch.setattr(
            manager, "get_all_plugins", lambda: {"商品相关数据的统计": plugin}
        )
        monkeypatch.setattr(manager, "get_plugin_by_name", lambda name: None)
        presenter._init_plugins()
        assert rec.has_infobar(
            "error", "插件初始化失败", "插件商品相关数据的统计初始化失败"
        )

    def test_submit_with_missing_plugin_shows_error(self, chart_presenter, monkeypatch):
        presenter, rec = chart_presenter
        monkeypatch.setattr(
            presenter._chart_plugin_manager, "get_plugin_by_name", lambda name: None
        )
        presenter._submit()
        assert rec.has_infobar("error", "插件初始化失败")

    def test_getters(self, chart_presenter):
        presenter, _ = chart_presenter
        assert presenter.get_view() is not None
        assert presenter.get_model() is not None
