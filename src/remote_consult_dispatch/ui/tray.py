"""系统托盘：以文字徽标提示待确认 / 待派单 / 离线数量。"""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QSystemTrayIcon

from .states import icon_pixmap
from .theme import THEME


class TrayIcon(QSystemTrayIcon):
    """托盘图标；徽标只用文字与语义色，不使用 emoji。"""

    restoreRequested = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._badges = {"unconfirmed": 0, "pending": 0, "offline": False}
        self._base_pixmap = icon_pixmap("dispatch", THEME.fonts["2xl"][0] * 2)
        self.setIcon(self._base_pixmap)
        self.activated.connect(self._on_activated)
        self.set_badges(0, 0, False)

    def _on_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason in (
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            self.restoreRequested.emit()

    def set_badges(self, unconfirmed: int = 0, pending: int = 0, offline: bool = False) -> None:
        """更新徽标与提示文案。"""
        self._badges = {
            "unconfirmed": max(int(unconfirmed), 0),
            "pending": max(int(pending), 0),
            "offline": bool(offline),
        }
        parts = [
            f"待确认 {self._badges['unconfirmed']}",
            f"待派单 {self._badges['pending']}",
        ]
        if offline:
            parts.append("离线排队中")
        self.setToolTip("远程会诊派单 · " + " · ".join(parts))

        if offline:
            color = THEME.offline
        elif self._badges["unconfirmed"]:
            color = THEME.colors["warning"]
        else:
            color = THEME.colors["success"]
        self.setIcon(icon_pixmap("dispatch", THEME.fonts["2xl"][0] * 2, color))

    def badges(self) -> dict:
        return dict(self._badges)

    def tooltip(self) -> str:
        return self.toolTip()


__all__ = ["TrayIcon"]
