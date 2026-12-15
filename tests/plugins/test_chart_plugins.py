"""图表插件、图表集合与本地资源服务测试。"""

from __future__ import annotations

import socket
import time
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path

from pyecharts.charts import Bar, Line, Pie

from src.common.plugins.chart_plugins.chart.bar_chart import BarChart
from src.common.plugins.chart_plugins.chart.chart_base import (
    NoContentHTML,
    PyEChartsBase,
)
from src.common.plugins.chart_plugins.chart.chart_local_server import (
    ChartLocalServer,
    is_port_available,
)
from src.common.plugins.chart_plugins.chart.line_chart import LineChart
from src.common.plugins.chart_plugins.chart.pie_chart import PieChart
from src.common.plugins.chart_plugins.inventory_chart import (
    BrandChart1,
    BrandChart2,
    BrandChart3,
    BrandChart4,
    BrandChartSet,
)


class TestChartBaseAndPie:
    def test_pyecharts_base_get_chart(self):
        assert PyEChartsBase().get_chart() is None

    def test_pie_chart_with_and_without_data(self):
        chart = PieChart([("品牌A", 1)], "标题", "副标题")
        assert isinstance(chart.get_chart(), Pie)
        html = chart.get_chart().render_embed()
        assert html and html.strip().startswith("<!DOCTYPE html>")
        empty = PieChart([], "标题", "副标题")
        assert isinstance(empty.get_chart(), Pie)
        assert NoContentHTML.strip().startswith("<!DOCTYPE html>")


class TestUnusedBarAndLineCharts:
    def test_bar_chart_with_and_without_labels(self):
        with_labels = BarChart(
            [("A", [1, 2])],
            xaxis_labels=["x", "y"],
            chart_title="柱",
            chart_subtitle="子",
        )
        assert isinstance(with_labels.get_chart(), Bar)
        without_labels = BarChart([("A", [1, 2])])
        assert isinstance(without_labels.get_chart(), Bar)

    def test_line_chart_with_and_without_labels(self):
        with_labels = LineChart(
            [("A", [1, 2])],
            xaxis_labels=["x", "y"],
            chart_title="线",
            chart_subtitle="子",
        )
        assert isinstance(with_labels.get_chart(), Line)
        without_labels = LineChart([("A", [1, 2])])
        assert isinstance(without_labels.get_chart(), Line)


class TestBrandCharts:
    def test_all_charts_no_data_returns_no_content_html(self):
        for cls in (BrandChart1, BrandChart2, BrandChart3, BrandChart4):
            chart = cls()
            assert chart.get_html() == NoContentHTML

    def test_all_charts_with_data_render_html(
        self, batch_factory, wave_factory, inventory_factory
    ):
        now = datetime.now()
        recent_batch = batch_factory("202601101", created_time=now - timedelta(days=2))
        old_batch = batch_factory("202401102", created_time=now - timedelta(days=40))
        wave = wave_factory("20260110101", created_time=now - timedelta(days=2))
        inventory_factory(item_name="a", brand="新牌", batch=recent_batch, is_sold=0)
        inventory_factory(item_name="b", brand="旧牌", batch=old_batch, is_sold=0)
        inventory_factory(
            item_name="c", brand="售牌", batch=recent_batch, is_sold=1, wave=wave
        )
        inventory_factory(
            item_name="d", brand="旧售", batch=old_batch, is_sold=1, wave=wave
        )
        for cls in (BrandChart1, BrandChart2, BrandChart3, BrandChart4):
            chart = cls()
            html = chart.get_html()
            assert html != NoContentHTML
            assert html.strip().startswith("<!DOCTYPE html>")

    def test_chart_set_initialize_description_and_index_error(self):
        chart_set = BrandChartSet()
        assert len(chart_set.chart_list) == 4
        assert "品牌相关数据" in chart_set.get_description()
        chart_set.chart_list.clear()


class TestChartLocalServer:
    def _free_port(self) -> int:
        s = socket.socket()
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
        s.close()
        return port

    def test_start_serve_http_and_stop(self, tmp_path: Path):
        (tmp_path / "hello.txt").write_text("hi", encoding="utf-8")
        port = self._free_port()
        server = ChartLocalServer("127.0.0.1", port, local_dir=tmp_path)
        server.run()
        try:
            assert is_port_available(port) is False
            # 等线程开始服务
            for _ in range(50):
                try:
                    with urllib.request.urlopen(
                        f"http://127.0.0.1:{server.port}/hello.txt", timeout=1
                    ) as resp:
                        assert resp.read().decode("utf-8") == "hi"
                        assert resp.headers["Access-Control-Allow-Origin"] == "*"
                        break
                except Exception:
                    time.sleep(0.02)
            else:
                raise AssertionError("图表本地服务未响应")
        finally:
            server.stop()
        assert is_port_available(server.port) is True
        # 再次 stop 不抛异常
        server.stop()

    def test_port_occupied_switches_to_next(self, tmp_path: Path):
        occupied = self._free_port()
        sock = socket.socket()
        sock.bind(("localhost", occupied))
        sock.listen(1)
        server = ChartLocalServer("127.0.0.1", occupied, local_dir=tmp_path)
        try:
            server.run()
            assert server.port != occupied
        finally:
            server.stop()
            sock.close()
