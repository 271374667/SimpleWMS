"""图表插件、图表集合与本地资源服务测试。"""

from __future__ import annotations

import json
import socket
import time
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path

from pyecharts.charts import Bar, Line, Pie

from src.common.plugins.chart_plugins.chart.bar_chart import BarChart
from src.common.plugins.chart_plugins.chart.chart_base import (
    ChartBase,
    NoContentHTML,
    PyEChartsBase,
)
from src.common.plugins.chart_plugins.chart.chart_local_server import (
    ChartLocalServer,
    is_port_available,
)
from src.common.plugins.chart_plugins.chart.line_chart import LineChart
from src.common.plugins.chart_plugins.chart.monthly_brand_retrieval_chart import (
    MonthlyBrandRetrievalChart,
)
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

    def test_aggregate_top_n_keeps_top_and_merges_rest(self):
        data = [("A", 3), ("B", 9), ("C", 1), ("D", 5)]
        assert ChartBase.aggregate_top_n(data, None) == data
        assert ChartBase.aggregate_top_n(data, 10) == data
        assert ChartBase.aggregate_top_n(data, 2) == [
            ("B", 9),
            ("D", 5),
            ("其他", 4),
        ]

    def test_aggregate_top_n_validates_range(self):
        for invalid in (0, 51):
            try:
                ChartBase.aggregate_top_n([("A", 1)], invalid)
            except ValueError:
                pass
            else:
                raise AssertionError(f"max_items={invalid} 应抛出 ValueError")

    def test_pie_chart_with_and_without_data(self):
        chart = PieChart([("品牌A", 1)], "标题", "副标题")
        assert isinstance(chart.get_chart(), Pie)
        html = chart.get_chart().render_embed()
        assert html and html.strip().startswith("<!DOCTYPE html>")
        render_html = chart.render_html()
        assert render_html.strip().startswith("<!DOCTYPE html>")
        assert "overflow: hidden" in render_html
        assert ".chart-container" in render_html
        empty = PieChart([], "标题", "副标题")
        assert isinstance(empty.get_chart(), Pie)
        assert NoContentHTML.strip().startswith("<!DOCTYPE html>")

    def test_monthly_brand_retrieval_chart_has_top_labels(self):
        chart = MonthlyBrandRetrievalChart(
            [
                {"brand": "品牌甲", "retrieval_number": 8},
                {"brand": "品牌乙", "retrieval_number": 3},
            ]
        )

        options = json.loads(chart.get_chart().dump_options())
        assert options["xAxis"][0]["data"] == ["品牌甲", "品牌乙"]
        assert options["series"][0]["data"] == [8, 3]
        assert options["series"][0]["label"]["position"] == "top"
        assert options["series"][0]["label"]["formatter"] == "{c}"
        assert chart.render_html().startswith("<!DOCTYPE html>")
        # 相同数据渲染出的 HTML 必须完全一致，首页切回时才能跳过重复加载
        same_chart = MonthlyBrandRetrievalChart(
            [
                {"brand": "品牌甲", "retrieval_number": 8},
                {"brand": "品牌乙", "retrieval_number": 3},
            ]
        )
        assert chart.render_html() == same_chart.render_html()

        empty_chart = MonthlyBrandRetrievalChart([])
        assert empty_chart.render_html() == NoContentHTML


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

    def test_brand_chart_aggregates_beyond_max_items(self, monkeypatch):
        chart = BrandChart1()
        monkeypatch.setattr(
            chart._controller,
            "get_count_groupby_brand",
            lambda **kwargs: [("A", 5), ("B", 4), ("C", 3), ("D", 2)],
        )
        html = chart.get_html(max_items=2)
        assert html != NoContentHTML
        assert chart._pie_chart is not None
        series_data = chart._pie_chart.get_chart().options["series"][0]["data"]
        assert series_data == [
            {"name": "A", "value": 5},
            {"name": "B", "value": 4},
            {"name": "其他", "value": 5},
        ]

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
