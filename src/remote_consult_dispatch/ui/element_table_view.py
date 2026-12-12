"""9 列要素草稿表：QTableView + QAbstractTableModel。

逐条确认的三种操作（勾选确认 / 双击改写 / 驳回）都落到
:meth:`Dao.update_element`；无 dao 绑定时只更新本地模型，便于离线预览。
"""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import QAbstractTableModel, QModelIndex, Qt, Signal
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import (
    QAbstractItemView,
    QInputDialog,
    QMenu,
    QMessageBox,
    QTableView,
    QWidget,
)

from ..element_table.schema import COLUMNS, ELEMENT_LABELS
from .theme import THEME, confidence_level, status_text

HEADERS: tuple[str, ...] = (
    "要素类目",
    "抽取值",
    "证据片段",
    "起始",
    "结束",
    "归属",
    "同指链",
    "置信度",
    "状态",
)
SUBJECT_TEXT = {"patient": "患者", "family": "家属", "unknown": "未判定"}
STATUS_COLUMN = COLUMNS.index("status")
VALUE_COLUMN = COLUMNS.index("value")
EVIDENCE_COLUMN = COLUMNS.index("evidence_span")
CONFIDENCE_COLUMN = COLUMNS.index("confidence")
JUMP_COLUMNS = {VALUE_COLUMN, EVIDENCE_COLUMN}


def _row_copy(row: dict) -> dict:
    copied = dict(row)
    meta = row.get("_meta")
    if isinstance(meta, dict):
        copied["_meta"] = dict(meta)
    return copied


class ElementTableModel(QAbstractTableModel):
    """按 schema.COLUMNS 固定 9 列渲染要素行。"""

    statusChanged = Signal(int, str)
    valueChanged = Signal(int, str)

    def __init__(self, rows: list[dict] | None = None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._rows: list[dict] = [_row_copy(row) for row in (rows or [])]

    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self._rows)

    def columnCount(self, parent: QModelIndex = QModelIndex()) -> int:
        return 0 if parent.isValid() else len(COLUMNS)

    def headerData(self, section: int, orientation: Qt.Orientation, role: int = Qt.ItemDataRole.DisplayRole) -> Any:
        if orientation != Qt.Orientation.Horizontal or not 0 <= section < len(COLUMNS):
            return None
        if role == Qt.ItemDataRole.DisplayRole:
            return HEADERS[section]
        if role == Qt.ItemDataRole.UserRole:
            return COLUMNS[section]
        return None

    def data(self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole) -> Any:
        if not index.isValid() or index.row() >= len(self._rows):
            return None
        column = index.column()
        if not 0 <= column < len(COLUMNS):
            return None
        key = COLUMNS[column]
        row = self._rows[index.row()]
        value = row.get(key, "")
        if role == Qt.ItemDataRole.DisplayRole:
            return self._display(row, key, value)
        if role == Qt.ItemDataRole.EditRole:
            return str(value)
        if role == Qt.ItemDataRole.ToolTipRole:
            meta = row.get("_meta") or {}
            notes = []
            if meta.get("classification"):
                notes.append(str(meta["classification"]))
            if meta.get("conflict"):
                notes.append("同指链冲突，需人工核对")
            if meta.get("guard_reason"):
                notes.append(str(meta["guard_reason"]))
            return "；".join(notes) or self._display(row, key, value)
        if role == Qt.ItemDataRole.ForegroundRole:
            return QColor(self._foreground(key, value))
        if role == Qt.ItemDataRole.BackgroundRole:
            return QColor(self._background(key, value))
        if role == Qt.ItemDataRole.FontRole and key in {"start_char", "end_char", "confidence", "coref_chain"}:
            font = QFont(THEME.mono_family)
            font.setPointSizeF(THEME.fonts["xs"][0] * 0.75)
            return font
        if role == Qt.ItemDataRole.TextAlignmentRole:
            if key in {"start_char", "end_char", "confidence"}:
                return Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight
            return Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft
        if role == Qt.ItemDataRole.CheckStateRole and key == "status":
            return (
                Qt.CheckState.Checked
                if value == "confirmed"
                else Qt.CheckState.Unchecked
            )
        return None

    @staticmethod
    def _display(row: dict, key: str, value: Any) -> str:
        meta = row.get("_meta") or {}
        if key == "element_code":
            label = ELEMENT_LABELS.get(str(value), str(value))
            if meta.get("conflict"):
                return f"{label}（冲突）"
            return label
        if key == "subject":
            return SUBJECT_TEXT.get(str(value), str(value))
        if key == "status":
            return status_text(str(value))
        if key == "confidence":
            return f"{float(value or 0):.2f}"
        return str(value)

    @staticmethod
    def _foreground(key: str, value: Any) -> str:
        if key == "status":
            return THEME.element_status.get(str(value), THEME.colors["text"])
        if key == "confidence":
            return THEME.confidence[confidence_level(float(value or 0))]
        if key == "element_code":
            return THEME.colors["primary"]
        return THEME.colors["text"]

    @staticmethod
    def _background(key: str, value: Any) -> str:
        if key == "status":
            tone = {"confirmed": "success", "unconfirmed": "warning", "rejected": "danger"}.get(
                str(value), "info"
            )
            return THEME.colors.get(f"{tone}_soft", THEME.colors["card"])
        if key == "confidence":
            tone = {"high": "success", "medium": "warning", "low": "danger"}[
                confidence_level(float(value or 0))
            ]
            return THEME.colors.get(f"{tone}_soft", THEME.colors["card"])
        return THEME.colors["card"]

    def flags(self, index: QModelIndex) -> Qt.ItemFlags:
        if not index.isValid():
            return Qt.ItemFlag.NoItemFlags
        flags = Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable
        if index.column() == STATUS_COLUMN:
            flags |= Qt.ItemFlag.ItemIsUserCheckable
        return flags

    def setData(self, index: QModelIndex, value: Any, role: int = Qt.ItemDataRole.EditRole) -> bool:
        if not index.isValid() or index.row() >= len(self._rows):
            return False
        row = index.row()
        if role == Qt.ItemDataRole.CheckStateRole and index.column() == STATUS_COLUMN:
            status = "confirmed" if value in (Qt.CheckState.Checked, 2, True) else "unconfirmed"
            self._rows[row]["status"] = status
            self.dataChanged.emit(index, index, [Qt.ItemDataRole.CheckStateRole, Qt.ItemDataRole.DisplayRole])
            self.statusChanged.emit(row, status)
            return True
        if role == Qt.ItemDataRole.EditRole and index.column() == VALUE_COLUMN:
            self._rows[row]["value"] = str(value)
            self.dataChanged.emit(index, index, [Qt.ItemDataRole.EditRole, Qt.ItemDataRole.DisplayRole])
            self.valueChanged.emit(row, str(value))
            return True
        return False

    def set_rows(self, rows: list[dict]) -> None:
        self.beginResetModel()
        self._rows = [_row_copy(row) for row in (rows or [])]
        self.endResetModel()

    def set_row(self, row: int, changes: dict) -> None:
        if 0 <= row < len(self._rows):
            self._rows[row].update(changes)
            self.dataChanged.emit(
                self.index(row, 0),
                self.index(row, self.columnCount() - 1),
                [Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.ForegroundRole, Qt.ItemDataRole.BackgroundRole],
            )

    def rows(self) -> list[dict]:
        return [_row_copy(row) for row in self._rows]

    def row_at(self, row: int) -> dict | None:
        if 0 <= row < len(self._rows):
            return _row_copy(self._rows[row])
        return None

    def status_counts(self) -> dict[str, int]:
        counts = {"unconfirmed": 0, "confirmed": 0, "rejected": 0}
        for row in self._rows:
            status = str(row.get("status"))
            if status in counts:
                counts[status] += 1
        return counts


class ElementTableView(QTableView):
    """要素表交互层：跳转、确认、改写、驳回。"""

    jumpRequested = Signal(int, int)
    elementChanged = Signal(int, dict)
    rowsChanged = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("elementTableView")
        self._model = ElementTableModel(parent=self)
        self.setModel(self._model)
        self.dao = None
        self.request_id = ""
        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.setAlternatingRowColors(True)
        self.verticalHeader().setVisible(False)
        self.horizontalHeader().setStretchLastSection(True)
        row_height = THEME.density["standard"]["row_height"]
        for row in range(self._model.rowCount()):
            self.setRowHeight(row, row_height)
        self.fit_columns(compact=False)
        self._model.statusChanged.connect(self._on_status_toggled)
        self._model.valueChanged.connect(self._on_value_edited)
        self.doubleClicked.connect(self._on_double_clicked)

    # ---------------------------------------------------------------- 数据接口
    def fit_columns(self, compact: bool = False) -> None:
        """按密度令牌调整列宽，保证九列在常见宽度下一屏可见。"""
        if compact:
            widths = (
                ("lg", 4), ("lg", 5), ("lg", 5), ("md", 3), ("md", 3),
                ("md", 3), ("md", 4), ("md", 3), ("md", 4),
            )
        else:
            widths = (
                ("lg", 6), ("page", 5), ("page", 5), ("xl", 3), ("xl", 3),
                ("lg", 4), ("lg", 5), ("lg", 4), ("lg", 5),
            )
        for column, (level, factor) in enumerate(widths):
            self.setColumnWidth(column, THEME.spacing[level] * factor)

    def set_rows(self, rows: list[dict]) -> None:
        self._model.set_rows(rows)
        for row in range(self._model.rowCount()):
            self.setRowHeight(row, THEME.density["standard"]["row_height"])
        self.rowsChanged.emit()

    def rows(self) -> list[dict]:
        return self._model.rows()

    def set_elements(self, rows: list[dict]) -> None:
        self.set_rows(rows)

    def bind(self, dao: Any, request_id: str) -> None:
        """绑定 dao 与申请单号，使逐条确认可持久化。"""
        self.dao = dao
        self.request_id = request_id

    def unconfirmed_count(self) -> int:
        return self._model.status_counts()["unconfirmed"]

    # ---------------------------------------------------------------- 交互操作
    def confirm_row(self, row: int) -> bool:
        return self._set_status(row, "confirmed")

    def reject_row(self, row: int) -> bool:
        """驳回是破坏性操作，先经 QMessageBox.question 二次确认。"""
        target = self._model.row_at(row)
        if target is None:
            return False
        answer = QMessageBox.question(
            self,
            "驳回要素",
            f"确认驳回「{target.get('value', '')}」吗？驳回后需人工复核。",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return False
        return self._set_status(row, "rejected")

    def edit_value(self, row: int, new_value: str) -> bool:
        target = self._model.row_at(row)
        if target is None:
            return False
        changes = {"value": new_value}
        written = self._persist(row, changes)
        if written:
            self._model.set_row(row, changes)
            self.elementChanged.emit(row, _row_copy(self._model.row_at(row) or {}))
        return written

    def edit_row(self, row: int) -> bool:
        """双击改写：弹出文本输入框，取消则不写入。"""
        target = self._model.row_at(row)
        if target is None:
            return False
        text, ok = QInputDialog.getText(
            self, "改写抽取值", "请核对证据片段后修改抽取值：", text=str(target.get("value", ""))
        )
        if not ok:
            return False
        return self.edit_value(row, text)

    def _set_status(self, row: int, status: str) -> bool:
        target = self._model.row_at(row)
        if target is None:
            return False
        changes = {"status": status}
        written = self._persist(row, changes)
        if written:
            self._model.set_row(row, changes)
            self.elementChanged.emit(row, _row_copy(self._model.row_at(row) or {}))
            self.rowsChanged.emit()
        return written

    def _persist(self, row: int, changes: dict) -> bool:
        if self.dao is None or not self.request_id:
            return True
        self.dao.update_element(self.request_id, row, changes)
        return True

    def _on_status_toggled(self, row: int, status: str) -> None:
        target = self._model.row_at(row)
        if target is None:
            return
        if self._persist(row, {"status": status}):
            self.elementChanged.emit(row, _row_copy(target))
            self.rowsChanged.emit()

    def _on_value_edited(self, row: int, value: str) -> None:
        self.edit_value(row, value)

    def _on_double_clicked(self, index: QModelIndex) -> None:
        if not index.isValid():
            return
        row = self._model.row_at(index.row())
        if row is None:
            return
        if index.column() == STATUS_COLUMN:
            status = "unconfirmed" if row.get("status") == "confirmed" else "confirmed"
            self._set_status(index.row(), status)
            return
        if index.column() in JUMP_COLUMNS:
            self.jumpRequested.emit(int(row.get("start_char") or 0), int(row.get("end_char") or 0))
        self.edit_row(index.row())

    def contextMenuEvent(self, event: Any) -> None:
        index = self.indexAt(event.pos())
        if not index.isValid():
            return
        row = index.row()
        menu = QMenu(self)
        confirm = menu.addAction("确认该行")
        edit = menu.addAction("改写抽取值")
        reject = menu.addAction("驳回该行")
        chosen = menu.exec(event.globalPos())
        if chosen == confirm:
            self.confirm_row(row)
        elif chosen == edit:
            self.edit_row(row)
        elif chosen == reject:
            self.reject_row(row)

    def confirm_selected(self) -> bool:
        indexes = self.selectionModel().selectedRows() if self.selectionModel() else []
        return self.confirm_row(indexes[0].row()) if indexes else False

    def reject_selected(self) -> bool:
        indexes = self.selectionModel().selectedRows() if self.selectionModel() else []
        return self.reject_row(indexes[0].row()) if indexes else False

    def edit_selected(self) -> bool:
        indexes = self.selectionModel().selectedRows() if self.selectionModel() else []
        return self.edit_row(indexes[0].row()) if indexes else False


__all__ = [
    "COLUMNS",
    "HEADERS",
    "STATUS_COLUMN",
    "VALUE_COLUMN",
    "EVIDENCE_COLUMN",
    "CONFIDENCE_COLUMN",
    "ElementTableModel",
    "ElementTableView",
]
