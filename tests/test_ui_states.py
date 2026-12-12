"""三态组件、面板与状态切换测试（offscreen）。"""

from __future__ import annotations

import pytest

from PySide6.QtWidgets import QApplication, QWidget

from remote_consult_dispatch.ui.main_window import MainWindow
from remote_consult_dispatch.ui.panels import ConclusionPanel, HistoryPanel, MissingDocsPanel
from remote_consult_dispatch.ui.states import (
    ICON_PATHS,
    EmptyState,
    ErrorState,
    LoadingState,
    StateStack,
    icon_pixmap,
)
from remote_consult_dispatch.ui.theme import THEME


@pytest.fixture(scope="module")
def qt_app():
    app = QApplication.instance() or QApplication([])
    yield app


def test_icon_pixmap_is_real_svg_and_has_no_emoji(qt_app):
    assert ICON_PATHS
    for name in ICON_PATHS:
        assert ICON_PATHS[name].isascii()
    pixmap = icon_pixmap("check", size=THEME.fonts["xl"][0])
    assert not pixmap.isNull()
    assert pixmap.width() == THEME.fonts["xl"][0]
    assert pixmap.height() == THEME.fonts["xl"][0]
    assert icon_pixmap("not-exists").isNull() is False


def test_state_widgets_have_fixed_object_names_and_messages(qt_app):
    loading = LoadingState()
    empty = EmptyState()
    error = ErrorState()
    assert loading.objectName() == "loadingState"
    assert empty.objectName() == "emptyState"
    assert error.objectName() == "errorState"
    for widget in (loading, empty, error):
        assert widget.findChild(QWidget, "stateTitle") is not None
        widget.set_message("自定义提示")
        assert widget.message() == "自定义提示"
    error.set_tone("offline")
    assert error.iconLabel.pixmap().isNull() is False


def test_state_stack_switches_pages(qt_app):
    stack = StateStack()
    stack.show()
    stack.show_loading("正在分析")
    assert stack.current_state == "loading"
    assert stack.loadingState.message() == "正在分析"
    stack.show_empty("暂无数据")
    assert stack.current_state == "empty"
    stack.show_error("加载失败", tone="offline")
    assert stack.current_state == "error"
    stack.show_content()
    assert stack.current_state == "content"
    stack.set_state("loading")
    assert stack.current_state == "loading"
    with pytest.raises(ValueError):
        stack.set_state("unknown")


def test_panels_display_and_edit(qt_app):
    missing = MissingDocsPanel()
    history = HistoryPanel()
    conclusion = ConclusionPanel()
    assert missing.objectName() == "missingDocsPanel"
    assert history.objectName() == "historyPanel"
    assert conclusion.objectName() == "conclusionPanel"

    missing.set_items([{"doc_code": "informed_consent", "doc_label": "知情同意书", "reason": "缺失"}])
    assert missing.count() == 1
    assert "知情同意书" in missing.items()[0]

    history.set_items([{"status": "returned", "returned_reason_code": "RX", "returned_reason_text": "要素不全"}])
    assert "RX" in history.items()[0]

    conclusion.set_text("已核对")
    assert conclusion.text() == "已核对"
    conclusion.clear()
    assert conclusion.toPlainText() == ""


def test_main_window_state_switching(qt_app, sample_request):
    window = MainWindow()
    window.show()
    for name in (
        "queueView", "elementTableView", "missingDocsPanel", "historyPanel",
        "conclusionPanel", "stateLabel", "alertBar", "submitButton",
        "emptyState", "loadingState", "errorState", "rawTextEdit",
    ):
        assert window.findChild(QWidget, name) is not None, name

    window.set_requests([sample_request])
    window.set_state("empty")
    assert window.emptyState.isVisible()
    window.set_state("loading")
    assert window.loadingState.isVisible()
    window.set_state("error")
    assert window.errorState.isVisible()
    window.set_state("degraded")
    assert window.alertBar.isVisible()
    assert "降级" in window.alertText.text()
    assert window.elementTableView.isVisible()
    window.set_state("submitted")
    assert not window.alertBar.isVisible()
    assert window.stateStack.current_state == "content"
