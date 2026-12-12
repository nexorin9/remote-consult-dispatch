"""应用装配：单实例约束、托盘挂载、关窗收托盘。"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from PySide6.QtNetwork import QLocalServer
from PySide6.QtWidgets import QApplication, QSystemTrayIcon

from .main_window import MainWindow, stylesheet
from .tray import TrayIcon

_SERVERS: dict[str, QLocalServer] = {}


def _server_name() -> str:
    digest = hashlib.sha256(str(Path(__file__).resolve()).encode("utf-8")).hexdigest()
    return "rcd-single-" + digest[:20]


@dataclass
class AppBundle:
    """build_app 的返回值，持有应用、窗口、托盘与单实例通道。"""

    app: QApplication
    window: MainWindow
    tray: TrayIcon | None
    server: QLocalServer | None
    single_instance: bool

    @property
    def is_primary(self) -> bool:
        return self.single_instance

    def show(self) -> None:
        self.window.show()

    def close(self) -> None:
        self.window.quit()
        if self.server is not None:
            self.server.close()


def build_app(
    dao: Any = None,
    settings: Any = None,
    degraded: bool = False,
) -> AppBundle:
    """构造单实例应用；重复启动不再抢占已有窗口。"""
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    app.setStyleSheet(stylesheet())

    name = _server_name()
    previous = _SERVERS.get(name)
    if previous is not None:
        if previous.isListening():
            previous.close()
        _SERVERS.pop(name, None)

    server = QLocalServer(app)
    single_instance = bool(server.listen(name))
    if single_instance:
        _SERVERS[name] = server
    else:
        server = None

    tray = TrayIcon(app)
    if QSystemTrayIcon.isSystemTrayAvailable():
        tray.show()
    window = MainWindow(dao=dao, settings=settings, degraded=degraded)
    window.attach_tray(tray)

    bundle = AppBundle(app, window, tray, server, single_instance)
    app.aboutToQuit.connect(bundle.close)
    return bundle


__all__ = ["AppBundle", "build_app"]
