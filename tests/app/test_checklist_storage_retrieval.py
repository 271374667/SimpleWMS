"""主要功能测试清单（入库 RuKu001~RuKu005、出库 ChuKu001~ChuKu003）自动化覆盖。"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

import openpyxl

from src.common.database.controller.home_controller import HomeController
from src.common.database.entity import model
from src.config import cfg
from src.presenter import retrieval_presenter as rp
from src.presenter import storage_presenter as sp
from src.presenter.retrieval_presenter import RetrievalPresenter
from src.presenter.storage_presenter import StoragePresenter
from tests.presenters.helpers import ImmediateQThreadWithReturn, MessageRecorder


def _new_storage(monkeypatch):
    monkeypatch.setattr(sp, "QThreadWithReturn", ImmediateQThreadWithReturn)
    presenter = StoragePresenter()
    rec = MessageRecorder()
    rec.attach(presenter.get_view())
    return presenter, rec


def _new_retrieval(monkeypatch):
    monkeypatch.setattr(rp, "QThreadWithReturn", ImmediateQThreadWithReturn)
    presenter = RetrievalPresenter()
    rec = MessageRecorder()
    rec.attach(presenter.get_view())
    return presenter, rec


def _table_rows(presenter, columns: int):
    table = presenter.get_view().get_table_widget()
    return [
        [table.item(r, c).text() if table.item(r, c) else "" for c in range(columns)]
        for r in range(table.rowCount())
        if any(table.item(r, c) for c in range(columns))
    ]


def _add_form_row(
    presenter: StoragePresenter,
    *,
    name: str,
    brand: str,
    price: float,
    quantity: int = 1,
    auto_batch: bool,
    batch: int | None = None,
) -> None:
    view = presenter.get_view()
    view.get_clothes_name_lineedit().setText(name)
    view.get_brand_lineedit().setText(brand)
    view.get_price_doublespinbox().setValue(price)
    view.get_print_number_spinbox().setValue(quantity)
    view.get_auto_switch_button().setChecked(auto_batch)
    if batch is not None:
        view.get_batch_spinbox().setValue(batch)
    view.get_confirm_button().click()


def _save_storage(presenter: StoragePresenter, rec: MessageRecorder) -> None:
    rec.dialog_result = True
    presenter.get_view().get_save_table_button().click()


def _scan(presenter: RetrievalPresenter, ean: str) -> None:
    view = presenter.get_view()
    view.get_input_lineedit().setText(ean)
    view.get_confirm_input_button().click()


def _run_retrieval(
    presenter: RetrievalPresenter,
    rec: MessageRecorder,
    ean: str,
    *,
    auto_wave: bool = True,
    wave_value: int | None = None,
) -> list[str]:
    view = presenter.get_view()
    view.get_auto_wave_switch_button().setChecked(auto_wave)
    if not auto_wave and wave_value is not None:
        view.get_wave_spinbox().setValue(wave_value)
    _scan(presenter, ean)
    rows = _table_rows(presenter, 6)
    assert len(rows) == 1
    scanned_row = rows[0]
    rec.dialog_result = True
    view.get_output_table_button().click()
    return scanned_row


class TestChecklistStorage:
    def test_ruku001_manual_batch_add_three_products(self, qapp, monkeypatch, session):
        """RuKu001：手动指定批次添加 3 个商品并校验金额/批次/Excel。"""
        presenter, rec = _new_storage(monkeypatch)
        _add_form_row(
            presenter,
            name="鞋子1",
            brand="品牌1",
            price=100.0,
            auto_batch=False,
            batch=1,
        )
        _add_form_row(
            presenter,
            name="鞋子2",
            brand="品牌2",
            price=200.0,
            auto_batch=False,
            batch=2,
        )
        _add_form_row(
            presenter,
            name="鞋子3",
            brand="品牌3",
            price=300.0,
            auto_batch=False,
            batch=2,
        )
        assert len(_table_rows(presenter, 4)) == 3
        _save_storage(presenter, rec)

        inventories = session.query(model.Inventory).order_by(model.Inventory.id).all()
        assert len(inventories) == 3
        by_name = {inv.item_name: inv for inv in inventories}
        assert {name: inv.price for name, inv in by_name.items()} == {
            "鞋子1": 100.0,
            "鞋子2": 200.0,
            "鞋子3": 300.0,
        }
        assert {name: inv.brand for name, inv in by_name.items()} == {
            "鞋子1": "品牌1",
            "鞋子2": "品牌2",
            "鞋子3": "品牌3",
        }
        now = datetime.now()
        prefix = f"{now.year}{now.month:02d}"
        assert by_name["鞋子1"].batch.batch_serial_number == f"{prefix}001"
        assert by_name["鞋子2"].batch.batch_serial_number == f"{prefix}002"
        assert by_name["鞋子3"].batch.batch_serial_number == f"{prefix}002"
        batches = session.query(model.Batch).order_by(model.Batch.id).all()
        assert batches[-1].batch_serial_number == f"{prefix}002"
        assert HomeController().get_all_money() == 600.0
        files = list(Path(cfg.get(cfg.storage_path)).glob("入库信息*.xlsx"))
        assert len(files) == 1
        rows = list(openpyxl.load_workbook(files[0]).active.iter_rows(values_only=True))
        assert rows[0] == (
            "EAN13",
            "名称",
            "品牌",
            "价格",
            "批次名",
            "批次序号",
            "批次创建时间",
        )
        assert [row[1] for row in rows[1:]] == ["鞋子1", "鞋子2", "鞋子3"]

    def test_ruku002_auto_batch_add_three_products(self, qapp, monkeypatch, session):
        """RuKu002：混合手动批次与自动批次添加商品。"""
        presenter, rec = _new_storage(monkeypatch)
        _add_form_row(
            presenter,
            name="鞋子1",
            brand="品牌1",
            price=100.0,
            auto_batch=False,
            batch=1,
        )
        _add_form_row(
            presenter,
            name="鞋子2",
            brand="品牌2",
            price=200.0,
            auto_batch=False,
            batch=2,
        )
        _add_form_row(
            presenter,
            name="鞋子3",
            brand="品牌3",
            price=300.0,
            auto_batch=True,
        )
        assert len(_table_rows(presenter, 4)) == 3
        _save_storage(presenter, rec)

        inventories = session.query(model.Inventory).order_by(model.Inventory.id).all()
        assert len(inventories) == 3
        by_name = {inv.item_name: inv for inv in inventories}
        now = datetime.now()
        prefix = f"{now.year}{now.month:02d}"
        assert by_name["鞋子1"].batch.batch_serial_number == f"{prefix}001"
        assert by_name["鞋子2"].batch.batch_serial_number == f"{prefix}002"
        assert by_name["鞋子3"].batch.batch_serial_number == f"{prefix}001"
        batches = session.query(model.Batch).order_by(model.Batch.id).all()
        assert len(batches) == 2
        assert batches[-1].batch_serial_number == f"{prefix}002"
        assert HomeController().get_all_money() == 600.0
        assert list(Path(cfg.get(cfg.storage_path)).glob("入库信息*.xlsx"))

    def test_ruku003_manual_batch_ten_same_items(self, qapp, monkeypatch, session):
        """RuKu003：手动批次一次添加 10 件同商品。"""
        presenter, rec = _new_storage(monkeypatch)
        _add_form_row(
            presenter,
            name="鞋子1",
            brand="品牌1",
            price=100.0,
            quantity=10,
            auto_batch=False,
            batch=1,
        )
        assert len(_table_rows(presenter, 4)) == 10
        _save_storage(presenter, rec)

        inventories = session.query(model.Inventory).all()
        assert len(inventories) == 10
        now = datetime.now()
        prefix = f"{now.year}{now.month:02d}"
        assert all(
            inv.batch.batch_serial_number == f"{prefix}001" for inv in inventories
        )
        assert all(
            inv.item_name == "鞋子1" and inv.price == 100.0 for inv in inventories
        )
        assert HomeController().get_all_money() == 1000.0
        batches = session.query(model.Batch).order_by(model.Batch.id).all()
        assert len(batches) == 1
        assert batches[-1].batch_serial_number == f"{prefix}001"
        files = list(Path(cfg.get(cfg.storage_path)).glob("入库信息*.xlsx"))
        assert len(files) == 1
        rows = list(openpyxl.load_workbook(files[0]).active.iter_rows(values_only=True))
        assert len(rows) == 11

    def test_ruku004_enter_return_mode_cancel_and_confirm(self, qapp, monkeypatch):
        """RuKu004：退货模式进入、取消、重新确认与界面元素状态。"""
        presenter, rec = _new_storage(monkeypatch)
        view = presenter.get_view()
        switch = view.get_return_switch_button()
        assert switch.isChecked() is False
        assert view.get_table_widget().columnCount() == 4
        assert view.get_confirm_button().isHidden() is False
        assert view.get_return_lineedit().isHidden() is True
        assert view.get_return_pushbutton().isHidden() is True

        # 第一次进入退货模式并点击取消
        rec.dialog_result = False
        switch.setChecked(True)
        assert switch.isChecked() is False
        assert view.get_table_widget().columnCount() == 4
        assert view.get_confirm_button().isHidden() is False
        assert view.get_return_lineedit().isHidden() is True
        assert rec.has_infobar("info", "取消切换模式")

        # 重新进入退货模式并确认
        rec.dialog_result = True
        switch.setChecked(True)
        assert switch.isChecked() is True
        assert view.get_table_widget().columnCount() == 8
        headers = [
            view.get_table_widget().horizontalHeaderItem(i).text() for i in range(8)
        ]
        assert headers == [
            "名称",
            "品牌",
            "价格",
            "入库时间",
            "退货次数",
            "批次号",
            "波次号",
            "EAN13",
        ]
        assert view.get_confirm_button().isHidden() is True
        assert view.get_auto_switch_button().isHidden() is True
        assert view.get_clothes_name_lineedit().isHidden() is True
        assert view.get_return_lineedit().isHidden() is False
        assert view.get_return_pushbutton().isHidden() is False
        assert rec.has_infobar("success", "切换模式成功!")

    def test_ruku005_return_one_item_after_selling(
        self, qapp, monkeypatch, session, ean13_of
    ):
        """RuKu005：入库 -> 出库 -> 退货后的数据库状态检查。"""
        storage, storage_rec = _new_storage(monkeypatch)
        _add_form_row(
            storage,
            name="退货测试衣",
            brand="品牌",
            price=100.0,
            auto_batch=True,
        )
        _save_storage(storage, storage_rec)
        inv = session.query(model.Inventory).one()
        original_batch_id = inv.batch_id
        ean = ean13_of(inv.id)

        retrieval, retrieval_rec = _new_retrieval(monkeypatch)
        _run_retrieval(retrieval, retrieval_rec, ean)
        session.refresh(inv)
        assert inv.is_sold == 1
        assert inv.wave_id is not None

        storage2, storage2_rec = _new_storage(monkeypatch)
        view = storage2.get_view()
        storage2_rec.dialog_result = True
        view.get_return_switch_button().setChecked(True)
        view.get_return_lineedit().setText(ean)
        view.get_return_lineedit().returnPressed.emit()
        assert len(_table_rows(storage2, 8)) == 1
        _save_storage(storage2, storage2_rec)

        session.refresh(inv)
        assert inv.is_sold == 0
        assert inv.return_times == 1
        assert inv.wave_id is None
        assert inv.wave is None
        # 当前实现清空的是波次，批次保持原批次（原清单“批次是否清空”按当前代码为波次清空）
        assert inv.batch_id == original_batch_id


class TestChecklistRetrieval:
    def test_chuku001_normal_retrieval(
        self, qapp, monkeypatch, session, inventory_factory, ean13_of
    ):
        """ChuKu001：单个商品正常出库，检查波次、创建时间与 is_sold。"""
        inv = inventory_factory(item_name="出库衣", brand="品牌", price=88.0)
        presenter, rec = _new_retrieval(monkeypatch)
        ean = ean13_of(inv.id)
        _run_retrieval(presenter, rec, ean)

        session.refresh(inv)
        assert inv.is_sold == 1
        assert inv.wave is not None
        today = datetime.now()
        assert inv.wave.created_time.date() == today.date()
        serial = f"{today.year}{today.month:02d}{today.day:02d}001"
        assert inv.wave.wave_serial_number == serial
        assert inv.wave.wave_name == (
            f"{today.year}年{today.month:02d}月{today.day:02d}日第001波"
        )
        assert list(Path(cfg.get(cfg.retrieval_path)).glob("出库信息*.xlsx"))

    def test_chuku002_multiple_items_retrieval(
        self, qapp, monkeypatch, session, inventory_factory, ean13_of
    ):
        """ChuKu002：10 件不同商品一次性正常出库。"""
        inventories = [
            inventory_factory(
                item_name=f"商品{i}",
                brand=f"品牌{i}",
                price=float(10 + i),
            )
            for i in range(10)
        ]
        presenter, rec = _new_retrieval(monkeypatch)
        view = presenter.get_view()
        for inv in inventories:
            _scan(presenter, ean13_of(inv.id))
        assert len(_table_rows(presenter, 6)) == 10
        rec.dialog_result = True
        view.get_output_table_button().click()

        today = datetime.now()
        expected_serial = f"{today.year}{today.month:02d}{today.day:02d}001"
        wave_ids = set()
        for inv in inventories:
            session.refresh(inv)
            assert inv.is_sold == 1
            assert inv.wave is not None
            wave_ids.add(inv.wave_id)
            assert inv.wave.wave_serial_number == expected_serial
            assert inv.wave.created_time.date() == today.date()
        assert len(wave_ids) == 1

    def test_chuku003_auto_wave_sequence(
        self, qapp, monkeypatch, session, inventory_factory, ean13_of
    ):
        """ChuKu003（自动波次）：连续手动波次 1/2 后自动波次取最新第 2 波。"""
        presenter, rec = _new_retrieval(monkeypatch)
        inv1 = inventory_factory(item_name="商品1", price=10.0)
        inv2 = inventory_factory(item_name="商品2", price=20.0)
        inv3 = inventory_factory(item_name="商品3", price=30.0)

        _run_retrieval(presenter, rec, ean13_of(inv1.id), auto_wave=False, wave_value=1)
        _run_retrieval(presenter, rec, ean13_of(inv2.id), auto_wave=False, wave_value=2)
        row3 = _run_retrieval(presenter, rec, ean13_of(inv3.id), auto_wave=True)

        today = datetime.now()
        serial1 = f"{today.year}{today.month:02d}{today.day:02d}001"
        serial2 = f"{today.year}{today.month:02d}{today.day:02d}002"
        assert row3[3] == serial2
        for inv in (inv1, inv2, inv3):
            session.refresh(inv)
            assert inv.is_sold == 1
        assert inv1.wave.wave_serial_number == serial1
        assert inv2.wave.wave_serial_number == serial2
        assert inv3.wave.wave_serial_number == serial2

    def test_chuku003_overwrite_repeat_retrieval(
        self, qapp, monkeypatch, session, inventory_factory, ean13_of
    ):
        """ChuKu003（覆盖重复出库）：商品 3 再次出库并覆盖为第 1 波。"""
        presenter, rec = _new_retrieval(monkeypatch)
        inv1 = inventory_factory(item_name="商品1", price=10.0)
        inv2 = inventory_factory(item_name="商品2", price=20.0)
        inv3 = inventory_factory(item_name="商品3", price=30.0)

        _run_retrieval(presenter, rec, ean13_of(inv1.id), auto_wave=False, wave_value=1)
        _run_retrieval(presenter, rec, ean13_of(inv2.id), auto_wave=False, wave_value=2)
        _run_retrieval(presenter, rec, ean13_of(inv3.id), auto_wave=True)
        session.refresh(inv3)
        today = datetime.now()
        serial1 = f"{today.year}{today.month:02d}{today.day:02d}001"
        serial2 = f"{today.year}{today.month:02d}{today.day:02d}002"
        assert inv3.wave.wave_serial_number == serial2

        view = presenter.get_view()
        view.get_is_repeat_switch_button().setChecked(True)
        _run_retrieval(
            presenter,
            rec,
            ean13_of(inv3.id),
            auto_wave=False,
            wave_value=1,
        )
        session.refresh(inv3)
        assert inv3.is_sold == 1
        assert inv3.wave.wave_serial_number == serial1
        session.refresh(inv1)
        session.refresh(inv2)
        assert inv1.wave.wave_serial_number == serial1
        assert inv2.wave.wave_serial_number == serial2
