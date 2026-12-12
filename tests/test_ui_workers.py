"""后台线程、轮询合并、托盘与应用装配测试（offscreen）。"""

from __future__ import annotations

import pytest

from PySide6.QtCore import Qt, QObject
from PySide6.QtWidgets import QApplication

from remote_consult_dispatch.errors import AppError
from remote_consult_dispatch.ui.app import build_app
from remote_consult_dispatch.ui.main_window import MainWindow
from remote_consult_dispatch.ui.tray import TrayIcon
from remote_consult_dispatch.ui.workers import AnalysisWorker, DispatchWorker, PollScheduler


@pytest.fixture(scope="module")
def qt_app():
    app = QApplication.instance() or QApplication([])
    yield app


def test_analysis_worker_runs_injected_task(qt_app):
    worker = AnalysisWorker(task=lambda text: {"rows": [text], "degraded": False}, args=("样本",))
    assert worker.run_sync() == {"rows": ["样本"], "degraded": False}


def test_worker_converts_errors_to_signal(qt_app):
    worker = DispatchWorker(task=lambda: (_ for _ in ()).throw(AppError("CONTRACT_INVALID", "契约错误")))
    codes, messages = [], []
    worker.errorReady.connect(lambda code, msg: (codes.append(code), messages.append(msg)))
    worker.run()
    assert codes == ["CONTRACT_INVALID"]
    assert "契约错误" in messages[0]
    assert worker.error_code == "CONTRACT_INVALID"


def test_dispatch_worker_runs_on_qthread(qt_app):
    results = []
    worker = DispatchWorker(task=lambda a, b: a + b, args=(2, 3))
    worker.resultReady.connect(lambda value: results.append(value), Qt.ConnectionType.DirectConnection)
    worker.start()
    assert worker.wait(2000) is True
    assert results == [5]


def test_analysis_worker_default_task_is_offline(qt_app):
    worker = AnalysisWorker(kwargs={"text": "患者胸闷三日，既往高血压。"})
    result = worker.run_sync()
    assert isinstance(result, dict)
    assert isinstance(result["rows"], list)


def test_poll_scheduler_coalesces_repeated_triggers(qt_app):
    calls = []
    scheduler = PollScheduler(interval_ms=1000)
    scheduler.set_callback(lambda: calls.append("poll"))
    fired = []
    scheduler.pollRequested.connect(lambda: fired.append(1))

    scheduler.request_poll()
    scheduler.notify()
    scheduler.coalesce()
    assert scheduler.requests == 3
    assert scheduler.isActive() is True

    scheduler._on_timeout()
    assert scheduler.emissions == 1
    assert calls == ["poll"]
    assert fired == [1]
    scheduler.stop_polling()
    assert scheduler.isActive() is False


def test_tray_badges_reflect_counts(qt_app):
    tray = TrayIcon()
    tray.set_badges(3, 5, True)
    assert tray.badges() == {"unconfirmed": 3, "pending": 5, "offline": True}
    assert "待确认 3" in tray.tooltip()
    assert "待派单 5" in tray.tooltip()
    assert "离线" in tray.tooltip()
    assert tray.icon().isNull() is False


def test_build_app_attaches_window_and_tray(qt_app):
    bundle = build_app()
    assert isinstance(bundle.window, MainWindow)
    assert bundle.app is QApplication.instance()
    assert bundle.tray is not None
    assert bundle.window._tray is bundle.tray
    assert isinstance(bundle.is_primary, bool)
    bundle.close()


def test_close_window_hides_to_tray_then_quit(qt_app, sample_request):
    bundle = build_app()
    window = bundle.window
    window.set_requests([sample_request])
    window.show()
    window.quit()
    assert window.isVisible() is False
