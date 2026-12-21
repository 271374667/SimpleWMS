"""SettingPresenter 数据库结构版本卡片测试。"""

from __future__ import annotations

from src.presenter import setting_presenter as sp
from src.presenter.setting_presenter import SettingPresenter


class FakeSchemaInfoDialog:
    instances: list["FakeSchemaInfoDialog"] = []

    def __init__(self, status_info, parent=None) -> None:
        self.status_info = status_info
        self.parent = parent
        self.exec_called = False

        class FakeClicked:
            def __init__(self) -> None:
                self.slots: list = []

            def connect(self, slot) -> None:
                self.slots.append(slot)

        class FakeButton:
            def __init__(self) -> None:
                self.clicked = FakeClicked()

        self.open_backup_button = FakeButton()
        FakeSchemaInfoDialog.instances.append(self)

    def exec(self) -> int:
        self.exec_called = True
        return 0


class TestSettingSchemaCard:
    def test_card_shows_current_schema_version(self, qapp):
        presenter = SettingPresenter()
        content = presenter.get_view().schema_version_card.contentLabel.text()
        assert "v2（最新）" in content

    def test_click_opens_schema_info_dialog(self, qapp, monkeypatch):
        FakeSchemaInfoDialog.instances = []
        monkeypatch.setattr(sp, "SchemaInfoDialog", FakeSchemaInfoDialog)
        presenter = SettingPresenter()
        presenter._schema_version_card_clicked()
        assert len(FakeSchemaInfoDialog.instances) == 1
        dialog = FakeSchemaInfoDialog.instances[0]
        assert dialog.exec_called is True
        assert dialog.status_info.current_version == 2
        assert dialog.status_info.is_up_to_date is True
