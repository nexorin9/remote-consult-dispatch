"""后台线程与轮询调度。

:class:`AnalysisWorker` / :class:`DispatchWorker` 用 ``QThread`` 把分析或派单
移出主线程；:class:`PollScheduler` 用 ``QTimer`` 合并重复触发，避免并发拉取。
"""

from __future__ import annotations

from typing import Any, Callable

from PySide6.QtCore import QObject, QThread, QTimer, Signal

from .theme import THEME


def _error_parts(exc: BaseException) -> tuple[str, str]:
    code = getattr(exc, "code", "") or type(exc).__name__
    return str(code), str(exc)


class TaskWorker(QThread):
    """可注入任务函数的线程基类；成功发 resultReady，失败发 errorReady。"""

    resultReady = Signal(object)
    errorReady = Signal(str, str)

    def __init__(
        self,
        task: Callable[..., Any] | None = None,
        args: tuple = (),
        kwargs: dict | None = None,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self.task = task
        self.args = tuple(args)
        self.kwargs = dict(kwargs or {})
        self.error_code = ""
        self.error_message = ""

    def set_task(self, task: Callable[..., Any], *args: Any, **kwargs: Any) -> None:
        self.task = task
        self.args = args
        self.kwargs = kwargs

    def _default_task(self) -> Any:
        raise RuntimeError("TaskWorker 需要注入 task")

    def run(self) -> None:
        try:
            if self.task is not None:
                result = self.task(*self.args, **self.kwargs)
            else:
                result = self._default_task()
        except BaseException as exc:  # 线程内异常不能穿透，统一转成信号
            self.error_code, self.error_message = _error_parts(exc)
            self.errorReady.emit(self.error_code, self.error_message)
            return
        self.resultReady.emit(result)

    def run_sync(self) -> Any:
        """测试用：在当前线程直接执行任务并同步发出信号。"""
        captured: list[Any] = []
        self.resultReady.connect(lambda value: captured.append(value))
        self.run()
        return captured[0] if captured else None


class AnalysisWorker(TaskWorker):
    """文本要素分析；默认走确定性分析链，不依赖真实模型。"""

    def _default_task(self) -> Any:
        from ..analysis.deterministic import analyze

        return analyze(str(self.kwargs.get("text", "")))


class DispatchWorker(TaskWorker):
    """派单任务；默认要求注入 dispatch 函数，不内置平台地址。"""

    def _default_task(self) -> Any:
        raise RuntimeError("DispatchWorker 需要注入 task 或 dispatch 函数")


class PollScheduler(QTimer):
    """重复触发合并：窗口期内多次请求只发出一次轮询。"""

    pollRequested = Signal()

    def __init__(self, interval_ms: int | None = None, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.setSingleShot(True)
        self.setInterval(interval_ms or THEME.motion_ms["4"] * 5)
        self.callback: Callable[[], Any] | None = None
        self.requests = 0
        self.emissions = 0
        self.timeout.connect(self._on_timeout)

    def set_callback(self, callback: Callable[[], Any] | None) -> None:
        self.callback = callback

    def set_interval(self, interval_ms: int) -> None:
        self.setInterval(interval_ms)

    def request_poll(self) -> None:
        """合并入口：已有待触发定时器时不重复启动。"""
        self.requests += 1
        if not self.isActive():
            self.start()

    def notify(self) -> None:
        self.request_poll()

    def coalesce(self) -> None:
        self.request_poll()

    def _on_timeout(self) -> None:
        self.emissions += 1
        self.pollRequested.emit()
        if self.callback is not None:
            self.callback()

    def stop_polling(self) -> None:
        self.stop()


__all__ = ["TaskWorker", "AnalysisWorker", "DispatchWorker", "PollScheduler"]
