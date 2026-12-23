"""全局主题令牌与 QSS 生成。

第一版主题由主壳统一管理；插件页面沿用相同的 Qt 控件和 objectName 即可自动适配。
"""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication


@dataclass(frozen=True)
class Theme:
    id: str
    name: str
    description: str
    swatch: tuple[str, str, str]
    bg: str
    card: str
    border: str
    text: str
    muted: str
    primary: str
    primary_hover: str
    primary_text: str
    primary_soft: str
    input_bg: str
    header_bg: str
    row_alt: str
    selection: str
    selection_text: str
    success: str
    warning: str
    danger: str
    info: str


THEMES: tuple[Theme, ...] = (
    Theme(
        id="cloud",
        name="云白简约",
        description="清爽蓝白，适合日常使用",
        swatch=("#f5f7fb", "#2563eb", "#ffffff"),
        bg="#f5f7fb",
        card="#ffffff",
        border="#e1e7f0",
        text="#172033",
        muted="#667085",
        primary="#2563eb",
        primary_hover="#1d4ed8",
        primary_text="#ffffff",
        primary_soft="#eaf2ff",
        input_bg="#ffffff",
        header_bg="#f1f5fb",
        row_alt="#f8fafc",
        selection="#2563eb",
        selection_text="#ffffff",
        success="#15803d",
        warning="#a16207",
        danger="#dc2626",
        info="#667085",
    ),
    Theme(
        id="dark",
        name="深空蓝夜",
        description="低亮度深色界面，夜间更柔和",
        swatch=("#0f172a", "#4f8cff", "#182235"),
        bg="#0f172a",
        card="#182235",
        border="#2a3852",
        text="#e6edf7",
        muted="#9aa8bd",
        primary="#4f8cff",
        primary_hover="#6ea1ff",
        primary_text="#ffffff",
        primary_soft="#1d2d4d",
        input_bg="#111c30",
        header_bg="#1d293e",
        row_alt="#152033",
        selection="#2f6fdd",
        selection_text="#ffffff",
        success="#57ab5a",
        warning="#d29922",
        danger="#f87171",
        info="#9aa8bd",
    ),
    Theme(
        id="cream",
        name="暖米奶茶",
        description="低饱和暖色系，温和不刺眼",
        swatch=("#f7f1e8", "#b76e3d", "#fffdf8"),
        bg="#f7f1e8",
        card="#fffdf8",
        border="#e7dccb",
        text="#3f342a",
        muted="#8a7968",
        primary="#b76e3d",
        primary_hover="#9e5b30",
        primary_text="#ffffff",
        primary_soft="#f3e2d3",
        input_bg="#fffdf9",
        header_bg="#f1e7d9",
        row_alt="#fbf6ee",
        selection="#b76e3d",
        selection_text="#ffffff",
        success="#4f7a34",
        warning="#a15c07",
        danger="#b42318",
        info="#8a7968",
    ),
    Theme(
        id="mint",
        name="青松绿语",
        description="自然青绿色，轻盈安静",
        swatch=("#edf8f4", "#0f9f7a", "#ffffff"),
        bg="#edf8f4",
        card="#ffffff",
        border="#d2eae2",
        text="#173b34",
        muted="#5d7c74",
        primary="#0f9f7a",
        primary_hover="#0b8566",
        primary_text="#ffffff",
        primary_soft="#dff5ed",
        input_bg="#ffffff",
        header_bg="#e1f3ed",
        row_alt="#f5fbF9",
        selection="#0f9f7a",
        selection_text="#ffffff",
        success="#0f7b6c",
        warning="#a86b16",
        danger="#d14343",
        info="#5d7c74",
    ),
    Theme(
        id="sakura",
        name="樱花粉雾",
        description="柔和粉雾风格，轻松明亮",
        swatch=("#fff4f7", "#db4c7a", "#ffffff"),
        bg="#fff4f7",
        card="#ffffff",
        border="#f1d9e0",
        text="#4a2c36",
        muted="#9a6b78",
        primary="#db4c7a",
        primary_hover="#c73d69",
        primary_text="#ffffff",
        primary_soft="#ffe4ed",
        input_bg="#ffffff",
        header_bg="#fde9f0",
        row_alt="#fff8fa",
        selection="#db4c7a",
        selection_text="#ffffff",
        success="#3f7d4e",
        warning="#a15c07",
        danger="#cf3d56",
        info="#9a6b78",
    ),
)

DEFAULT_THEME = "cloud"
_THEME_MAP = {theme.id: theme for theme in THEMES}
_ACTIVE_THEME_ID = DEFAULT_THEME


def get_theme(theme_id: str | None = None) -> Theme:
    if theme_id and theme_id in _THEME_MAP:
        return _THEME_MAP[theme_id]
    return _THEME_MAP[DEFAULT_THEME]


def active_theme() -> Theme:
    return get_theme(_ACTIVE_THEME_ID)


def status_color(level: str, theme_id: str | None = None) -> str:
    theme = get_theme(theme_id or _ACTIVE_THEME_ID)
    return {
        "success": theme.success,
        "warning": theme.warning,
        "error": theme.danger,
        "danger": theme.danger,
        "info": theme.info,
    }.get(level, theme.info)


def build_qss(theme: Theme) -> str:
    return f"""
* {{
    outline: none;
}}
QWidget {{
    color: {theme.text};
    font-size: 14px;
}}
QMainWindow, QDialog, QStackedWidget {{
    background: {theme.bg};
}}
QToolTip {{
    background: {theme.card};
    color: {theme.text};
    border: 1px solid {theme.border};
    padding: 6px 8px;
    border-radius: 8px;
}}

#AccountCard, #SettingsRow, #RecentCard, #ThemeCard {{
    background: {theme.card};
    border: 1px solid {theme.border};
    border-radius: 16px;
}}
#RecentRow {{
    background: {theme.row_alt};
    border: 1px solid {theme.border};
    border-radius: 10px;
}}
#PluginCard {{
    background: {theme.card};
    border: 1px solid {theme.border};
    border-radius: 16px;
}}
#PluginCard:hover {{
    background: {theme.primary_soft};
    border: 1px solid {theme.primary};
}}
#PluginIcon {{
    background: {theme.primary_soft};
    border-radius: 13px;
}}
#AvatarButton {{
    border: none;
    background: transparent;
    border-radius: 29px;
    padding: 0;
}}
#AvatarButton:hover {{
    background: {theme.primary_soft};
}}
#Badge {{
    color: {theme.primary};
    background: {theme.primary_soft};
    border-radius: 8px;
    padding: 3px 8px;
    font-size: 11px;
}}
#MutedLabel {{
    color: {theme.muted};
}}
#AppTitle {{
    font-size: 27px;
    font-weight: 800;
}}
#PageTitle {{
    font-size: 23px;
    font-weight: 750;
}}
#SectionTitle {{
    font-size: 19px;
    font-weight: 700;
}}
#CardTitle {{
    font-size: 17px;
    font-weight: 700;
}}

QPushButton {{
    background: {theme.card};
    color: {theme.text};
    border: 1px solid {theme.border};
    border-radius: 10px;
    padding: 8px 15px;
    min-height: 20px;
}}
QPushButton:hover {{
    background: {theme.row_alt};
    border-color: {theme.primary};
}}
QPushButton:pressed {{
    background: {theme.primary_soft};
}}
QPushButton:disabled {{
    color: {theme.muted};
    background: {theme.row_alt};
    border-color: {theme.border};
}}
QPushButton#PrimaryButton {{
    background: {theme.primary};
    color: {theme.primary_text};
    border: 1px solid {theme.primary};
    font-weight: 700;
}}
QPushButton#PrimaryButton:hover {{
    background: {theme.primary_hover};
    border-color: {theme.primary_hover};
}}
QPushButton#PrimaryButton:disabled {{
    background: {theme.row_alt};
    color: {theme.muted};
    border-color: {theme.border};
}}

QLineEdit, QPlainTextEdit, QComboBox, QSpinBox {{
    background: {theme.input_bg};
    color: {theme.text};
    border: 1px solid {theme.border};
    border-radius: 10px;
    padding: 7px 10px;
    selection-background-color: {theme.selection};
    selection-color: {theme.selection_text};
}}
QLineEdit:focus, QPlainTextEdit:focus, QComboBox:focus {{
    border: 1px solid {theme.primary};
}}
QComboBox::drop-down {{
    border: none;
    width: 26px;
}}
QComboBox QAbstractItemView {{
    background: {theme.card};
    color: {theme.text};
    border: 1px solid {theme.border};
    border-radius: 10px;
    padding: 4px;
    outline: none;
}}
QComboBox QAbstractItemView::item {{
    min-height: 32px;
    padding: 4px 10px;
    border-radius: 8px;
}}
QComboBox QAbstractItemView::item:selected,
QComboBox QAbstractItemView::item:hover {{
    background: {theme.primary_soft};
    color: {theme.primary};
}}

QPushButton#StatusFilterButton {{
    background: transparent;
    color: {theme.muted};
    border: 1px solid {theme.border};
    border-radius: 15px;
    padding: 5px 14px;
    min-height: 28px;
    font-weight: 500;
}}
QPushButton#StatusFilterButton:hover {{
    background: {theme.primary_soft};
    color: {theme.primary};
    border-color: transparent;
}}
QPushButton#StatusFilterButton:checked {{
    background: {theme.primary};
    color: {theme.primary_text};
    border-color: {theme.primary};
    font-weight: 700;
}}

QTableWidget {{
    background: {theme.card};
    alternate-background-color: {theme.row_alt};
    border: 1px solid {theme.border};
    border-radius: 12px;
    gridline-color: {theme.border};
    selection-background-color: {theme.selection};
    selection-color: {theme.selection_text};
}}
QTableWidget::item {{
    padding: 7px 8px;
    border: none;
}}
QTableWidget::item:hover {{
    background: {theme.primary_soft};
}}
QTableWidget::item:selected,
QTableWidget::item:selected:hover,
QTableWidget::item:focus {{
    background: {theme.selection};
    color: {theme.selection_text};
}}
QHeaderView::section {{
    background: {theme.header_bg};
    color: {theme.text};
    border: none;
    border-bottom: 1px solid {theme.border};
    padding: 9px 8px;
    font-weight: 700;
}}
QTableCornerButton::section {{
    background: {theme.header_bg};
    border: none;
}}

QScrollArea {{
    background: transparent;
    border: none;
}}
QScrollBar:vertical {{
    background: transparent;
    width: 10px;
    margin: 2px;
}}
QScrollBar::handle:vertical {{
    background: {theme.border};
    min-height: 32px;
    border-radius: 5px;
}}
QScrollBar::handle:vertical:hover {{
    background: {theme.muted};
}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0;
}}
QScrollBar:horizontal {{
    background: transparent;
    height: 10px;
    margin: 2px;
}}
QScrollBar::handle:horizontal {{
    background: {theme.border};
    min-width: 32px;
    border-radius: 5px;
}}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{
    width: 0;
}}

QScrollArea#SpeakerScroll {{
    background: {theme.input_bg};
    color: {theme.text};
    border: 1px solid {theme.border};
    border-radius: 10px;
    outline: none;
}}
QWidget#SpeakerListContent {{
    background: transparent;
}}
QWidget#SpeakerRow {{
    background: transparent;
    border-radius: 8px;
}}
QWidget#SpeakerRow:hover,
QWidget#SpeakerRow[checked="true"] {{
    background: {theme.primary_soft};
}}
QWidget#SpeakerRow QCheckBox {{
    background: transparent;
}}

QCheckBox {{
    spacing: 9px;
    color: {theme.text};
}}
"""


def apply_theme(app: QApplication | None, theme_id: str) -> Theme:
    global _ACTIVE_THEME_ID
    theme = get_theme(theme_id)
    _ACTIVE_THEME_ID = theme.id
    if app is not None:
        palette = app.palette()
        palette.setColor(QPalette.ColorRole.Highlight, QColor(theme.selection))
        palette.setColor(
            QPalette.ColorRole.HighlightedText,
            QColor(theme.selection_text),
        )
        app.setPalette(palette)
        app.setStyleSheet(build_qss(theme))
    return theme
