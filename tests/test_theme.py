"""设计令牌与四态样式自检（Task 2）。"""

from __future__ import annotations

import re

from remote_consult_dispatch.ui.theme import (
    BUTTON_STATES,
    COLORS,
    CONFIDENCE_COLORS,
    ELEMENT_STATUS_COLORS,
    ERROR_BADGE_COLORS,
    FONT_LEVELS,
    INPUT_STATES,
    TABLE_STATES,
    THEME,
    build_qss,
    confidence_level,
)


def test_palette_values_are_valid_hex():
    assert COLORS
    for name, value in COLORS.items():
        assert re.fullmatch(r"#[0-9A-Fa-f]{6}", value), f"{name} 不是合法十六进制色值: {value}"


def test_spacing_font_and_four_states_are_complete():
    assert THEME.spacing == {"xs": 4, "sm": 8, "md": 12, "lg": 16, "xl": 20, "xxl": 24, "page": 32, "section": 40}
    assert set(FONT_LEVELS) >= {"2xs", "xs", "sm", "base", "lg", "xl"}
    for states in (BUTTON_STATES, INPUT_STATES, TABLE_STATES):
        assert set(states) == {"default", "hover", "active", "disabled", "loading"}
        for name, spec in states.items():
            assert set(spec) == {"background", "color", "border"}, name


def test_status_confidence_and_badge_color_mapping():
    assert set(ELEMENT_STATUS_COLORS) == {"unconfirmed", "confirmed", "rejected"}
    assert set(CONFIDENCE_COLORS) == {"high", "medium", "low"}
    assert set(ERROR_BADGE_COLORS) >= {"config", "contract", "model", "guard", "chain", "state", "offline"}
    assert THEME.offline and THEME.degraded
    assert confidence_level(0.9) == "high"
    assert confidence_level(0.6) == "medium"
    assert confidence_level(0.2) == "low"


def test_generated_qss_covers_ten_widgets_and_focus_ring():
    qss = build_qss()
    for widget in (
        "QPushButton", "QLineEdit", "QComboBox", "QTableView", "QHeaderView",
        "QTabBar", "QScrollBar", "QToolTip", "QCheckBox", "QProgressBar", "QMenu",
    ):
        assert widget in qss
    assert "outline: none" not in qss
    assert "focus_ring" not in qss  # 令牌已注入为具体色值
    assert THEME.colors["focus_ring"] in qss
