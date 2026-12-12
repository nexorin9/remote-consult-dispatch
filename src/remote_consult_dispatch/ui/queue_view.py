"""待派单队列视图。

:class:`QueueView` 是 :class:`QTableView`，数据由 :class:`QueueTableModel`
（:class:`QAbstractTableModel`）提供；筛选按机构 / 专科类别 / 状态进行。
"""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import QAbstractTableModel, QModelIndex, Qt, Signal
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QLabel,
    QTableView,
    QVBoxLayout,
    QWidget,
)

from .theme import THEME
from .states import icon_pixmap

QUEUE_COLUMNS: tuple[str, ...] = (
    "request_id",
    "source_org",
    "specialty_requested",
    "urgency_requested",
    "state",
    "received_at",
)
QUEUE_HEADERS: tuple[str, ...] = (
    "申请单号",
    "来源机构",
    "专科类别",
    "紧急度",
    "状态",
    "接收时间",
)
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
}
_FILTER_FIELDS = {
    "source_org": "source_org",
    "机构": "source_org",
    "org": "source_org",
    "specialty_requested": "specialty_requested",
    "specialty": "specialty_requested",
    "类别": "specialty_requested",
    "state": "state",
    "状态": "state",
}


def state_text(state: str) -> str:
    return STATE_LABELS.get(state, state)


class QueueTableModel(QAbstractTableModel):
    """队列只读表格模型。"""

    def __init__(self, rows: list[dict] | None = None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._rows: list[dict] = list(rows or [])

    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self._rows)

    def columnCount(self, parent: QModelIndex = QModelIndex()) -> int:
        return 0 if parent.isValid() else len(QUEUE_COLUMNS)

    def headerData(self, section: int, orientation: Qt.Orientation, role: int = Qt.ItemDataRole.DisplayRole) -> Any:
        if role != Qt.ItemDataRole.DisplayRole:
            return None
        if orientation == Qt.Orientation.Horizontal and 0 <= section < len(QUEUE_HEADERS):
            return QUEUE_HEADERS[section]
        return None

    def data(self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole) -> Any:
        if not index.isValid() or index.row() >= len(self._rows):
            return None
        row = self._rows[index.row()]
        key = QUEUE_COLUMNS[index.column()]
        value = row.get(key, "")
        if role == Qt.ItemDataRole.DisplayRole:
            if key == "state":
                return state_text(str(value))
            if key == "urgency_requested":
                return "紧急" if value == "urgent" else "常规"
            return str(value)
        if role == Qt.ItemDataRole.ForegroundRole:
            if key == "urgency_requested" and value == "urgent":
                return QColor(THEME.colors["danger"])
            if key == "state":
                if value in {"error", "returned"}:
                    return QColor(THEME.colors["danger"])
                if value in {"offline", "analyzing"}:
                    return QColor(THEME.colors["warning"])
                if value == "dispatched":
                    return QColor(THEME.colors["success"])
            return QColor(THEME.colors["text"])
        if role == Qt.ItemDataRole.FontRole and key in {"request_id", "received_at"}:
            font = QFont(THEME.mono_family)
            font.setPointSizeF(THEME.fonts["xs"][0] * 0.75)
            return font
        if role == Qt.ItemDataRole.TextAlignmentRole:
            return Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft
        return None

    def set_rows(self, rows: list[dict]) -> None:
        self.beginResetModel()
        self._rows = list(rows)
        self.endResetModel()

    def row_at(self, row: int) -> dict | None:
        if 0 <= row < len(self._rows):
            return self._rows[row]
        return None


class QueueView(QTableView):
    """可筛选的申请单队列。"""

    requestSelected = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("queueView")
        self._all_requests: list[dict] = []
        self._filters: dict[str, str] = {}
        self._model = QueueTableModel(parent=self)
        self.setModel(self._model)
        self.setSelectionBehavior(QTableView.SelectionBehavior.SelectRows)
        self.setSelectionMode(QTableView.SelectionMode.SingleSelection)
        self.setAlternatingRowColors(True)
        self.setSortingEnabled(False)
        self.verticalHeader().setVisible(False)
        self.horizontalHeader().setStretchLastSection(True)
        for column, width_level in enumerate(("page", "xl", "xl", "lg", "lg", "page")):
            self.setColumnWidth(column, THEME.spacing[width_level] * 6)
        self.doubleClicked.connect(self._on_double_clicked)
        self.clicked.connect(self._on_double_clicked)

    def set_requests(self, requests: list[dict]) -> None:
        self._all_requests = list(requests or [])
        self._apply_filters()

    def requests(self) -> list[dict]:
        return list(self._all_requests)

    def visible_requests(self) -> list[dict]:
        return list(self._model._rows)

    def set_filter(self, field: str, value: str | None) -> None:
        key = _FILTER_FIELDS.get(field, field)
        if not key:
            return
        if value is None or str(value) == "" or str(value) == "全部":
            self._filters.pop(key, None)
        else:
            self._filters[key] = str(value)
        self._apply_filters()

    def set_filters(
        self,
        source_org: str | None = None,
        specialty: str | None = None,
        state: str | None = None,
    ) -> None:
        self._filters.clear()
        self.set_filter("source_org", source_org)
        self.set_filter("specialty_requested", specialty)
        self.set_filter("state", state)

    def clear_filters(self) -> None:
        self._filters.clear()
        self._apply_filters()

    def filters(self) -> dict[str, str]:
        return dict(self._filters)

    def _apply_filters(self) -> None:
        rows = []
        for request in self._all_requests:
            if all(str(request.get(key, "")) == value for key, value in self._filters.items()):
                rows.append(request)
        self._model.set_rows(rows)

    def selected_request_id(self) -> str:
        indexes = self.selectionModel().selectedRows() if self.selectionModel() else []
        if not indexes:
            return ""
        row = self._model.row_at(indexes[0].row())
        return str(row.get("request_id", "")) if row else ""

    def _on_double_clicked(self, index: QModelIndex) -> None:
        if not index.isValid():
            return
        row = self._model.row_at(index.row())
        if row:
            self.requestSelected.emit(str(row.get("request_id", "")))


class QueueFilterBar(QWidget):
    """队列筛选控件；变更时发出 :attr:`filtersChanged`。"""

    filtersChanged = Signal(dict)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("queueFilterBar")
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(THEME.spacing["sm"])

        self.iconLabel = QLabel(self)
        self.iconLabel.setPixmap(icon_pixmap("search", THEME.fonts["lg"][0] * 2))
        layout.addWidget(self.iconLabel)

        self.orgFilter = QComboBox(self)
        self.orgFilter.setObjectName("orgFilter")
        self.orgFilter.setToolTip("按机构筛选")
        self.categoryFilter = QComboBox(self)
        self.categoryFilter.setObjectName("categoryFilter")
        self.categoryFilter.setToolTip("按专科类别筛选")
        self.stateFilter = QComboBox(self)
        self.stateFilter.setObjectName("stateFilter")
        self.stateFilter.setToolTip("按状态筛选")
        for combo in (self.orgFilter, self.categoryFilter, self.stateFilter):
            combo.setMinimumWidth(THEME.spacing["page"] * 3)
            layout.addWidget(combo)
        layout.addStretch(1)

        for combo in (self.orgFilter, self.categoryFilter, self.stateFilter):
            combo.currentTextChanged.connect(self._emit)

    def set_compact(self, compact: bool) -> None:
        """窄档收紧筛选控件，宽档恢复常规宽度。"""
        width = THEME.spacing["page"] * (3 if compact else 5)
        for combo in (self.orgFilter, self.categoryFilter, self.stateFilter):
            combo.setMinimumWidth(width)

    def set_options(
        self,
        orgs: list[str] | None = None,
        categories: list[str] | None = None,
        states: list[str] | None = None,
    ) -> None:
        self._fill(self.orgFilter, orgs or [])
        self._fill(self.categoryFilter, categories or [])
        self._fill(self.stateFilter, states or [])

    @staticmethod
    def _fill(combo: QComboBox, values: list[str]) -> None:
        current = combo.currentText()
        combo.blockSignals(True)
        combo.clear()
        combo.addItem("全部")
        combo.addItems(sorted(set(values)))
        index = combo.findText(current)
        combo.setCurrentIndex(max(index, 0))
        combo.blockSignals(False)

    def values(self) -> dict[str, str]:
        return {
            "source_org": self.orgFilter.currentText(),
            "specialty_requested": self.categoryFilter.currentText(),
            "state": self.stateFilter.currentText(),
        }

    def _emit(self, _text: str) -> None:
        self.filtersChanged.emit(self.values())


__all__ = [
    "QUEUE_COLUMNS",
    "QUEUE_HEADERS",
    "STATE_LABELS",
    "state_text",
    "QueueTableModel",
    "QueueView",
    "QueueFilterBar",
]
