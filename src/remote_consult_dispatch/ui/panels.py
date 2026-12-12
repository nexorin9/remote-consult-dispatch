"""右侧辅助面板：缺件、历史退回、结论区。

面板只负责展示与编辑会诊结论，不产生诊断或治疗建议；所有视觉量取自 THEME。
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QFrame,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from .states import icon_pixmap
from .theme import THEME

_STATUS_TEXT = {
    "returned": "已退回",
    "accepted": "已接收",
    "dispatched": "已派单",
    "pending": "待回执",
}


class _Panel(QFrame):
    """面板公共外壳：标题 + 数量徽标 + 内容区。"""

    def __init__(self, object_name: str, title: str, icon_name: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName(object_name)
        self.setFrameShape(QFrame.Shape.NoFrame)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(
            THEME.spacing["md"], THEME.spacing["md"], THEME.spacing["md"], THEME.spacing["md"]
        )
        layout.setSpacing(THEME.spacing["sm"])

        header = QWidget(self)
        header.setObjectName("panelHeader")
        header_layout = QVBoxLayout(header)
        header_layout.setContentsMargins(0, 0, 0, 0)
        header_layout.setSpacing(0)

        self.iconLabel = QLabel(header)
        self.iconLabel.setPixmap(icon_pixmap(icon_name, THEME.fonts["lg"][0] * 2))
        header_layout.addWidget(self.iconLabel)

        self.titleLabel = QLabel(title, header)
        self.titleLabel.setObjectName("panelTitle")
        header_layout.addWidget(self.titleLabel)

        self.countLabel = QLabel("0", header)
        self.countLabel.setObjectName("panelCount")
        header_layout.addWidget(self.countLabel)
        layout.addWidget(header)

        self.setStyleSheet(
            f"QFrame#{object_name} {{ background-color: {THEME.colors['card']}; "
            f"border: 1px solid {THEME.colors['border']}; "
            f"border-radius: {THEME.radius['md']}px; }}"
            f"#panelTitle {{ color: {THEME.colors['text']}; "
            f"font-size: {THEME.fonts['base'][0]}px; font-weight: {THEME.fonts['base'][2]}; }}"
            f"#panelCount {{ color: {THEME.colors['text_secondary']}; "
            f"font-size: {THEME.fonts['xs'][0]}px; }}"
        )

    def _set_count(self, count: int) -> None:
        self.countLabel.setText(str(count))


class MissingDocsPanel(_Panel):
    """缺件清单：展示规则守门命中的法定要素缺口。"""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__("missingDocsPanel", "缺件与合规提示", "shield", parent)
        self.listWidget = QListWidget(self)
        self.listWidget.setObjectName("missingDocsList")
        self.layout().addWidget(self.listWidget)

    def set_items(self, items: list) -> None:
        self.listWidget.clear()
        for item in items:
            if isinstance(item, dict):
                label = str(item.get("doc_label") or item.get("doc_code") or "未命名缺件")
                reason = str(item.get("reason") or "")
                text = f"{label}：{reason}" if reason else label
                color = THEME.colors["warning"] if item.get("doc_code") != "consent" else THEME.colors["danger"]
            else:
                text = str(item)
                color = THEME.colors["warning"]
            row = QListWidgetItem(text)
            row.setForeground(QColor(color))
            row.setToolTip(text)
            self.listWidget.addItem(row)
        self._set_count(self.listWidget.count())

    def items(self) -> list[str]:
        return [self.listWidget.item(i).text() for i in range(self.listWidget.count())]

    def set_missing_docs(self, items: list) -> None:
        self.set_items(items)

    def count(self) -> int:
        return self.listWidget.count()


class HistoryPanel(_Panel):
    """历史退回 / 回执索引。"""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__("historyPanel", "历史退回记录", "history", parent)
        self.listWidget = QListWidget(self)
        self.listWidget.setObjectName("historyList")
        self.layout().addWidget(self.listWidget)

    def set_items(self, items: list) -> None:
        self.listWidget.clear()
        for item in items:
            if isinstance(item, dict):
                status = str(item.get("status") or "")
                label = _STATUS_TEXT.get(status, status)
                code = str(item.get("returned_reason_code") or item.get("reason_code") or "")
                reason = str(item.get("returned_reason_text") or item.get("reason_text") or "")
                text = " · ".join(part for part in (label, code, reason) if part)
                color = (
                    THEME.colors["danger"]
                    if status == "returned" or code
                    else THEME.colors["text"]
                )
            else:
                text = str(item)
                color = THEME.colors["text"]
            row = QListWidgetItem(text)
            row.setForeground(QColor(color))
            row.setToolTip(text)
            self.listWidget.addItem(row)
        self._set_count(self.listWidget.count())

    def items(self) -> list[str]:
        return [self.listWidget.item(i).text() for i in range(self.listWidget.count())]

    def set_receipts(self, items: list) -> None:
        self.set_items(items)

    def count(self) -> int:
        return self.listWidget.count()


class ConclusionPanel(_Panel):
    """会诊结论编辑区：自由文本，仅作人工记录，不输出诊疗建议。"""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__("conclusionPanel", "会诊结论（人工填写）", "document", parent)
        self.editor = QTextEdit(self)
        self.editor.setObjectName("conclusionEdit")
        self.editor.setPlaceholderText("填写要素核对结论；本界面不生成诊断或治疗建议。")
        self.editor.setAcceptRichText(False)
        self.editor.textChanged.connect(self._on_text_changed)
        self.layout().addWidget(self.editor)
        self._set_count(0)

    def _on_text_changed(self) -> None:
        self._set_count(len(self.editor.toPlainText()))

    def set_text(self, text: str) -> None:
        self.editor.setPlainText(text)

    def text(self) -> str:
        return self.editor.toPlainText()

    def toPlainText(self) -> str:
        return self.editor.toPlainText()

    def clear(self) -> None:
        self.editor.clear()


__all__ = ["MissingDocsPanel", "HistoryPanel", "ConclusionPanel"]
