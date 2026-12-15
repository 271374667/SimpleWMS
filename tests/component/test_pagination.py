"""分页器组件测试。"""

from __future__ import annotations

import pytest

from src.component.pagination import Pagination


class TestPagination:
    def test_invalid_button_number_config_raises(self, qapp):
        with pytest.raises(ValueError):
            Pagination(max_button_number=3, left_button_number=2, right_button_number=2)

    def test_default_hidden_when_total_pages_less_equal_one(self, qapp):
        p = Pagination(total_pages=1)
        assert p.isHidden()
        assert p.lineEdit.isHidden()
        assert p.confirm_button.isHidden()
        assert p.get_current_page() == 1
        assert p.get_total_pages() == 1
        assert p.get_max_button_number() == 10
        assert p.get_left_button_number() == 4
        assert p.get_right_button_number() == 4

    def test_button_click_and_page_signals(self, qapp):
        p = Pagination(total_pages=5)
        pages = []
        p.get_current_page_signal().connect(pages.append)
        # 点击当前页不会更新
        p._on_button_clicked(1)
        assert pages == []
        p._on_button_clicked(3)
        assert p.get_current_page() == 3
        assert pages == [3]
        assert p.buttons
        # 点击按钮触发
        btn = next(b for b in p.buttons if getattr(b, "text", lambda: "")() == "5")
        btn.click()
        assert p.get_current_page() == 5

    def test_update_buttons_many_pages_ellipsis_branches(self, qapp):
        p = Pagination(total_pages=30)
        # 尾部省略号 + 前部省略号
        p.set_current_page(15)
        texts = [getattr(b, "text", lambda: "")() for b in p.buttons]
        assert "1" in texts and "..." in texts and "30" in texts
        # 靠近开头（右侧省略号）
        p.set_current_page(2)
        texts2 = [getattr(b, "text", lambda: "")() for b in p.buttons]
        assert "30" in texts2 and "..." in texts2
        # 靠近结尾（左侧省略号）
        p.set_current_page(29)
        texts3 = [getattr(b, "text", lambda: "")() for b in p.buttons]
        assert "1" in texts3 and "..." in texts3 and "30" in texts3

    def test_update_buttons_break_when_buttons_reach_total_pages(
        self, qapp, monkeypatch
    ):
        p = Pagination(total_pages=2)
        original_add = p._add_button

        def add_twice(page):
            original_add(page)
            p.buttons.append(p.buttons[-1])

        monkeypatch.setattr(p, "_add_button", add_twice)
        p.set_total_pages(2)
        assert p.get_total_pages() == 2

    def test_update_buttons_with_equal_max_window_and_no_label_branch(self, qapp):
        p = Pagination(total_pages=30, max_button_number=9)
        # 中间页窗口长度恰好等于 9，不进入扩展分支
        p.set_current_page(15)
        # 靠近尾部且 end_page == total_pages - 1 时不加省略号
        p.set_current_page(25)
        assert p.get_current_page() == 25
        # 计算 diff 且 start_page - diff <= 1 的分支
        p.set_current_page(3)
        assert p.get_current_page() == 3

    def test_current_page_button_found_after_non_matching_buttons(self, qapp):
        p = Pagination(total_pages=5)
        p.set_current_page(3)
        p._on_button_clicked(3)
        assert p.get_current_page() == 3

    def test_set_current_page_out_of_range_raises(self, qapp):
        p = Pagination(total_pages=3)
        with pytest.raises(ValueError):
            p.set_current_page(0)
        with pytest.raises(ValueError):
            p.set_current_page(4)

    def test_set_total_pages_show_and_hide(self, qapp, qtbot):
        p = Pagination(total_pages=1)
        qtbot.addWidget(p)
        p.set_total_pages(4)
        assert not p.isHidden()
        assert not p.lineEdit.isHidden()
        assert not p.confirm_button.isHidden()
        p.set_total_pages(1)
        assert p.isHidden()
        p.close()
        qapp.processEvents()

    def test_set_button_numbers_validation(self, qapp):
        p = Pagination(total_pages=5)
        p.set_max_button_number(9)
        assert p.get_max_button_number() == 9
        with pytest.raises(ValueError):
            p.set_max_button_number(8)
        p.set_left_button_number(3)
        assert p.get_left_button_number() == 3
        with pytest.raises(ValueError):
            p.set_left_button_number(6)
        p.set_right_button_number(5)
        assert p.get_right_button_number() == 5
        with pytest.raises(ValueError):
            p.set_right_button_number(6)

    def test_line_edit_jump_valid_out_of_range_and_non_digit(self, qapp):
        p = Pagination(total_pages=5)
        errors = []
        p.get_error_message_signal().connect(errors.append)
        p.lineEdit.setText("3")
        p._on_line_edit_return_pressed()
        assert p.get_current_page() == 3

        p.lineEdit.setText("9")
        p._on_line_edit_return_pressed()
        assert errors[-1] == "输入的页码超出范围"

        p.lineEdit.setText("abc")
        p._on_line_edit_return_pressed()
        assert errors[-1] == "输入的页码不是数字"

        p.lineEdit.setText("")
        p._on_line_edit_return_pressed()
        assert errors[-1] == "输入的页码不是数字"

    def test_confirm_button_click_triggers_jump(self, qapp):
        p = Pagination(total_pages=5)
        p.lineEdit.setText("2")
        p.confirm_button.click()
        assert p.get_current_page() == 2

    def test_total_pages_zero_hides(self, qapp):
        p = Pagination(total_pages=0)
        assert p.isHidden()
