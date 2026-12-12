"""设计令牌与 QSS 单一事实来源。

视觉基线来自 uis/UI_BASELINE.md（医院场景覆盖条款优先于通用设计系统）：

- 深色侧栏 + 浅色内容区 + 语义色状态；
- 8px 主栅格、字号阶梯 11/12/13/14/16/20/26/32；
- 按钮 / 输入框 / 表格均有默认、hover、active、disabled、loading 态；
- 焦点环用独立令牌，禁止 ``outline: none`` 了事；
- 数值列用 tabular-nums。

QSS 由本文件的字典生成，不在业务代码里散落裸色值。
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

# ---------- 色板（UI_BASELINE 医院场景覆盖值） ----------

COLORS: dict[str, str] = {
    "primary": "#1F5A66",
    "primary_hover": "#174954",
    "primary_active": "#123B44",
    "primary_soft": "#E7F1F2",
    "on_primary": "#FFFFFF",
    "sidebar": "#12232B",
    "sidebar_text": "#DCE6EA",
    "sidebar_muted": "#8FA6B0",
    "background": "#F7F8F8",
    "card": "#FFFFFF",
    "text": "#1A1F24",
    "text_secondary": "#5B6670",
    "text_placeholder": "#98A2AC",
    "border": "#E3E7EA",
    "divider": "#E3E7EA",
    "hover": "#EEF2F3",
    "selected": "#E7F1F2",
    "danger": "#B42318",
    "danger_soft": "#FEF3F2",
    "warning": "#B54708",
    "warning_soft": "#FFFAEB",
    "success": "#067647",
    "success_soft": "#ECFDF3",
    "info": "#175CD3",
    "info_soft": "#EFF6FF",
    "focus_ring": "#1F5A66",
    "offline": "#667085",
    "degraded": "#B54708",
    "table_stripe": "#FAFBFB",
    "table_header": "#F2F5F5",
}

# 8px 主栅格 + 4px 子格
SPACING: dict[str, int] = {
    "xs": 4,
    "sm": 8,
    "md": 12,
    "lg": 16,
    "xl": 20,
    "xxl": 24,
    "page": 32,
    "section": 40,
}

DENSITY: dict[str, dict[str, int]] = {
    "compact": {"row_height": 32, "cell_padding": 4, "block_gap": 8},
    "standard": {"row_height": 36, "cell_padding": 6, "block_gap": 16},
    "comfortable": {"row_height": 44, "cell_padding": 10, "block_gap": 24},
}

FONT_FAMILY = (
    '"PingFang SC", "HarmonyOS Sans SC", "Source Han Sans SC", '
    '"Microsoft YaHei", "Noto Sans CJK SC", sans-serif'
)
MONO_FAMILY = '"SF Mono", Menlo, Consolas, "Liberation Mono", monospace'

# 名称 -> (px, 行高系数, 字重)
FONT_LEVELS: dict[str, tuple[int, float, int]] = {
    "2xs": (11, 1.35, 400),
    "xs": (12, 1.35, 400),
    "sm": (13, 1.35, 400),
    "base": (14, 1.5, 400),
    "lg": (16, 1.5, 500),
    "xl": (20, 1.25, 600),
    "2xl": (26, 1.25, 600),
    "3xl": (32, 1.1, 600),
}

# 状态语义色映射（同时配文字，不靠颜色单独承载含义）
ELEMENT_STATUS_COLORS: dict[str, str] = {
    "unconfirmed": COLORS["warning"],
    "confirmed": COLORS["success"],
    "rejected": COLORS["danger"],
}

CONFIDENCE_COLORS: dict[str, str] = {
    "high": COLORS["success"],
    "medium": COLORS["warning"],
    "low": COLORS["danger"],
}

ERROR_BADGE_COLORS: dict[str, str] = {
    "config": COLORS["danger"],
    "contract": COLORS["danger"],
    "model": COLORS["warning"],
    "guard": COLORS["danger"],
    "chain": COLORS["warning"],
    "state": COLORS["danger"],
    "offline": COLORS["offline"],
}

OFFLINE_COLOR = COLORS["offline"]
DEGRADED_COLOR = COLORS["degraded"]

BUTTON_STATES: dict[str, dict[str, str]] = {
    "default": {"background": COLORS["card"], "color": COLORS["text"], "border": COLORS["border"]},
    "hover": {"background": COLORS["hover"], "color": COLORS["text"], "border": COLORS["primary"]},
    "active": {"background": COLORS["selected"], "color": COLORS["text"], "border": COLORS["primary"]},
    "disabled": {"background": COLORS["hover"], "color": COLORS["text_placeholder"], "border": COLORS["divider"]},
    "loading": {"background": COLORS["primary_soft"], "color": COLORS["primary"], "border": COLORS["primary"]},
}

INPUT_STATES: dict[str, dict[str, str]] = {
    "default": {"background": COLORS["card"], "color": COLORS["text"], "border": COLORS["border"]},
    "hover": {"background": COLORS["card"], "color": COLORS["text"], "border": COLORS["primary"]},
    "active": {"background": COLORS["card"], "color": COLORS["text"], "border": COLORS["primary"]},
    "disabled": {"background": COLORS["hover"], "color": COLORS["text_placeholder"], "border": COLORS["divider"]},
    "loading": {"background": COLORS["primary_soft"], "color": COLORS["primary"], "border": COLORS["primary"]},
}

TABLE_STATES: dict[str, dict[str, str]] = {
    "default": {"background": COLORS["card"], "color": COLORS["text"], "border": COLORS["border"]},
    "hover": {"background": COLORS["hover"], "color": COLORS["text"], "border": COLORS["border"]},
    "active": {"background": COLORS["selected"], "color": COLORS["text"], "border": COLORS["primary"]},
    "disabled": {"background": COLORS["hover"], "color": COLORS["text_placeholder"], "border": COLORS["divider"]},
    "loading": {"background": COLORS["primary_soft"], "color": COLORS["primary"], "border": COLORS["primary"]},
}

MOTION_MS: dict[str, int] = {"1": 120, "2": 180, "3": 240, "4": 320}
RADIUS: dict[str, int] = {"sm": 4, "md": 6, "lg": 10}
SHADOW_LEVELS: dict[str, str] = {
    "1": "0 1px 2px rgba(16,24,40,0.05)",
    "2": "0 4px 10px rgba(16,24,40,0.08)",
    "3": "0 12px 24px rgba(16,24,40,0.12)",
}


@dataclass(frozen=True)
class Theme:
    colors: dict[str, str]
    spacing: dict[str, int]
    density: dict[str, dict[str, int]]
    fonts: dict[str, tuple[int, float, int]]
    font_family: str
    mono_family: str
    element_status: dict[str, str]
    confidence: dict[str, str]
    error_badge: dict[str, str]
    offline: str
    degraded: str
    button_states: dict[str, dict[str, str]]
    input_states: dict[str, dict[str, str]]
    table_states: dict[str, dict[str, str]]
    motion_ms: dict[str, int]
    radius: dict[str, int]
    shadows: dict[str, str]


THEME = Theme(
    colors=COLORS,
    spacing=SPACING,
    density=DENSITY,
    fonts=FONT_LEVELS,
    font_family=FONT_FAMILY,
    mono_family=MONO_FAMILY,
    element_status=ELEMENT_STATUS_COLORS,
    confidence=CONFIDENCE_COLORS,
    error_badge=ERROR_BADGE_COLORS,
    offline=OFFLINE_COLOR,
    degraded=DEGRADED_COLOR,
    button_states=BUTTON_STATES,
    input_states=INPUT_STATES,
    table_states=TABLE_STATES,
    motion_ms=MOTION_MS,
    radius=RADIUS,
    shadows=SHADOW_LEVELS,
)


def confidence_level(score: float) -> str:
    if score >= 0.8:
        return "high"
    if score >= 0.5:
        return "medium"
    return "low"


def status_text(status: str) -> str:
    return {"unconfirmed": "待确认", "confirmed": "已确认", "rejected": "已驳回"}.get(status, "未知状态")


def _px(name: str) -> int:
    return FONT_LEVELS[name][0]


def build_qss(theme: Theme = THEME) -> str:
    """从令牌生成 QSS，覆盖十类以上控件。"""
    c = theme.colors
    fs = theme.fonts
    s = theme.spacing
    r = theme.radius
    base = fs["base"][0]
    sm = fs["sm"][0]
    xs = fs["xs"][0]
    return f"""/* 由 remote_consult_dispatch.ui.theme 生成；请勿手工编辑。 */
QWidget {{
    background-color: {c['background']};
    color: {c['text']};
    font-family: {theme.font_family};
    font-size: {base}px;
}}
QMainWindow, QDialog {{ background-color: {c['background']}; }}
QFrame#Card, QFrame#Panel {{
    background-color: {c['card']};
    border: 1px solid {c['border']};
    border-radius: {r['md']}px;
}}
QPushButton {{
    background-color: {c['card']};
    color: {c['text']};
    border: 1px solid {c['border']};
    border-radius: {r['md']}px;
    padding: {s['sm']}px {s['lg']}px;
    min-height: {theme.density['standard']['row_height'] - s['sm']}px;
}}
QPushButton:hover {{
    background-color: {c['hover']};
    border-color: {c['primary']};
}}
QPushButton:pressed {{
    background-color: {c['selected']};
    border-color: {c['primary']};
}}
QPushButton:focus, QPushButton:default {{
    border: 2px solid {c['focus_ring']};
}}
QPushButton:disabled {{
    background-color: {c['hover']};
    color: {c['text_placeholder']};
    border-color: {c['divider']};
}}
QPushButton#Primary {{
    background-color: {c['primary']};
    color: {c['on_primary']};
    border-color: {c['primary']};
}}
QPushButton#Primary:hover {{ background-color: {c['primary_hover']}; }}
QPushButton#Primary:pressed {{ background-color: {c['primary_active']}; }}
QPushButton#Primary:disabled {{
    background-color: {c['hover']};
    color: {c['text_placeholder']};
    border-color: {c['divider']};
}}
QLineEdit, QComboBox, QSpinBox, QDateEdit, QPlainTextEdit, QTextEdit {{
    background-color: {c['card']};
    color: {c['text']};
    border: 1px solid {c['border']};
    border-radius: {r['md']}px;
    padding: {s['xs']}px {s['sm']}px;
    selection-background-color: {c['primary']};
    selection-color: {c['on_primary']};
}}
QLineEdit:hover, QComboBox:hover, QPlainTextEdit:hover {{ border-color: {c['primary']}; }}
QLineEdit:focus, QComboBox:focus, QPlainTextEdit:focus, QTextEdit:focus {{
    border: 2px solid {c['focus_ring']};
}}
QLineEdit:disabled, QComboBox:disabled {{
    background-color: {c['hover']};
    color: {c['text_placeholder']};
}}
QTableView, QTreeView, QListView {{
    background-color: {c['card']};
    alternate-background-color: {c['table_stripe']};
    border: 1px solid {c['border']};
    gridline-color: {c['divider']};
    selection-background-color: {c['selected']};
    selection-color: {c['text']};
    font-size: {sm}px;
    font-variant-numeric: tabular-nums;
}}
QHeaderView::section {{
    background-color: {c['table_header']};
    color: {c['text_secondary']};
    border: none;
    border-bottom: 1px solid {c['divider']};
    padding: {s['xs']}px {s['sm']}px;
    font-size: {xs}px;
}}
QTableView::item {{ padding: {s['xs']}px {s['sm']}px; }}
QTabWidget::pane {{ border: 1px solid {c['border']}; border-radius: {r['md']}px; }}
QTabBar::tab {{
    background: transparent;
    color: {c['text_secondary']};
    padding: {s['sm']}px {s['lg']}px;
    border-bottom: 2px solid transparent;
}}
QTabBar::tab:selected {{ color: {c['text']}; border-bottom: 2px solid {c['primary']}; }}
QScrollBar:vertical {{ background: transparent; width: 10px; }}
QScrollBar::handle:vertical {{ background: {c['border']}; border-radius: {r['md']}px; min-height: 28px; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; }}
QScrollBar::handle:horizontal {{ background: {c['border']}; border-radius: {r['md']}px; min-width: 28px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
QCheckBox, QRadioButton {{ spacing: {s['sm']}px; }}
QCheckBox::indicator, QRadioButton::indicator {{
    width: 16px; height: 16px;
    border: 1px solid {c['border']};
    border-radius: {r['sm']}px;
    background: {c['card']};
}}
QCheckBox::indicator:checked, QRadioButton::indicator:checked {{
    background: {c['primary']};
    border-color: {c['primary']};
}}
QCheckBox:focus, QRadioButton:focus {{ border: 1px solid {c['focus_ring']}; }}
QProgressBar {{
    background: {c['hover']};
    border: 1px solid {c['border']};
    border-radius: {r['md']}px;
    text-align: center;
    color: {c['text_secondary']};
}}
QProgressBar::chunk {{ background: {c['primary']}; border-radius: {r['md']}px; }}
QToolTip {{
    background: {c['sidebar']};
    color: {c['on_primary']};
    border: none;
    padding: {s['xs']}px {s['sm']}px;
}}
QMenu {{ background: {c['card']}; border: 1px solid {c['border']}; padding: {s['xs']}px; }}
QMenu::item:selected {{ background: {c['hover']}; }}
QLabel#Danger {{ color: {c['danger']}; }}
QLabel#Warning {{ color: {c['warning']}; }}
QLabel#Success {{ color: {c['success']}; }}
QLabel#Info {{ color: {c['info']}; }}
QLabel#Muted {{ color: {c['text_secondary']}; }}
QLabel#Title {{ font-size: {_px('xl')}px; font-weight: {fs['xl'][2]}; }}
QLabel#Section {{ font-size: {_px('lg')}px; font-weight: {fs['lg'][2]}; }}
QFrame#Sidebar {{ background-color: {c['sidebar']}; }}
QLabel#SidebarTitle {{ color: {c['sidebar_text']}; font-size: {_px('lg')}px; font-weight: {fs['lg'][2]}; }}
QLabel#SidebarMuted {{ color: {c['sidebar_muted']}; font-size: {_px('xs')}px; }}
QFrame#AlertBar {{ background-color: {c['warning_soft']}; border: 1px solid {c['warning']}; }}
QFrame#EmptyState {{ background-color: {c['card']}; border: 1px dashed {c['border']}; }}
"""


def write_qss(path: str | Path) -> Path:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(build_qss(), encoding="utf-8")
    return target


__all__ = [
    "THEME",
    "Theme",
    "COLORS",
    "SPACING",
    "DENSITY",
    "FONT_LEVELS",
    "ELEMENT_STATUS_COLORS",
    "CONFIDENCE_COLORS",
    "ERROR_BADGE_COLORS",
    "BUTTON_STATES",
    "INPUT_STATES",
    "TABLE_STATES",
    "confidence_level",
    "status_text",
    "build_qss",
    "write_qss",
]
