"""plugin_base 与 plugin_manager 测试。"""

from __future__ import annotations

from pathlib import Path

import pytest

from src.common.plugins.plugin_base import (
    Chart,
    ChartSet,
    DatabasePluginBase,
    HierarchicalDatabasePlugin,
    PluginBase,
)
from src.common.plugins.plugin_manager import (
    ChartPluginManager,
    DatabasePluginManager,
    PluginManagerBase,
)


class DummyPlugin(PluginBase):
    plugin_name = "dummy"

    def get_description(self):
        return "desc"

    def _initialize(self):
        pass


class DummyDbPlugin(DatabasePluginBase):
    plugin_name = "dummy_db"
    has_initialize = False
    has_custom_widget = False

    def get_data(self, limit=None, offset=None):
        return []

    def get_description(self):
        return "desc"

    def get_custom_widget(self):
        return None

    def _connect_signals(self):
        pass

    def _initialize(self):
        pass


class DummyChart(Chart):
    chart_title = "c"

    def get_html(self, max_items=None):
        return (
            f"<html>{max_items}</html>"
            if max_items is not None
            else "<html>None</html>"
        )


class DummyChartSet(ChartSet):
    plugin_name = "dummy_set"
    chart_list = [DummyChart()]

    def _initialize(self):
        pass

    def get_description(self):
        return "desc"


class TestPluginBase:
    def test_call_returns_self(self):
        p = DummyPlugin()
        assert p() is p

    def test_base_methods_raise(self):
        p = PluginBase()
        with pytest.raises(NotImplementedError):
            p.get_description()
        with pytest.raises(NotImplementedError):
            p._initialize()

    def test_database_plugin_base_methods_raise(self):
        base = DatabasePluginBase.__new__(DatabasePluginBase)
        with pytest.raises(NotImplementedError):
            base.get_data()
        with pytest.raises(NotImplementedError):
            base.get_custom_widget()
        with pytest.raises(NotImplementedError):
            base._connect_signals()
        with pytest.raises(NotImplementedError):
            base.get_description()
        with pytest.raises(NotImplementedError):
            base._initialize()
        base.set_current_page(3)
        assert DatabasePluginBase.current_page == 3

    def test_chart_base_methods(self):
        chart = Chart()
        with pytest.raises(NotImplementedError):
            chart.get_html()
        chart_set = ChartSet.__new__(ChartSet)
        with pytest.raises(NotImplementedError):
            chart_set.get_description()
        with pytest.raises(NotImplementedError):
            chart_set._initialize()

    def test_chart_set_get_html_valid_and_index_error(self):
        chart_set = DummyChartSet()
        assert chart_set.get_html(0) == "<html>None</html>"
        assert chart_set.get_html(0, 10) == "<html>10</html>"
        assert chart_set.get_html(5) is None

    def test_plugins_with_disabled_initialization_skip_hooks(self):
        db_plugin = DummyDbPlugin()
        assert db_plugin.has_initialize is False
        assert db_plugin.has_custom_widget is False

        class NoInitChartSet(ChartSet):
            plugin_name = "no_init"
            has_initialize = False

            def get_description(self):
                return "desc"

        chart_set = NoInitChartSet()
        assert chart_set.has_initialize is False


class TestHierarchicalDatabasePlugin:
    def test_enter_back_range_selection_and_defaults(self, qapp):
        from src.core.wms_dataclass import (
            InventoryBatchSummaryDataclass,
            InventorySummaryDataclass,
        )

        class DummyHierarchy(HierarchicalDatabasePlugin):
            plugin_name = "dummy_hierarchy"
            has_custom_widget = False
            level1_table_dataclass = InventorySummaryDataclass
            level2_table_dataclass = InventoryBatchSummaryDataclass

            def get_data(self, limit=None, offset=None):
                return []

            def get_description(self):
                return "desc"

            def get_custom_widget(self):
                return None

            def _connect_signals(self):
                pass

            def _initialize(self):
                from src.common.database.controller.database_plugin_controller import (
                    DatabasePluginController,
                )

                self._database_plugin_controller = DatabasePluginController()

        plugin = DummyHierarchy()
        assert plugin.is_hierarchical_view() is True
        assert plugin.is_detail_level() is False
        assert plugin.get_table_dataclass() is InventorySummaryDataclass
        assert plugin.back_to_summary() is False
        row = InventorySummaryDataclass("A", "T恤", 3, 2, 1)
        assert plugin.enter_group(row) is True
        assert plugin.is_detail_level() is True
        assert plugin.get_breadcrumb_text() == "A / T恤"
        assert plugin.get_table_dataclass() is InventoryBatchSummaryDataclass
        assert plugin.get_range_selection(row) is None
        assert plugin.back_to_summary() is True
        assert plugin.get_breadcrumb_text() == "dummy_hierarchy"
        assert plugin.enter_group(object()) is False

        selection = plugin._make_range_selection(
            "0000000000017", "0000000000017", 1, "title"
        )
        assert selection.start_id == 1
        assert selection.end_id == 1
        assert selection.count == 1
        assert selection.title == "title"


class TestPluginManagerBase:
    def test_register_get_and_duplicate(self):
        class Manager(PluginManagerBase):
            pass

        manager = Manager()
        first = manager.register(DummyPlugin)
        assert first is DummyPlugin
        assert "dummy" in manager.plugins
        assert isinstance(manager.plugins["dummy"], DummyPlugin)
        # 已存在时不再覆盖
        assert manager.register(DummyPlugin) is None
        assert manager.get_all_plugins() is manager.plugins
        assert manager.get_plugin_by_name("dummy") is manager.plugins["dummy"]
        assert manager.get_plugin_by_name("missing") is None

    def test_load_plugins_with_directory(self, tmp_path: Path, monkeypatch):
        import src.common.plugins.plugin_manager as pm

        dir_path = tmp_path / "demo_plugins"
        dir_path.mkdir()
        (dir_path / "a.py").write_text("", encoding="utf-8")
        (dir_path / "b.txt").write_text("", encoding="utf-8")
        (dir_path / "sub").mkdir()
        calls = []
        monkeypatch.setattr(
            pm.importlib, "import_module", lambda name: calls.append(name)
        )

        class ManagerWithDir(PluginManagerBase):
            plugins_dir = dir_path

        mgr = ManagerWithDir()
        assert calls == ["src.common.plugins.demo_plugins.a"]
        assert mgr.plugins_dir == dir_path
        # plugins_dir 为 None 时不加载
        assert PluginManagerBase().plugins_dir is None


class TestConcreteManagers:
    def test_database_plugin_manager_registers_five(self):
        mgr = DatabasePluginManager()
        plugins = mgr.get_all_plugins()
        assert list(plugins.keys()) == [
            "库存汇总",
            "基础搜索",
            "滞销商品",
            "脱销商品",
            "查看退货",
        ]
        assert mgr.get_plugin_by_name("库存汇总") is plugins["库存汇总"]
        assert mgr.get_plugin_by_name("基础搜索") is plugins["基础搜索"]
        assert mgr.get_plugin_by_name("不存在") is None
        # 实例级状态：再次实例化得到独立的插件字典与插件对象
        mgr2 = DatabasePluginManager()
        assert list(mgr2.get_all_plugins().keys()) == list(plugins.keys())
        assert mgr2.get_all_plugins() is not plugins
        assert mgr2.get_plugin_by_name("基础搜索") is not plugins["基础搜索"]

    def test_chart_plugin_manager(self):
        mgr = ChartPluginManager()
        plugins = mgr.get_all_plugins()
        assert list(plugins.keys()) == ["商品相关数据的统计"]
        plugin = mgr.get_plugin_by_name("商品相关数据的统计")
        assert plugin is not None
        assert mgr.get_plugin_by_name("不存在") is None
        assert len(plugin.chart_list) == 4
        # 实例级 chart_list：再次实例化不会再叠加成 8 个
        mgr2 = ChartPluginManager()
        plugin2 = mgr2.get_plugin_by_name("商品相关数据的统计")
        assert plugin2 is not plugin
        assert len(plugin2.chart_list) == 4
        assert len(plugin.chart_list) == 4
