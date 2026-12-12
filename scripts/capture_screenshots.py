"""生成真实界面截图（QWidget.grab，offscreen 平台）。

用法：
    PYTHONPATH=src QT_QPA_PLATFORM=offscreen python scripts/capture_screenshots.py

截图全部由真实 QWidget 渲染后 grab 落盘，不手工绘制任何像素。
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

# 必须在导入 Qt 之前固定平台与字体目录，否则 offscreen 下 CJK 会渲染成方块。
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32" and not os.environ.get("QT_QPA_FONTDIR"):
    font_dir = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
    if font_dir.is_dir():
        os.environ["QT_QPA_FONTDIR"] = str(font_dir)

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from PySide6.QtWidgets import QApplication  # noqa: E402

from remote_consult_dispatch.analysis.deterministic import analyze  # noqa: E402
from remote_consult_dispatch.ui.main_window import MainWindow  # noqa: E402

SHOT_DIR = PROJECT_ROOT / "docs" / "screenshots"
REQUEST_DIR = PROJECT_ROOT / "tests" / "data" / "requests"


def load_requests(count: int = 8) -> list[dict]:
    requests = []
    for path in sorted(REQUEST_DIR.glob("*.json"))[:count]:
        data = json.loads(path.read_text(encoding="utf-8"))
        if data.get("parse_error") or not data.get("summary_text"):
            continue
        data.setdefault("state", "submitted")
        requests.append(data)
    return requests


def fill_window(window: MainWindow, requests: list[dict]) -> None:
    window.set_requests(requests)
    rows = analyze(requests[0]["summary_text"])["rows"]
    window.set_elements(rows)
    window.set_raw_text(requests[0]["summary_text"])
    window.conclusionPanel.set_text("九类要素已逐条核对；家属过敏史未并入患者过敏史。")


def capture(window: MainWindow, width: int, height: int, filename: str, state: str | None = None) -> Path:
    window.resize(width, height)
    if state:
        window.set_state(state)
    window.show()
    QApplication.processEvents()
    QApplication.processEvents()

    pixmap = window.grab()
    if pixmap.isNull():
        raise RuntimeError(f"QWidget.grab() 返回空图：{filename}")
    target = SHOT_DIR / filename
    target.parent.mkdir(parents=True, exist_ok=True)
    if not pixmap.save(str(target), "PNG"):
        raise RuntimeError(f"PNG 保存失败：{target}")
    if target.stat().st_size < 1000:
        raise RuntimeError(f"截图文件异常偏小：{target}")
    print(f"saved {target} ({window.width()}x{window.height()}, {target.stat().st_size} bytes)")
    return target


def main() -> int:
    SHOT_DIR.mkdir(parents=True, exist_ok=True)
    app = QApplication.instance() or QApplication([])
    requests = load_requests()
    if not requests:
        raise RuntimeError("没有可用于截图的样例申请单")

    window = MainWindow()
    fill_window(window, requests)

    capture(window, 1440, 900, "main_1440.png")
    capture(window, 1024, 768, "main_1024.png")
    capture(window, 768, 900, "narrow_768.png")
    capture(window, 1440, 900, "degraded_alert.png", state="degraded")
    capture(window, 1440, 900, "error_state.png", state="error")

    app.processEvents()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
