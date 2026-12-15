"""邮箱设置对话框组件测试。"""

from __future__ import annotations

from types import SimpleNamespace

from PySide6.QtWidgets import QWidget

from src.component.email_setting_component import Demo, EmailSettingComponent


class TestEmailSettingComponent:
    def test_initial_state_and_valid_toggle(self, qapp):
        parent = QWidget()
        parent.resize(500, 400)
        comp = EmailSettingComponent(parent)
        assert comp.titleLabel.text() == "设置您的邮箱"
        assert comp.email_account.placeholderText() == "输入您的邮箱账号"
        assert "密钥" in comp.email_secret_key.placeholderText()
        assert comp.yesButton.text() == "确认设置"
        assert comp.cancelButton.text() == "取消"
        assert not comp.yesButton.isEnabled()
        assert "zhihu" in comp.help_label.url.toString()

        comp.valid()
        assert not comp.yesButton.isEnabled()
        comp.email_account.setText("a@qq.com")
        comp.valid()
        assert not comp.yesButton.isEnabled()
        comp.email_secret_key.setText("secret")
        comp.valid()
        assert comp.yesButton.isEnabled()

    def test_demo_show_dialog_cancel_and_confirm(self, qapp, monkeypatch, capsys):
        import src.component.email_setting_component as module

        class FakeDialog:
            result = False

            def __init__(self, parent=None):
                self.email_account = SimpleNamespace(text=lambda: "a@qq.com")
                self.email_secret_key = SimpleNamespace(text=lambda: "key")

            def exec(self):
                return FakeDialog.result

        monkeypatch.setattr(module, "EmailSettingComponent", FakeDialog)
        demo = Demo()
        demo.showDialog()
        assert capsys.readouterr().out == ""
        FakeDialog.result = True
        demo.showDialog()
        assert "a@qq.com key" in capsys.readouterr().out
