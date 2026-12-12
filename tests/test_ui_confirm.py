"""逐条确认、双击改写、驳回与提交门禁测试（offscreen，临时 SQLite）。"""

from __future__ import annotations

import pytest

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QInputDialog, QMessageBox

from remote_consult_dispatch.store import schema as db_schema
from remote_consult_dispatch.store.dao import Dao
from remote_consult_dispatch.ui import element_table_view as etv
from remote_consult_dispatch.ui import main_window as mw
from remote_consult_dispatch.ui.element_table_view import VALUE_COLUMN

pytestmark = pytest.mark.usefixtures("qt_app")


@pytest.fixture(scope="module")
def qt_app():
    app = QApplication.instance() or QApplication([])
    yield app


@pytest.fixture
def dao(tmp_path):
    conn = db_schema.connect(tmp_path / "ui.sqlite3")
    db_schema.migrate(conn)
    yield Dao(conn)
    conn.close()


@pytest.fixture
def rows():
    base = {
        "evidence_span": "胸闷",
        "start_char": 9,
        "end_char": 11,
        "subject": "patient",
        "coref_chain": "C1",
        "confidence": 0.7,
    }
    return [
        {**base, "element_code": "chief_complaint", "value": "胸闷", "status": "unconfirmed"},
        {**base, "element_code": "history_present", "value": "加重", "status": "confirmed", "start_char": 30, "end_char": 32},
        {**base, "element_code": "past_history", "value": "高血压", "status": "unconfirmed", "start_char": 39, "end_char": 41},
    ]


@pytest.fixture
def window(dao, rows, sample_request):
    dao.upsert_request(sample_request)
    dao.replace_elements(sample_request["request_id"], rows)
    widget = mw.MainWindow(dao=dao)
    widget.set_requests([sample_request])
    widget.set_elements(rows)
    yield widget
    widget.close()


def test_submit_is_locked_while_rows_are_unconfirmed(window):
    assert window.elementTableView.unconfirmed_count() == 2
    assert window.submitButton.isEnabled() is False
    assert "还有 2 条待确认" in window.submitButton.text()
    assert [row["status"] for row in window.elementTableView.rows()] == [
        "unconfirmed", "confirmed", "unconfirmed"
    ]


def test_check_confirm_persists_to_dao(window, dao, sample_request):
    assert window.elementTableView.confirm_row(0) is True
    stored = dao.list_elements(sample_request["request_id"])
    assert stored[0]["status"] == "confirmed"
    assert window.elementTableView.unconfirmed_count() == 1
    assert "还有 1 条待确认" in window.submitButton.text()


def test_checkstate_toggle_writes_status(window, dao, sample_request):
    model = window.elementTableView.model()
    index = model.index(0, model.columnCount() - 1)
    assert index.data(Qt.ItemDataRole.CheckStateRole) == Qt.CheckState.Unchecked
    assert model.setData(index, Qt.CheckState.Checked, Qt.ItemDataRole.CheckStateRole) is True
    assert index.data(Qt.ItemDataRole.CheckStateRole) == Qt.CheckState.Checked
    assert dao.list_elements(sample_request["request_id"])[0]["status"] == "confirmed"


def test_double_click_edit_and_jump(window, dao, sample_request, monkeypatch):
    monkeypatch.setattr(
        etv.QInputDialog, "getText",
        classmethod(lambda cls, *a, **k: ("胸闷（核对）", True)),
    )
    jumped = []
    window.elementTableView.jumpRequested.connect(lambda s, e: jumped.append((s, e)))

    index = window.elementTableView.model().index(0, VALUE_COLUMN)
    window.elementTableView._on_double_clicked(index)

    assert jumped == [(9, 11)]
    assert dao.list_elements(sample_request["request_id"])[0]["value"] == "胸闷（核对）"


def test_reject_requires_secondary_confirmation(window, dao, sample_request, monkeypatch):
    monkeypatch.setattr(
        etv.QMessageBox, "question",
        classmethod(lambda cls, *a, **k: QMessageBox.StandardButton.No),
    )
    assert window.elementTableView.reject_row(2) is False
    assert dao.list_elements(sample_request["request_id"])[2]["status"] == "unconfirmed"

    monkeypatch.setattr(
        etv.QMessageBox, "question",
        classmethod(lambda cls, *a, **k: QMessageBox.StandardButton.Yes),
    )
    assert window.elementTableView.reject_row(2) is True
    assert dao.list_elements(sample_request["request_id"])[2]["status"] == "rejected"
    assert window.elementTableView.unconfirmed_count() == 1


def test_edit_dialog_cancel_keeps_value(window, dao, sample_request, monkeypatch):
    monkeypatch.setattr(
        etv.QInputDialog, "getText",
        classmethod(lambda cls, *a, **k: ("不会写入", False)),
    )
    assert window.elementTableView.edit_row(0) is False
    assert dao.list_elements(sample_request["request_id"])[0]["value"] == "胸闷"


def test_submit_unlocks_after_all_confirmed(window, monkeypatch):
    view = window.elementTableView
    for row in range(view.model().rowCount()):
        view.confirm_row(row)
    assert view.unconfirmed_count() == 0
    assert window.submitButton.isEnabled() is True

    emitted = []
    window.submitRequested.connect(lambda rid, rows: emitted.append((rid, rows)))
    monkeypatch.setattr(
        mw.QMessageBox, "question",
        classmethod(lambda cls, *a, **k: QMessageBox.StandardButton.Yes),
    )
    assert window.submit() is True
    assert len(emitted) == 1
    assert emitted[0][0] == window._request_id
    assert len(emitted[0][1]) == view.model().rowCount()


def test_status_and_confidence_use_theme_tokens(window):
    model = window.elementTableView.model()
    status_index = model.index(0, model.columnCount() - 1)
    confidence_index = model.index(0, model.columnCount() - 2)
    assert status_index.data(Qt.ItemDataRole.ForegroundRole).name().lower() == (
        mw.THEME.element_status["unconfirmed"].lower()
    )
    assert confidence_index.data(Qt.ItemDataRole.ForegroundRole).name().lower() == (
        mw.THEME.confidence["medium"].lower()
    )
