"""端到端业务流程测试：入库 → 出库 → 退货 → 再次出库。"""

from __future__ import annotations

from pathlib import Path

import openpyxl

from src.config import cfg
from src.presenter import retrieval_presenter as rp
from src.presenter import return_presenter as ret_p
from src.presenter import storage_presenter as sp
from src.presenter.retrieval_presenter import RetrievalPresenter
from src.presenter.return_presenter import ReturnPresenter
from src.presenter.storage_presenter import StoragePresenter
from tests.presenters.helpers import ImmediateQThreadWithReturn, MessageRecorder


def _storage(qapp, monkeypatch):
    monkeypatch.setattr(sp, "QThreadWithReturn", ImmediateQThreadWithReturn)
    presenter = StoragePresenter()
    rec = MessageRecorder()
    rec.attach(presenter.get_view())
    return presenter, rec


def _return(qapp, monkeypatch):
    monkeypatch.setattr(ret_p, "QThreadWithReturn", ImmediateQThreadWithReturn)
    presenter = ReturnPresenter()
    rec = MessageRecorder()
    rec.attach(presenter.get_view())
    return presenter, rec


def _retrieval(qapp, monkeypatch):
    monkeypatch.setattr(rp, "QThreadWithReturn", ImmediateQThreadWithReturn)
    presenter = RetrievalPresenter()
    rec = MessageRecorder()
    rec.attach(presenter.get_view())
    return presenter, rec


class TestEndToEnd:
    def test_full_business_flow(self, qapp, monkeypatch, session, opened_paths):
        from src.common.database.entity import model
        from src.common.database.utils.convert import EAN13Converter

        # 1. 入库：表单添加 2 件并导出
        storage, storage_rec = _storage(qapp, monkeypatch)
        view = storage.get_view()
        view.get_clothes_name_lineedit().setText("端到端衣")
        view.get_brand_lineedit().setText("端到端牌")
        view.get_price_doublespinbox().setValue(88.0)
        view.get_print_number_spinbox().setValue(2)
        view.get_confirm_button().click()
        storage_rec.dialog_result = True
        view.get_save_table_button().click()
        assert storage_rec.has_infobar("success", "导出成功！")
        inventories = session.query(model.Inventory).order_by(model.Inventory.id).all()
        assert len(inventories) == 2
        ean1 = EAN13Converter.convert_id_to_ean13(inventories[0].id)
        ean2 = EAN13Converter.convert_id_to_ean13(inventories[1].id)
        assert inventories[0].batch.batch_serial_number
        assert list(Path(cfg.get(cfg.storage_path)).glob("入库信息*.xlsx"))

        # 2. 出库：扫码两件并确认出库
        retrieval, retrieval_rec = _retrieval(qapp, monkeypatch)
        rview = retrieval.get_view()
        for ean in (ean1, ean2):
            rview.get_input_lineedit().setText(ean)
            rview.get_input_lineedit().returnPressed.emit()
        assert len(retrieval._table_handler.get_data()) == 2
        retrieval_rec.dialog_result = True
        rview.get_output_table_button().click()
        assert retrieval_rec.has_infobar("success", "导出成功")
        session.expire_all()
        inventories = session.query(model.Inventory).order_by(model.Inventory.id).all()
        assert all(i.is_sold == 1 and i.wave_id is not None for i in inventories)
        first_wave_id = inventories[0].wave_id
        assert list(Path(cfg.get(cfg.retrieval_path)).glob("出库信息*.xlsx"))

        # 3. 退货：第一件退货
        return_presenter, return_rec = _return(qapp, monkeypatch)
        sview = return_presenter.get_view()
        return_rec.dialog_result = True
        sview.get_input_lineedit().setText(ean1)
        sview.get_input_lineedit().returnPressed.emit()
        assert len(return_presenter._table_handler.get_data()) == 1
        sview.get_submit_table_button().click()
        assert return_rec.has_infobar("success", "修改成功！")
        session.expire_all()
        inv1 = session.get(model.Inventory, inventories[0].id)
        inv2 = session.get(model.Inventory, inventories[1].id)
        assert inv1.is_sold == 0 and inv1.return_times == 1 and inv1.wave_id is None
        assert inv2.is_sold == 1 and inv2.wave_id == first_wave_id
        assert list(Path(cfg.get(cfg.storage_path)).glob("退货信息*.xlsx"))

        # 4. 退货后的第一件可再次出库；第二件在未开启覆盖时拒绝，开启后允许覆盖
        retrieval2, retrieval2_rec = _retrieval(qapp, monkeypatch)
        rview2 = retrieval2.get_view()
        rview2.get_input_lineedit().setText(ean1)
        rview2.get_input_lineedit().returnPressed.emit()
        assert len(retrieval2._table_handler.get_data()) == 1
        rview2.get_input_lineedit().setText(ean2)
        rview2.get_input_lineedit().returnPressed.emit()
        assert retrieval2_rec.has_infobar("warning", "商品已经出库")
        rview2.get_is_repeat_switch_button().setChecked(True)
        rview2.get_input_lineedit().setText(ean2)
        rview2.get_input_lineedit().returnPressed.emit()
        assert len(retrieval2._table_handler.get_data()) == 2
        retrieval2_rec.dialog_result = True
        rview2.get_output_table_button().click()
        session.expire_all()
        inv1 = session.get(model.Inventory, inventories[0].id)
        inv2 = session.get(model.Inventory, inventories[1].id)
        assert inv1.is_sold == 1 and inv1.return_times == 1 and inv1.wave_id is not None
        assert inv2.is_sold == 1 and inv2.wave_id is not None
        assert openpyxl.load_workbook(
            next(Path(cfg.get(cfg.retrieval_path)).glob("出库信息*.xlsx"))
        )
