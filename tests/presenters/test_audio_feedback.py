"""Presenter 音频反馈测试：逐件扫码音效、失败短词、确认读回与成功播报。"""

from __future__ import annotations

import pytest

from src.common.audio.sound_effect import SoundEffect
from src.common.audio.speech_text import SpeechText
from src.presenter import retrieval_presenter as rp
from src.presenter import return_presenter as ret_p
from src.presenter import storage_presenter as sp
from src.presenter.retrieval_presenter import RetrievalPresenter
from src.presenter.return_presenter import ReturnPresenter
from src.presenter.storage_presenter import StoragePresenter
from tests.presenters.helpers import (
    AudioRecorder,
    ImmediateQThreadWithReturn,
    MessageRecorder,
)


@pytest.fixture
def audio(monkeypatch):
    rec = AudioRecorder()
    monkeypatch.setattr(
        "src.utils.audio_service.AudioService.instance",
        classmethod(lambda cls: rec),
    )
    return rec


@pytest.fixture
def retrieval(qapp, monkeypatch, audio):
    monkeypatch.setattr(rp, "QThreadWithReturn", ImmediateQThreadWithReturn)
    presenter = RetrievalPresenter()
    rec = MessageRecorder()
    rec.attach(presenter.get_view())
    return presenter, rec


@pytest.fixture
def storage(qapp, monkeypatch, audio):
    monkeypatch.setattr(sp, "QThreadWithReturn", ImmediateQThreadWithReturn)
    presenter = StoragePresenter()
    rec = MessageRecorder()
    rec.attach(presenter.get_view())
    return presenter, rec


@pytest.fixture
def return_page(qapp, monkeypatch, audio):
    monkeypatch.setattr(ret_p, "QThreadWithReturn", ImmediateQThreadWithReturn)
    presenter = ReturnPresenter()
    rec = MessageRecorder()
    rec.attach(presenter.get_view())
    return presenter, rec


def _scan(presenter: RetrievalPresenter, ean: str) -> None:
    view = presenter.get_view()
    view.get_input_lineedit().setText(ean)
    view.get_confirm_input_button().click()


class TestRetrievalAudioFeedback:
    def test_scan_success_plays_only_result_sound(
        self, retrieval, audio, inventory_factory, ean13_of
    ):
        presenter, _ = retrieval
        inv = inventory_factory(item_name="衣", brand="牌", price=10.0, is_sold=0)
        _scan(presenter, ean13_of(inv.id))
        assert audio.scan_results == [True]
        assert audio.spoken == []
        assert audio.prefetched  # 表格变化后预拼接确认句

    def test_scan_failures_play_result_sound_and_short_voice(
        self, retrieval, audio, inventory_factory, ean13_of
    ):
        presenter, _ = retrieval
        _scan(presenter, "abc")
        _scan(presenter, "123")
        _scan(presenter, "0000000000018")
        _scan(presenter, ean13_of(9999))
        assert audio.scan_results == [False, False, False, False]
        assert all(text == SpeechText.ERR_BARCODE for text in audio.spoken[:3])
        assert audio.spoken[3] == SpeechText.ERR_NOT_FOUND

        inv = inventory_factory(item_name="衣", brand="牌", price=10.0, is_sold=0)
        ean = ean13_of(inv.id)
        _scan(presenter, ean)
        audio.spoken.clear()
        _scan(presenter, ean)  # 重复添加
        assert audio.spoken == [SpeechText.ERR_DUP]
        assert audio.scan_results[-1] is False

        sold = inventory_factory(item_name="售", brand="牌", price=10.0, is_sold=1)
        _scan(presenter, ean13_of(sold.id))
        assert audio.spoken[-1] == SpeechText.ERR_SOLD
        assert audio.scan_results[-1] is False

    def test_export_reads_back_and_announces_success(
        self, retrieval, audio, inventory_factory, ean13_of
    ):
        presenter, rec = retrieval
        view = presenter.get_view()
        rec.dialog_result = True
        inv = inventory_factory(item_name="衣", brand="牌", price=10.0, is_sold=0)
        _scan(presenter, ean13_of(inv.id))
        audio.spoken.clear()
        audio.effects.clear()
        view.get_output_table_button().click()
        assert audio.spoken[0] == SpeechText.outbound_confirm(1, [1])
        assert audio.spoken[-1] == SpeechText.outbound_success(1)
        assert SoundEffect.SUCCESS in audio.effects

    def test_export_no_data_plays_error_and_voice(self, retrieval, audio):
        presenter, _ = retrieval
        presenter.get_view().get_output_table_button().click()
        assert audio.effects == [SoundEffect.ERROR]
        assert audio.spoken == [SpeechText.SYS_NO_DATA]

    def test_clear_and_delete_row_play_effect_and_voice(
        self, retrieval, audio, inventory_factory, ean13_of
    ):
        presenter, rec = retrieval
        view = presenter.get_view()
        inv = inventory_factory(item_name="衣", brand="牌", price=10.0, is_sold=0)
        _scan(presenter, ean13_of(inv.id))
        audio.effects.clear()
        audio.spoken.clear()

        view.get_table_widget().setCurrentCell(0, 0)
        rec.dialog_result = True
        view.get_delete_current_row_button().click()
        assert audio.effects[-1] is SoundEffect.DROP
        assert audio.spoken[-1] == SpeechText.SYS_ROW_DELETED

        rec.dialog_result = True
        view.get_clear_table_button().click()
        assert audio.effects[-1] is SoundEffect.CLEAR
        assert audio.spoken[-1] == SpeechText.SYS_CLEARED

    @pytest.mark.parametrize(
        ("error_message", "expected_voice"),
        [
            ("boom", SpeechText.ERR_RETRIEVAL_FAIL),
            ("已经写入数据库，但导出失败", SpeechText.ERR_RETRIEVAL_EXPORT_FAIL),
        ],
    )
    def test_export_failure_plays_error_and_voice(
        self,
        retrieval,
        audio,
        inventory_factory,
        ean13_of,
        monkeypatch,
        error_message,
        expected_voice,
    ):
        presenter, rec = retrieval
        view = presenter.get_view()
        rec.dialog_result = True
        inv = inventory_factory(item_name="衣", brand="牌", price=10.0, is_sold=0)
        _scan(presenter, ean13_of(inv.id))
        audio.effects.clear()
        audio.spoken.clear()

        def fail_export(_data):
            raise RuntimeError(error_message)

        monkeypatch.setattr(presenter.get_model(), "export_data", fail_export)
        view.get_output_table_button().click()
        assert audio.effects[-1] is SoundEffect.ERROR
        assert audio.spoken[-1] == expected_voice


class TestStorageAudioFeedback:
    def test_validation_failures_play_short_voices(self, storage, audio):
        presenter, _ = storage
        view = presenter.get_view()
        view.get_confirm_button().click()
        assert audio.effects[-1] is SoundEffect.ERROR
        assert audio.spoken[-1] == SpeechText.ERR_NEED_NAME

        view.get_clothes_name_lineedit().setText("衣")
        view.get_confirm_button().click()
        assert audio.spoken[-1] == SpeechText.ERR_NEED_BRAND

        view.get_brand_lineedit().setText("牌")
        view.get_price_doublespinbox().setValue(0)
        view.get_confirm_button().click()
        assert audio.spoken[-1] == SpeechText.ERR_NEED_PRICE

    def test_add_rows_success_plays_success_and_voice(self, storage, audio):
        presenter, _ = storage
        view = presenter.get_view()
        view.get_clothes_name_lineedit().setText("衣")
        view.get_brand_lineedit().setText("牌")
        view.get_price_doublespinbox().setValue(12.5)
        view.get_print_number_spinbox().setValue(3)
        view.get_confirm_button().click()
        assert SoundEffect.SUCCESS in audio.effects
        assert audio.spoken[-1] == SpeechText.storage_added(3, [1])

    def test_export_readback_and_success_voice(
        self, storage, audio, inventory_factory, ean13_of
    ):
        presenter, rec = storage
        view = presenter.get_view()
        rec.dialog_result = True
        view.get_clothes_name_lineedit().setText("衣")
        view.get_brand_lineedit().setText("牌")
        view.get_price_doublespinbox().setValue(12.5)
        view.get_print_number_spinbox().setValue(2)
        view.get_confirm_button().click()
        audio.spoken.clear()
        view.get_save_table_button().click()
        assert audio.spoken[0] == SpeechText.storage_confirm(2, [1])
        assert audio.spoken[-1] == SpeechText.storage_success(2)
        assert SoundEffect.SUCCESS in audio.effects

    def test_export_no_data_voice(self, storage, audio):
        presenter, _ = storage
        presenter.get_view().get_save_table_button().click()
        assert audio.effects == [SoundEffect.ERROR]
        assert audio.spoken == [SpeechText.SYS_NO_DATA]

    def test_clear_and_delete_row_play_effect_and_voice(self, storage, audio):
        presenter, rec = storage
        view = presenter.get_view()
        view.get_clothes_name_lineedit().setText("衣")
        view.get_brand_lineedit().setText("牌")
        view.get_price_doublespinbox().setValue(12.5)
        view.get_print_number_spinbox().setValue(1)
        view.get_confirm_button().click()
        audio.effects.clear()
        audio.spoken.clear()

        view.get_table_widget().setCurrentCell(0, 0)
        rec.dialog_result = True
        view.get_delete_current_row_button().click()
        assert audio.effects[-1] is SoundEffect.DROP
        assert audio.spoken[-1] == SpeechText.SYS_ROW_DELETED

        rec.dialog_result = True
        view.get_clear_table_button().click()
        assert audio.effects[-1] is SoundEffect.CLEAR
        assert audio.spoken[-1] == SpeechText.SYS_CLEARED

    @pytest.mark.parametrize(
        ("error_message", "expected_voice"),
        [
            ("boom", SpeechText.ERR_STORAGE_FAIL),
            ("已经写入数据库，但导出失败", SpeechText.ERR_STORAGE_EXPORT_FAIL),
        ],
    )
    def test_normal_export_failure_plays_error_and_voice(
        self,
        storage,
        audio,
        monkeypatch,
        error_message,
        expected_voice,
    ):
        presenter, rec = storage
        view = presenter.get_view()
        rec.dialog_result = True
        view.get_clothes_name_lineedit().setText("衣")
        view.get_brand_lineedit().setText("牌")
        view.get_price_doublespinbox().setValue(12.5)
        view.get_print_number_spinbox().setValue(1)
        view.get_confirm_button().click()
        audio.effects.clear()
        audio.spoken.clear()

        def fail_export(_data):
            raise RuntimeError(error_message)

        monkeypatch.setattr(presenter.get_model(), "export_data", fail_export)
        view.get_save_table_button().click()
        assert audio.effects[-1] is SoundEffect.ERROR
        assert audio.spoken[-1] == expected_voice

class TestReturnAudioFeedback:
    def test_return_scan_feedback(
        self, return_page, audio, inventory_factory, wave_factory, ean13_of
    ):
        presenter, _ = return_page
        view = presenter.get_view()
        line = view.get_input_lineedit()

        line.setText("abc")
        line.returnPressed.emit()
        assert audio.scan_results[-1] is False
        assert audio.spoken[-1] == SpeechText.ERR_BARCODE

        wave = wave_factory("20240101001")
        inv = inventory_factory(
            item_name="衣", brand="牌", price=10.0, is_sold=1, wave=wave
        )
        ean = ean13_of(inv.id)
        line.setText(ean)
        line.returnPressed.emit()
        assert audio.scan_results[-1] is True

    def test_export_readback_and_success_voice(
        self, return_page, audio, inventory_factory, wave_factory, ean13_of
    ):
        presenter, rec = return_page
        view = presenter.get_view()
        rec.dialog_result = True
        wave = wave_factory("20240101001")
        inv = inventory_factory(
            item_name="衣", brand="牌", price=10.0, is_sold=1, wave=wave
        )
        line = view.get_input_lineedit()
        line.setText(ean13_of(inv.id))
        line.returnPressed.emit()
        audio.spoken.clear()
        audio.effects.clear()
        view.get_submit_table_button().click()
        assert audio.spoken[0] == SpeechText.return_confirm(1)
        assert audio.spoken[-1] == SpeechText.return_success(1)
        assert SoundEffect.SUCCESS in audio.effects

    def test_export_no_data_voice(self, return_page, audio):
        presenter, _ = return_page
        presenter.get_view().get_submit_table_button().click()
        assert audio.effects == [SoundEffect.ERROR]
        assert audio.spoken == [SpeechText.SYS_NO_DATA]

    def test_clear_and_delete_row_play_effect_and_voice(
        self, return_page, audio, inventory_factory, wave_factory, ean13_of
    ):
        presenter, rec = return_page
        view = presenter.get_view()
        wave = wave_factory("20240101001")
        inv = inventory_factory(
            item_name="衣", brand="牌", price=10.0, is_sold=1, wave=wave
        )
        line = view.get_input_lineedit()
        line.setText(ean13_of(inv.id))
        line.returnPressed.emit()
        audio.effects.clear()
        audio.spoken.clear()

        view.get_table_widget().setCurrentCell(0, 0)
        rec.dialog_result = True
        view.get_delete_current_row_button().click()
        assert audio.effects[-1] is SoundEffect.DROP
        assert audio.spoken[-1] == SpeechText.SYS_ROW_DELETED

        rec.dialog_result = True
        view.get_clear_table_button().click()
        assert audio.effects[-1] is SoundEffect.CLEAR
        assert audio.spoken[-1] == SpeechText.SYS_CLEARED

    def test_return_export_failure_plays_error_and_voice(
        self, return_page, audio, inventory_factory, wave_factory, ean13_of, monkeypatch
    ):
        presenter, rec = return_page
        view = presenter.get_view()
        rec.dialog_result = True
        wave = wave_factory("20240101001")
        inv = inventory_factory(
            item_name="衣", brand="牌", price=10.0, is_sold=1, wave=wave
        )
        line = view.get_input_lineedit()
        line.setText(ean13_of(inv.id))
        line.returnPressed.emit()
        audio.effects.clear()
        audio.spoken.clear()

        def fail_export(_data):
            raise RuntimeError("已经写入数据库，但导出失败")

        monkeypatch.setattr(presenter.get_model(), "export_return_data", fail_export)
        view.get_submit_table_button().click()
        assert audio.effects[-1] is SoundEffect.ERROR
        assert audio.spoken[-1] == SpeechText.ERR_RETURN_EXPORT_FAIL
