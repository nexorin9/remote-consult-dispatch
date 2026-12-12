"""远程会诊派单主窗口：深色侧栏 + 浅色内容区 + 9 列要素表主角。"""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFontDatabase, QIcon, QKeySequence, QShortcut, QTextCursor
from PySide6.QtWidgets import (
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from .element_table_view import ElementTableView
from .panels import ConclusionPanel, HistoryPanel, MissingDocsPanel
from .queue_view import STATE_LABELS as QUEUE_STATE_LABELS
from .queue_view import QueueFilterBar, QueueView, state_text
from .states import StateStack, icon_pixmap
from .theme import THEME, build_qss
from .tray import TrayIcon

STATE_LABELS: dict[str, str] = {
    "submitted": "待分析",
    "analyzing": "分析中",
    "draft": "待确认",
    "review": "待复核",
    "submitted_dispatch": "待派单",
    "dispatched": "已派单",
    "returned": "已退回",
    "offline": "离线排队",
    "error": "异常",
    "degraded": "降级运行",
    "loading": "加载中",
    "empty": "暂无数据",
    "content": "待确认",
}
_VIEW_STATES = {"loading", "analyzing", "empty", "error"}
_ALERT_STATES = {
    "offline": ("offline", "平台不可达，申请单已进入离线队列，恢复后自动重试。"),
    "degraded": ("degraded", "部分分析能力降级，以下要素未经模型归类，请逐条核对。"),
    "error": ("danger", "加载失败，请检查配置与网络后重试。"),
    "returned": ("warning", "本单曾被退回，请先查看历史退回原因。"),
}
_SIDEBAR_WIDTH = THEME.spacing["page"] * 8
_HEADER_HEIGHT = THEME.spacing["page"] * 2
_QUEUE_HEIGHT = THEME.spacing["page"] * 7
_NARROW_WIDTH = THEME.spacing["page"] * 28
_COMPACT_WIDTH = THEME.spacing["page"] * 36

# 跨平台 CJK 回退：宿主缺 PingFang / 微软雅黑时按设计基线落到思源黑体一类。
_CJK_FALLBACKS = ("Noto Sans SC", "Source Han Sans SC", "SimHei", "DengXian")


def stylesheet() -> str:
    """返回注入字体回退后的主题 QSS（令牌本体仍来自 theme.build_qss）。"""
    qss = build_qss()
    installed = set(QFontDatabase.families())
    fallbacks = [f'"{name}"' for name in _CJK_FALLBACKS if name in installed]
    if fallbacks:
        qss = qss.replace(THEME.font_family, THEME.font_family + ", " + ", ".join(fallbacks), 1)
    return qss


class MainWindow(QMainWindow):
    """要素核对与派单主界面。"""

    requestSelected = Signal(str)
    submitRequested = Signal(str, object)

    def __init__(
        self,
        dao: Any = None,
        settings: Any = None,
        degraded: bool = False,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("MainWindow")
        self.setWindowTitle("远程会诊派单 · 要素核对工作台")
        self.resize(_NARROW_WIDTH + THEME.spacing["page"] * 17, THEME.spacing["page"] * 28)
        self.setMinimumWidth(1)
        self.setMinimumHeight(1)
        self.setStyleSheet(stylesheet())

        self.dao = dao
        self.settings = settings
        self.degraded = bool(degraded)
        self._requests: list[dict] = []
        self._request_id = ""
        self._tray: TrayIcon | None = None
        self._force_quit = False
        self._offline = False

        central = QWidget(self)
        central.setObjectName("centralWidget")
        self.setCentralWidget(central)
        root = QHBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        self.sidebar = self._build_sidebar()
        root.addWidget(self.sidebar)

        self.contentArea = QWidget(central)
        self.contentArea.setObjectName("contentArea")
        content_layout = QVBoxLayout(self.contentArea)
        content_layout.setContentsMargins(
            THEME.spacing["lg"], THEME.spacing["md"], THEME.spacing["lg"], THEME.spacing["md"]
        )
        content_layout.setSpacing(THEME.spacing["md"])
        content_layout.addWidget(self._build_header())

        self.stateStack = StateStack(self.contentArea)
        self.loadingState = self.stateStack.loadingState
        self.emptyState = self.stateStack.emptyState
        self.errorState = self.stateStack.errorState
        self.bodyWidget = self._build_body()
        self.stateStack.set_content_widget(self.bodyWidget)
        content_layout.addWidget(self.stateStack, 1)

        footer = QFrame(self.contentArea)
        footer.setObjectName("footerBar")
        footer_layout = QHBoxLayout(footer)
        footer_layout.setContentsMargins(0, 0, 0, 0)
        footer_layout.setSpacing(THEME.spacing["sm"])
        footer_layout.addStretch(1)
        footer_layout.addWidget(self.submitButton)
        content_layout.addWidget(footer)

        root.addWidget(self.contentArea, 1)

        self.set_state("degraded" if self.degraded else "submitted")
        self._sync_submit()
        self._install_shortcuts()
        self._apply_responsive()

    # ------------------------------------------------------------------ 构建 UI
    def _build_sidebar(self) -> QFrame:
        sidebar = QFrame(self)
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(_SIDEBAR_WIDTH)
        layout = QVBoxLayout(sidebar)
        layout.setContentsMargins(
            THEME.spacing["lg"], THEME.spacing["xl"], THEME.spacing["lg"], THEME.spacing["lg"]
        )
        layout.setSpacing(THEME.spacing["sm"])

        logo = QLabel(sidebar)
        logo.setObjectName("sidebarIcon")
        logo.setPixmap(icon_pixmap("dispatch", THEME.fonts["2xl"][0] * 2, THEME.colors["sidebar_text"]))
        layout.addWidget(logo)

        title = QLabel("远程会诊派单", sidebar)
        title.setObjectName("SidebarTitle")
        layout.addWidget(title)
        subtitle = QLabel("要素核对工作台", sidebar)
        subtitle.setObjectName("SidebarMuted")
        layout.addWidget(subtitle)

        layout.addSpacing(THEME.spacing["xxl"])
        for name, text, icon_name in (
            ("navQueue", "待派单队列", "queue"),
            ("navElements", "要素核对", "check"),
            ("navHistory", "历史退回", "history"),
        ):
            button = QPushButton(text, sidebar)
            button.setObjectName(name)
            button.setIcon(QIcon(icon_pixmap(icon_name, THEME.fonts["lg"][0] * 2, THEME.colors["sidebar_text"])))
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.clicked.connect(lambda _checked=False, n=name: self._on_nav(n))
            layout.addWidget(button)

        layout.addStretch(1)
        self.sidebarStatus = QLabel("本地运行 · 数据脱敏", sidebar)
        self.sidebarStatus.setObjectName("SidebarMuted")
        layout.addWidget(self.sidebarStatus)
        return sidebar

    def _build_header(self) -> QFrame:
        header = QFrame(self.contentArea)
        header.setObjectName("headerBar")
        header.setFixedHeight(_HEADER_HEIGHT)
        layout = QHBoxLayout(header)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(THEME.spacing["sm"])

        title = QLabel("今日待派单", header)
        title.setObjectName("Title")
        layout.addWidget(title)

        self.stateLabel = QLabel("待确认", header)
        self.stateLabel.setObjectName("stateLabel")
        layout.addWidget(self.stateLabel)

        self.alertBar = QFrame(header)
        self.alertBar.setObjectName("alertBar")
        alert_layout = QHBoxLayout(self.alertBar)
        alert_layout.setContentsMargins(THEME.spacing["sm"], THEME.spacing["xs"], THEME.spacing["sm"], THEME.spacing["xs"])
        self.alertText = QLabel("", self.alertBar)
        self.alertText.setObjectName("alertText")
        self.alertText.setWordWrap(True)
        alert_layout.addWidget(self.alertText)
        self.alertBar.setVisible(False)
        layout.addWidget(self.alertBar, 1)

        self.panelsToggle = QPushButton("显示辅助面板", header)
        self.panelsToggle.setObjectName("panelsToggle")
        self.panelsToggle.setCheckable(True)
        self.panelsToggle.toggled.connect(self._on_panels_toggled)
        layout.addWidget(self.panelsToggle)

        refresh = QPushButton("刷新", header)
        refresh.setObjectName("refreshButton")
        refresh.setIcon(QIcon(icon_pixmap("refresh", THEME.fonts["lg"][0] * 2)))
        refresh.clicked.connect(self.refresh)
        layout.addWidget(refresh)
        return header

    def _build_body(self) -> QWidget:
        body = QWidget(self.stateStack)
        body.setObjectName("bodyWidget")
        layout = QHBoxLayout(body)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(THEME.spacing["md"])

        self.leftColumn = QWidget(body)
        self.leftColumn.setObjectName("leftColumn")
        left_layout = QVBoxLayout(self.leftColumn)
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.setSpacing(THEME.spacing["sm"])

        self.filterBar = QueueFilterBar(self.leftColumn)
        self.filterBar.filtersChanged.connect(self._on_filters_changed)
        left_layout.addWidget(self.filterBar)

        self.queueView = QueueView(self.leftColumn)
        self.queueView.setFixedHeight(_QUEUE_HEIGHT)
        self.queueView.requestSelected.connect(self._on_request_selected)
        left_layout.addWidget(self.queueView)

        toolbar = QFrame(self.leftColumn)
        toolbar.setObjectName("elementToolbar")
        toolbar_layout = QHBoxLayout(toolbar)
        toolbar_layout.setContentsMargins(0, 0, 0, 0)
        toolbar_layout.setSpacing(THEME.spacing["sm"])
        section = QLabel("要素草稿（9 列）", toolbar)
        section.setObjectName("Section")
        toolbar_layout.addWidget(section)
        toolbar_layout.addStretch(1)
        for name, text, icon_name, handler in (
            ("confirmButton", "确认", "check", self.confirm_selected),
            ("editButton", "改写", "document", self.edit_selected),
            ("rejectButton", "驳回", "close", self.reject_selected),
        ):
            button = QPushButton(text, toolbar)
            button.setObjectName(name)
            button.setIcon(QIcon(icon_pixmap(icon_name, THEME.fonts["lg"][0] * 2)))
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.clicked.connect(handler)
            toolbar_layout.addWidget(button)
        left_layout.addWidget(toolbar)

        self.elementTableView = ElementTableView(self.leftColumn)
        self.elementTableView.rowsChanged.connect(self._sync_submit)
        self.elementTableView.elementChanged.connect(self._on_element_changed)
        self.elementTableView.jumpRequested.connect(self._on_jump_requested)
        left_layout.addWidget(self.elementTableView, 1)

        raw_group = QGroupBox("原文证据（可定位片段）", self.leftColumn)
        raw_group.setObjectName("rawTextGroup")
        raw_layout = QVBoxLayout(raw_group)
        raw_layout.setContentsMargins(THEME.spacing["sm"], THEME.spacing["sm"], THEME.spacing["sm"], THEME.spacing["sm"])
        self.rawTextEdit = QPlainTextEdit(raw_group)
        self.rawTextEdit.setObjectName("rawTextEdit")
        self.rawTextEdit.setReadOnly(True)
        self.rawTextEdit.setFixedHeight(THEME.spacing["page"] * 3)
        raw_layout.addWidget(self.rawTextEdit)
        left_layout.addWidget(raw_group)

        self.rightColumn = QWidget(body)
        self.rightColumn.setObjectName("rightColumn")
        right_layout = QVBoxLayout(self.rightColumn)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(THEME.spacing["sm"])
        self.missingDocsPanel = MissingDocsPanel(self.rightColumn)
        self.historyPanel = HistoryPanel(self.rightColumn)
        self.conclusionPanel = ConclusionPanel(self.rightColumn)
        right_layout.addWidget(self.missingDocsPanel)
        right_layout.addWidget(self.historyPanel)
        right_layout.addWidget(self.conclusionPanel, 1)

        self.submitButton = QPushButton("提交派单", body)
        self.submitButton.setObjectName("submitButton")
        self.submitButton.setCursor(Qt.CursorShape.PointingHandCursor)
        self.submitButton.clicked.connect(self.submit)

        splitter = QSplitter(Qt.Orientation.Horizontal, body)
        splitter.setObjectName("mainSplitter")
        splitter.addWidget(self.leftColumn)
        splitter.addWidget(self.rightColumn)
        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 1)
        splitter.setChildrenCollapsible(False)
        layout.addWidget(splitter, 1)
        self.splitter = splitter
        return body

    def _install_shortcuts(self) -> None:
        refresh = QShortcut(QKeySequence("F5"), self)
        refresh.activated.connect(self.refresh)
        confirm = QShortcut(QKeySequence("Ctrl+Return"), self)
        confirm.activated.connect(self.confirm_selected)

    # ------------------------------------------------------------------ 公共接口
    def set_requests(self, requests: list[dict]) -> None:
        """载入队列；同时刷新筛选选项与托盘待派单数。"""
        self._requests = list(requests or [])
        self.queueView.set_requests(self._requests)
        self.filterBar.set_options(
            [str(r.get("source_org", "")) for r in self._requests],
            [str(r.get("specialty_requested", "")) for r in self._requests],
            [state_text(str(r.get("state", ""))) for r in self._requests],
        )
        if not self._requests:
            self.set_state("empty")
        elif self.stateStack.current_state == "empty":
            self.stateStack.show_content()
        if self._requests and not self.queueView.selected_request_id():
            self.queueView.selectRow(0)
            first = self.queueView.visible_requests()
            if first:
                self._load_request_by_id(str(first[0].get("request_id", "")))
        self._sync_tray()

    def set_elements(self, rows: list[dict]) -> None:
        self.elementTableView.set_rows(rows)
        self._sync_submit()
        self._sync_tray()

    def set_raw_text(self, text: str) -> None:
        self.rawTextEdit.setPlainText(str(text or ""))

    def set_state(self, name: str) -> None:
        """切换业务状态；loading/empty/error 切三态，其余更新标签与告警。"""
        name = str(name)
        self.stateLabel.setText(STATE_LABELS.get(name, name))
        if name in _VIEW_STATES:
            if name in {"loading", "analyzing"}:
                self.stateStack.show_loading()
            elif name == "empty":
                self.stateStack.show_empty()
            else:
                self.stateStack.show_error()
        else:
            self.stateStack.show_content()
        if name in _ALERT_STATES:
            tone, message = _ALERT_STATES[name]
            self.show_alert(message, tone)
        else:
            self.clear_alert()
        self._sync_tray()

    def refresh(self) -> None:
        """从 dao 重载队列与当前单要素；离线时保留上次快照。"""
        if self.dao is not None:
            try:
                requests = self.dao.list_requests()
            except Exception as exc:  # 数据层异常只降级，不阻断界面
                self.show_alert(f"读取本地队列失败：{exc}", "error")
            else:
                self.set_requests(requests)
        visible = self.queueView.visible_requests()
        if visible:
            selected = self.queueView.selected_request_id() or str(visible[0].get("request_id", ""))
            self._load_request_by_id(selected)
        self.stateStack.show_content()
        self._sync_submit()

    def show_alert(self, message: str, tone: str = "warning") -> None:
        color = THEME.colors.get(tone, THEME.colors["warning"])
        soft = THEME.colors.get(f"{tone}_soft", THEME.colors["warning_soft"])
        self.alertText.setText(message)
        self.alertBar.setStyleSheet(
            f"QFrame#alertBar {{ background-color: {soft}; border: 1px solid {color}; "
            f"border-radius: {THEME.radius['sm']}px; }}"
            f"QLabel#alertText {{ color: {color}; font-size: {THEME.fonts['sm'][0]}px; }}"
        )
        self.alertBar.setVisible(True)

    def clear_alert(self) -> None:
        self.alertBar.setVisible(False)
        self.alertText.clear()

    def attach_tray(self, tray: TrayIcon | None) -> None:
        self._tray = tray
        if tray is not None:
            tray.restoreRequested.connect(self.restore)
        self._sync_tray()

    def restore(self) -> None:
        self._force_quit = False
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def quit(self) -> None:
        self._force_quit = True
        self.close()

    # ------------------------------------------------------------------ 交互动作
    def confirm_selected(self) -> bool:
        return self.elementTableView.confirm_selected()

    def edit_selected(self) -> bool:
        return self.elementTableView.edit_selected()

    def reject_selected(self) -> bool:
        return self.elementTableView.reject_selected()

    def submit(self) -> bool:
        """全部确认后弹二次确认框，随后发出 submitRequested 信号。"""
        pending = self.elementTableView.unconfirmed_count()
        if pending:
            return False
        answer = QMessageBox.question(
            self,
            "提交派单",
            f"确认将申请单 {self._request_id or '当前单'} 提交派单吗？",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return False
        self.submitRequested.emit(self._request_id, self.elementTableView.rows())
        return True

    def _on_nav(self, name: str) -> None:
        if name == "navQueue":
            self.stateStack.show_content()
            self.queueView.setFocus()
        elif name == "navElements":
            self.stateStack.show_content()
            self.elementTableView.setFocus()
        elif name == "navHistory":
            self.stateStack.show_content()
            self.historyPanel.listWidget.setFocus()

    def _on_panels_toggled(self, checked: bool) -> None:
        self.rightColumn.setVisible(checked)

    def _on_filters_changed(self, values: dict) -> None:
        org = values.get("source_org") or None
        specialty = values.get("specialty_requested") or None
        state = values.get("state") or None
        reversed_states = {label: key for key, label in QUEUE_STATE_LABELS.items()}
        if state in reversed_states:
            state = reversed_states[state]
        self.queueView.set_filters(org, specialty, state)

    def _on_request_selected(self, request_id: str) -> None:
        self._load_request_by_id(request_id)
        self.requestSelected.emit(request_id)

    def _load_request_by_id(self, request_id: str) -> None:
        request = next((r for r in self._requests if str(r.get("request_id")) == request_id), None)
        if request is None:
            visible = self.queueView.visible_requests()
            request = visible[0] if visible else None
        if request is None:
            return
        self._request_id = str(request.get("request_id", ""))
        self.elementTableView.bind(self.dao, self._request_id)
        self.set_raw_text(str(request.get("summary_text", "")))
        self.set_elements(self._elements_from_dao(self._request_id))
        receipts = []
        if self.dao is not None:
            try:
                receipts = self.dao.list_return_reasons(self._request_id)
                if not receipts:
                    receipt = self.dao.get_receipt(self._request_id)
                    receipts = [receipt] if receipt else []
            except Exception:
                receipts = []
        self.historyPanel.set_items(receipts)
        self.missingDocsPanel.set_items(self._missing_docs(request))

    def _elements_from_dao(self, request_id: str) -> list[dict]:
        if self.dao is None:
            return []
        try:
            return self.dao.list_elements(request_id, include_meta=True)
        except Exception:
            return []

    @staticmethod
    def _missing_docs(request: dict) -> list[dict]:
        from ..rule_guard.required_elements import check_required

        try:
            return check_required(request)
        except Exception:
            return []

    def _on_element_changed(self, row: int, data: dict) -> None:
        self._sync_submit()
        self._sync_tray()

    def _on_jump_requested(self, start: int, end: int) -> None:
        cursor = self.rawTextEdit.textCursor()
        length = len(self.rawTextEdit.toPlainText())
        cursor.setPosition(max(0, min(int(start), length)))
        cursor.setPosition(max(0, min(int(end), length)), QTextCursor.MoveMode.KeepAnchor)
        self.rawTextEdit.setTextCursor(cursor)
        self.rawTextEdit.setFocus()

    def _sync_submit(self) -> None:
        pending = self.elementTableView.unconfirmed_count()
        self.submitButton.setText(f"提交派单（还有 {pending} 条待确认）" if pending else "提交派单")
        self.submitButton.setEnabled(pending == 0)

    def _sync_tray(self) -> None:
        if self._tray is None:
            return
        self._tray.set_badges(
            self.elementTableView.unconfirmed_count(),
            len(self.queueView.visible_requests()),
            self._offline or self.degraded,
        )

    def _apply_responsive(self) -> None:
        narrow = self.width() < _NARROW_WIDTH
        compact = self.width() < _COMPACT_WIDTH
        self.sidebar.setVisible(not narrow)
        self.rightColumn.setVisible(self.panelsToggle.isChecked() and not compact)
        self.panelsToggle.setVisible(compact)
        if compact:
            if self.panelsToggle.isChecked():
                self.panelsToggle.setChecked(False)
            self.panelsToggle.setText("显示辅助面板")
        else:
            self.panelsToggle.setChecked(True)
            self.panelsToggle.setText("隐藏辅助面板")
        self.elementTableView.fit_columns(compact=compact)
        self.filterBar.set_compact(compact)

    def resizeEvent(self, event: Any) -> None:
        super().resizeEvent(event)
        self._apply_responsive()

    def closeEvent(self, event: Any) -> None:
        if self._tray is not None and not self._force_quit:
            self.hide()
            event.ignore()
            return
        super().closeEvent(event)


__all__ = ["MainWindow", "STATE_LABELS", "stylesheet"]
