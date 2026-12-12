"""三态组件（加载 / 空 / 错）与内联 SVG 图标。

所有颜色、字号、间距、圆角均来自 :data:`ui.theme.THEME`；图标由内联 SVG
经 :class:`QSvgRenderer` 转成 :class:`QPixmap`，不使用 emoji 或外部图片。
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QLabel, QProgressBar, QStackedWidget, QVBoxLayout, QWidget

from .theme import THEME

_ICON_STROKE = THEME.colors["primary"]
_ICON_MUTED = THEME.colors["text_secondary"]

# 统一线性图标集（路径数据参考 Lucide 的 24x24 视图框，全部内联）。
ICON_PATHS: dict[str, str] = {
    "queue": "M4 6h16M4 12h16M4 18h10",
    "refresh": "M20 11a8 8 0 1 0-2.3 5.7M20 5v6h-6",
    "check": "m5 13 4 4L19 7",
    "close": "M6 6l12 12M18 6 6 18",
    "alert": "M12 3 2 21h20L12 3zM12 9v5M12 18h.01",
    "offline": "M3 3l18 18M8.5 15.5a5 5 0 0 1 7 0M5 12a10 10 0 0 1 3-2M19 12a10 10 0 0 0-3-2M12 19h.01",
    "history": "M3 12a9 9 0 1 0 3-6.7M3 4v5h5M12 7v5l4 2",
    "document": "M6 3h8l4 4v14H6zM14 3v5h4M9 13h6M9 17h6",
    "dispatch": "M4 12h13M13 7l5 5-5 5M4 6v12",
    "search": "M11 4a7 7 0 1 0 0 14 7 7 0 0 0 0-14zM20 20l-4-4",
    "user": "M12 4a4 4 0 1 0 0 8 4 4 0 0 0 0-8zM4 21a8 8 0 0 1 16 0",
    "shield": "M12 3 5 6v5c0 5 3 8 7 10 4-2 7-5 7-10V6l-7-3zM9 12l2 2 4-4",
}


def icon_pixmap(name: str, size: int | None = None, color: str | None = None) -> QPixmap:
    """从内联 SVG 生成图标；未知名称回退到文档图标。"""
    px_size = size or THEME.fonts["xl"][0] * 2
    path = ICON_PATHS.get(name, ICON_PATHS["document"])
    stroke = color or _ICON_STROKE
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" '
        f'width="{px_size}" height="{px_size}" fill="none" '
        f'stroke="{stroke}" stroke-width="1.8" stroke-linecap="round" '
        f'stroke-linejoin="round"><path d="{path}"/></svg>'
    )
    renderer = QSvgRenderer(svg.encode("utf-8"))
    pixmap = QPixmap(px_size, px_size)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    renderer.render(painter)
    painter.end()
    return pixmap


class StateWidget(QWidget):
    """三态卡片的公共实现：图标 + 主文案 + 说明。"""

    tone = "info"

    def __init__(
        self,
        object_name: str,
        title: str,
        hint: str,
        icon_name: str,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName(object_name)
        self._title_text = title
        self._hint_text = hint
        layout = QVBoxLayout(self)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.setSpacing(THEME.spacing["sm"])

        self.iconLabel = QLabel(self)
        self.iconLabel.setObjectName("stateIcon")
        self.iconLabel.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.iconLabel.setPixmap(icon_pixmap(icon_name, THEME.fonts["2xl"][0] * 2))
        layout.addWidget(self.iconLabel)

        self.titleLabel = QLabel(title, self)
        self.titleLabel.setObjectName("stateTitle")
        self.titleLabel.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.titleLabel)

        self.hintLabel = QLabel(hint, self)
        self.hintLabel.setObjectName("stateHint")
        self.hintLabel.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.hintLabel.setWordWrap(True)
        layout.addWidget(self.hintLabel)

        soft = THEME.colors.get(f"{self.tone}_soft", THEME.colors["primary_soft"])
        strong = THEME.colors.get(self.tone, THEME.colors["primary"])
        self.setStyleSheet(
            f"#stateTitle {{ color: {THEME.colors['text']}; "
            f"font-size: {THEME.fonts['lg'][0]}px; font-weight: {THEME.fonts['lg'][2]}; }}"
            f"#stateHint {{ color: {THEME.colors['text_secondary']}; "
            f"font-size: {THEME.fonts['sm'][0]}px; }}"
            f"QWidget#{object_name} {{ background-color: {soft}; }}"
            f"#stateIcon {{ border: 0; }}"
            f"QFrame#StateCard {{ border: 1px solid {strong}; border-radius: {THEME.radius['lg']}px; }}"
        )

    def set_message(self, text: str) -> None:
        self._title_text = text
        self.titleLabel.setText(text)

    def message(self) -> str:
        return self._title_text

    def set_detail(self, text: str) -> None:
        self._hint_text = text
        self.hintLabel.setText(text)

    def detail(self) -> str:
        return self._hint_text


class LoadingState(StateWidget):
    """分析中 / 拉取中的加载态。"""

    tone = "info"

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(
            "loadingState", "正在解析申请单", "要素抽取在同指消解完成后自动刷新", "refresh", parent
        )
        self.progress = QProgressBar(self)
        self.progress.setObjectName("loadingProgress")
        self.progress.setRange(0, 0)
        self.progress.setTextVisible(False)
        self.progress.setFixedWidth(THEME.spacing["page"] * 8)
        self.layout().addWidget(self.progress)


class EmptyState(StateWidget):
    """队列为空 / 无要素的空态。"""

    tone = "info"

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(
            "emptyState", "今天还没有待派单申请", "可从平台拉取队列后开始逐条确认", "queue", parent
        )


class ErrorState(StateWidget):
    """错误 / 离线 / 降级告警态。"""

    tone = "danger"

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(
            "errorState", "加载失败", "请检查平台连通性与配置后重试", "alert", parent
        )

    def set_tone(self, tone: str) -> None:
        """按错误类别切换语义色（offline 用中性灰，model/chain 用 warning）。"""
        color_name = THEME.error_badge.get(tone, THEME.colors["danger"])
        soft = THEME.colors["warning_soft"] if color_name == THEME.colors["warning"] else THEME.colors["danger_soft"]
        self.iconLabel.setPixmap(
            icon_pixmap("offline" if tone == "offline" else "alert", THEME.fonts["2xl"][0] * 2, color_name)
        )
        self.setStyleSheet(
            f"#stateTitle {{ color: {THEME.colors['text']}; "
            f"font-size: {THEME.fonts['lg'][0]}px; font-weight: {THEME.fonts['lg'][2]}; }}"
            f"#stateHint {{ color: {THEME.colors['text_secondary']}; "
            f"font-size: {THEME.fonts['sm'][0]}px; }}"
            f"QWidget#errorState {{ background-color: {soft}; }}"
        )


CONTENT = "content"
LOADING = "loading"
EMPTY = "empty"
ERROR = "error"


class StateStack(QStackedWidget):
    """内容区与三态之间的切换器，供主窗口统一管理。"""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("stateStack")
        self._content = QWidget(self)
        self._content.setObjectName("stateContent")
        self.addWidget(self._content)
        self.loadingState = LoadingState(self)
        self.emptyState = EmptyState(self)
        self.errorState = ErrorState(self)
        for widget in (self.loadingState, self.emptyState, self.errorState):
            self.addWidget(widget)
        self._pages = {
            CONTENT: 0,
            LOADING: 1,
            EMPTY: 2,
            ERROR: 3,
        }
        self.setCurrentIndex(0)

    def set_content_widget(self, widget: QWidget) -> None:
        index = self.indexOf(self._content)
        self.removeWidget(self._content)
        self._content = widget
        self.insertWidget(index, widget)
        self._pages[CONTENT] = index

    def show_content(self) -> None:
        self.setCurrentIndex(self._pages[CONTENT])

    def show_loading(self, message: str | None = None) -> None:
        if message:
            self.loadingState.set_message(message)
        self.setCurrentIndex(self._pages[LOADING])

    def show_empty(self, message: str | None = None) -> None:
        if message:
            self.emptyState.set_message(message)
        self.setCurrentIndex(self._pages[EMPTY])

    def show_error(self, message: str | None = None, tone: str | None = None) -> None:
        if tone:
            self.errorState.set_tone(tone)
        if message:
            self.errorState.set_message(message)
        self.setCurrentIndex(self._pages[ERROR])

    def set_state(self, name: str) -> None:
        handler = {
            CONTENT: self.show_content,
            LOADING: self.show_loading,
            EMPTY: self.show_empty,
            ERROR: self.show_error,
        }.get(name)
        if handler is None:
            raise ValueError(f"未知界面状态: {name}")
        handler()

    @property
    def current_state(self) -> str:
        index = self.currentIndex()
        for name, page in self._pages.items():
            if page == index:
                return name
        return CONTENT


# 便于测试与调用方使用的别名。
StateOverlay = StateStack
LoadingWidget = LoadingState
EmptyWidget = EmptyState
ErrorWidget = ErrorState

__all__ = [
    "ICON_PATHS",
    "icon_pixmap",
    "StateWidget",
    "LoadingState",
    "EmptyState",
    "ErrorState",
    "StateStack",
    "StateOverlay",
    "LoadingWidget",
    "EmptyWidget",
    "ErrorWidget",
    "CONTENT",
    "LOADING",
    "EMPTY",
    "ERROR",
]
