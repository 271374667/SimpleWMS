import importlib
from pathlib import Path
from typing import Generic, Optional, TypeVar

from src.common.plugins.chart_plugins.inventory_chart import BrandChartSet
from src.common.plugins.database_plugins.basic_search_plugin import BasicSearchPlugin
from src.common.plugins.database_plugins.inventory_summary_plugin import (
    InventorySummaryPlugin,
)
from src.common.plugins.database_plugins.out_of_stock_plugin import OutOfStockPlugin
from src.common.plugins.database_plugins.return_times_plugin import ReturnTimesPlugin
from src.common.plugins.database_plugins.unsalable_plugin import UnsalablePlugin
from src.common.plugins.plugin_base import ChartSet, DatabasePluginBase, PluginBase

PluginT = TypeVar("PluginT", bound=PluginBase)


class PluginManagerBase(Generic[PluginT]):
    """插件管理器基类，插件字典为实例级状态。"""

    plugins: dict[str, PluginT]
    plugins_dir: Optional[Path] = None

    def __init__(self) -> None:
        self.plugins = {}
        if self.plugins_dir is not None:
            self._load_plugins()

    def _load_plugins(self) -> None:
        if self.plugins_dir is None:
            return
        for each in self.plugins_dir.iterdir():
            if each.is_file() and each.suffix == ".py":
                importlib.import_module(
                    f"src.common.plugins.{self.plugins_dir.name}.{each.stem}"
                )

    def register(self, plugin: type[PluginT]) -> Optional[type[PluginT]]:
        """注册插件类；已存在同名插件时返回 None。"""
        if plugin.plugin_name in self.plugins:
            return None

        self.plugins[plugin.plugin_name] = plugin()
        return plugin

    def get_all_plugins(self) -> dict[str, PluginT]:
        """获取当前管理器中的全部插件。"""
        return self.plugins

    def get_plugin_by_name(self, name: str) -> Optional[PluginT]:
        """按插件名获取插件实例。"""
        return self.plugins.get(name)


class DatabasePluginManager(PluginManagerBase[DatabasePluginBase]):
    def __init__(self) -> None:
        super().__init__()
        # 为了让pyinstaller能够识别，所以还是用了实例化的方法

        self.plugins.setdefault(
            InventorySummaryPlugin.plugin_name, InventorySummaryPlugin()
        )
        self.plugins.setdefault(BasicSearchPlugin.plugin_name, BasicSearchPlugin())
        self.plugins.setdefault(UnsalablePlugin.plugin_name, UnsalablePlugin())
        self.plugins.setdefault(OutOfStockPlugin.plugin_name, OutOfStockPlugin())
        self.plugins.setdefault(ReturnTimesPlugin.plugin_name, ReturnTimesPlugin())


class ChartPluginManager(PluginManagerBase[ChartSet]):
    def __init__(self) -> None:
        super().__init__()

        self.plugins.setdefault(BrandChartSet.plugin_name, BrandChartSet())


if __name__ == "__main__":
    print(DatabasePluginManager().get_all_plugins())
