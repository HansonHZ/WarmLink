from __future__ import annotations

import logging
import sys
from pathlib import Path

from PyQt5.QtGui import QColor, QFont, QFontDatabase, QPalette
from PyQt5.QtWidgets import QApplication

from ..core.platform_support import fontconfig_families, is_linux

log = logging.getLogger(__name__)


UI_FONT_CANDIDATES = (
    "Microsoft YaHei UI",
    "Microsoft YaHei",
    "PingFang SC",
    "Noto Sans CJK SC",
    "Noto Sans SC",
    "Source Han Sans SC",
    "Source Han Sans CN",
    "WenQuanYi Micro Hei",
    "WenQuanYi Zen Hei",
    "Droid Sans Fallback",
    "Ubuntu",
    "Cantarell",
    "Segoe UI",
    "Noto Sans",
    "DejaVu Sans",
    "Liberation Sans",
)
MONO_FONT_CANDIDATES = (
    "Cascadia Mono",
    "Cascadia Code",
    "JetBrains Mono",
    "Consolas",
    "Ubuntu Mono",
    "DejaVu Sans Mono",
    "Liberation Mono",
    "Noto Sans Mono",
    "Courier New",
)

# Resolved in apply_theme(); the values below are safe defaults for imports
# that happen before QApplication exists.
_ui_family = "Microsoft YaHei UI" if sys.platform.startswith("win") else "Noto Sans CJK SC"
_mono_family = "Consolas" if sys.platform.startswith("win") else "DejaVu Sans Mono"


def select_ui_family(available: set[str], has_glyph=None) -> str:
    """Pick an installed UI font, preferring one that can draw Chinese."""
    available = set(available)
    candidates = [name for name in UI_FONT_CANDIDATES if name in available]
    if has_glyph is None:
        # Name-based selection avoids constructing QFontMetrics for every
        # installed family.  Qt 5 on Linux can crash in that path when
        # fontconfig returns a fallback family with no charset.
        if candidates:
            return candidates[0]
        for name in ("Noto Sans", "DejaVu Sans", "Liberation Sans", "Sans Serif"):
            if name in available:
                return name
        if available:
            return sorted(available)[0]
        return "Sans Serif"
    check = has_glyph
    for name in candidates:
        if check(name):
            return name
    # Explicit glyph checkers are only used by callers/tests that opt into
    # probing; startup on Linux uses fontconfig's :lang= filter instead.
    for name in sorted(available):
        if check(name):
            return name
    if candidates:
        return candidates[0]
    return "Sans Serif"


def select_mono_family(available: set[str]) -> str:
    available = set(available)
    for name in MONO_FONT_CANDIDATES:
        if name in available:
            return name
    return "Monospace"


def resolve_font_families(available: set[str] | None = None, has_glyph=None) -> tuple[str, str]:
    """Resolve UI and monospace families for the current desktop."""
    global _ui_family, _mono_family
    if available is None:
        if is_linux():
            # Never enumerate the Qt font database at startup on Linux: the
            # PyQt5 5.15 / fontconfig combination can segfault there.  fc-list
            # is an external process, so a bad font can only produce an empty
            # result, not take the GUI down.
            all_families = fontconfig_families()
            if all_families:
                zh_families = fontconfig_families("zh") or set()
                check = (lambda family: family in zh_families) if zh_families else None
                _ui_family = select_ui_family(all_families, check)
                _mono_family = select_mono_family(all_families)
                if not zh_families:
                    log.warning(
                        "No Chinese-capable font reported by fontconfig; install "
                        "fonts with: sudo apt install fonts-noto-cjk"
                    )
                log.info("Fonts via fontconfig: UI=%s, mono=%s", _ui_family, _mono_family)
                return _ui_family, _mono_family
            _ui_family = "Noto Sans CJK SC"
            _mono_family = "DejaVu Sans Mono"
            log.warning(
                "fc-list unavailable on Linux; using generic font fallbacks. "
                "Install fontconfig / fonts-noto-cjk for best results."
            )
            return _ui_family, _mono_family
        try:
            available = set(QFontDatabase().families())
        except Exception:  # noqa: BLE001
            available = set()
    _ui_family = select_ui_family(available, has_glyph)
    _mono_family = select_mono_family(available)
    return _ui_family, _mono_family


def ui_font_family() -> str:
    return _ui_family


def mono_font_family() -> str:
    return _mono_family


COLORS = {
    "bg": "#FBF7F1",
    "surface": "#FFFFFF",
    "surface_alt": "#FFF4EA",
    "surface_warm": "#FFF0E3",
    "ink": "#37322E",
    "ink_soft": "#5C534D",
    "muted": "#94887D",
    "line": "#EFE1D4",
    "line_strong": "#E5D1C1",
    "coral": "#F5745C",
    "coral_dark": "#D95B45",
    "coral_soft": "#FFE1D5",
    "peach": "#FFB183",
    "amber": "#F2B544",
    "amber_soft": "#FFF0C9",
    "teal": "#2FAE9F",
    "teal_soft": "#D9F3ED",
    "mint": "#BFE8DA",
    "blue": "#5B87E8",
    "blue_soft": "#E2EAFE",
    "plum": "#8B6FAE",
    "plum_soft": "#F0E7F7",
    "danger": "#DE5A6B",
    "danger_soft": "#FDE4E7",
    "success": "#2E9E75",
    "success_soft": "#DDF3E8",
    "dark": "#2C2930",
    "dark_soft": "#3A3540",
}


def ui_font(size: int = 10, weight: int = QFont.Normal) -> QFont:
    font = QFont(ui_font_family(), size)
    font.setWeight(weight)
    font.setStyleStrategy(QFont.PreferAntialias)
    return font


def mono_font(size: int = 10) -> QFont:
    return QFont(mono_font_family(), size)


def apply_theme(app: QApplication) -> None:
    log.info("Resolving desktop fonts")
    resolve_font_families()
    log.info("Applying theme (UI=%s, mono=%s)", _ui_family, _mono_family)
    app.setFont(ui_font(10))
    app.setStyle("Fusion")
    palette = QPalette()
    palette.setColor(QPalette.Window, QColor(COLORS["bg"]))
    palette.setColor(QPalette.WindowText, QColor(COLORS["ink"]))
    palette.setColor(QPalette.Base, QColor(COLORS["surface"]))
    palette.setColor(QPalette.AlternateBase, QColor(COLORS["surface_alt"]))
    palette.setColor(QPalette.Text, QColor(COLORS["ink"]))
    palette.setColor(QPalette.Button, QColor(COLORS["surface"]))
    palette.setColor(QPalette.ButtonText, QColor(COLORS["ink"]))
    palette.setColor(QPalette.Highlight, QColor(COLORS["coral_soft"]))
    palette.setColor(QPalette.HighlightedText, QColor(COLORS["ink"]))
    palette.setColor(QPalette.ToolTipBase, QColor(COLORS["dark"]))
    palette.setColor(QPalette.ToolTipText, QColor("#FFFFFF"))
    app.setPalette(palette)
    app.setStyleSheet(
        STYLESHEET.replace("__MONO_FONT__", mono_font_family()).replace(
            "__UI_FONT__", ui_font_family()
        )
    )


STYLESHEET = f"""
* {{
    outline: 0;
}}
QMainWindow, QWidget#Root, QWidget#PageHost {{
    background: {COLORS['bg']};
}}
QWidget {{
    color: {COLORS['ink']};
    selection-background-color: {COLORS['coral_soft']};
    selection-color: {COLORS['ink']};
}}
QToolTip {{
    background: {COLORS['dark']};
    color: white;
    border: 0;
    padding: 6px 9px;
    border-radius: 6px;
    font-size: 9pt;
}}

/* ---------------------------------------------------------------- sidebar */
QFrame#Sidebar {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 #FFF4E8, stop:0.52 #FFEFE1, stop:1 #FDE7D8);
    border-right: 1px solid {COLORS['line']};
}}
QLabel#BrandTitle {{
    color: {COLORS['ink']};
    font-size: 17pt;
    font-weight: 700;
}}
QLabel#BrandSub {{
    color: {COLORS['muted']};
    font-size: 8.5pt;
}}
QLabel#SidebarCaption {{
    color: {COLORS['muted']};
    font-size: 8pt;
    font-weight: 600;
    letter-spacing: 1px;
}}
QFrame#NavItem {{
    background: transparent;
    border: 1px solid transparent;
    border-radius: 14px;
}}
QFrame#NavItem:hover {{
    background: rgba(255, 255, 255, 0.55);
    border: 1px solid #F8DCCB;
}}
QFrame#NavItem[active="true"] {{
    background: {COLORS['surface']};
    border: 1px solid #F6D6C2;
}}
QLabel#NavTitle {{
    font-size: 9.5pt;
    font-weight: 600;
    color: {COLORS['ink_soft']};
}}
QFrame#NavItem[active="true"] QLabel#NavTitle {{
    color: {COLORS['coral_dark']};
}}
QLabel#NavSub {{
    font-size: 8pt;
    color: {COLORS['muted']};
}}
QFrame#ConnectCard {{
    background: rgba(255, 255, 255, 0.72);
    border: 1px solid #F2D7C5;
    border-radius: 16px;
}}
QFrame#PairCard {{
    background: #FFF6EE;
    border: 1px solid #F5E3D4;
    border-radius: 12px;
}}
QLabel#PairCode {{
    color: {COLORS['coral']};
    font-family: "__MONO_FONT__";
    font-size: 11pt;
    font-weight: 700;
    letter-spacing: 1px;
}}
QLabel#PortStatus {{
    font-size: 8.5pt;
    color: {COLORS['muted']};
}}
QLabel#SidebarFoot {{
    color: {COLORS['muted']};
    font-size: 8pt;
}}

/* ------------------------------------------------------------------ cards */
QFrame#Card {{
    background: {COLORS['surface']};
    border: 1px solid {COLORS['line']};
    border-radius: 18px;
}}
QFrame#SoftCard {{
    background: {COLORS['surface_alt']};
    border: 1px solid #F5E0CF;
    border-radius: 16px;
}}
QFrame#DarkCard {{
    background: {COLORS['dark']};
    border: 1px solid #413B46;
    border-radius: 18px;
}}
QFrame#DropZone {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 #FFF8F1, stop:1 #FFF0E5);
    border: 2px dashed #F2C6AC;
    border-radius: 18px;
}}
QFrame#DropZone[drag="true"] {{
    background: #FFE9DB;
    border: 2px dashed {COLORS['coral']};
}}
QLabel#H1 {{
    font-size: 18.5pt;
    font-weight: 700;
    color: {COLORS['ink']};
}}
QLabel#H2 {{
    font-size: 13pt;
    font-weight: 700;
    color: {COLORS['ink']};
}}
QLabel#H3 {{
    font-size: 10.5pt;
    font-weight: 600;
    color: {COLORS['ink']};
}}
QLabel#Sub {{
    color: {COLORS['muted']};
    font-size: 8.5pt;
}}
QLabel#Tiny {{
    color: {COLORS['muted']};
    font-size: 7.5pt;
}}
QLabel#Mono {{
    font-family: "__MONO_FONT__";
    color: {COLORS['ink_soft']};
    font-size: 8.5pt;
}}
QLabel#EmptyIcon {{
    font-size: 30pt;
}}
QLabel#EmptyTitle {{
    font-size: 12pt;
    font-weight: 600;
    color: {COLORS['ink_soft']};
}}
QLabel#EmptyText {{
    color: {COLORS['muted']};
    font-size: 9pt;
}}
QFrame#Divider {{
    background: {COLORS['line']};
    max-height: 1px;
    min-height: 1px;
}}

/* ----------------------------------------------------------------- pills */
QLabel#Pill {{
    border-radius: 10px;
    padding: 4px 10px;
    font-size: 8.5pt;
    font-weight: 600;
}}
QLabel#Pill[tone="neutral"] {{
    background: #F3ECE5;
    color: #74685E;
}}
QLabel#Pill[tone="success"] {{
    background: {COLORS['success_soft']};
    color: {COLORS['success']};
}}
QLabel#Pill[tone="warn"] {{
    background: {COLORS['amber_soft']};
    color: #9A6C0E;
}}
QLabel#Pill[tone="danger"] {{
    background: {COLORS['danger_soft']};
    color: {COLORS['danger']};
}}
QLabel#Pill[tone="info"] {{
    background: {COLORS['blue_soft']};
    color: #3C64BD;
}}
QLabel#Pill[tone="teal"] {{
    background: {COLORS['teal_soft']};
    color: #167E73;
}}

/* --------------------------------------------------------------- buttons */
QPushButton[role="primary"] {{
    background: {COLORS['coral']};
    color: white;
    border: 0;
    border-radius: 11px;
    padding: 9px 18px;
    font-weight: 600;
}}
QPushButton[role="primary"]:hover {{
    background: #F0654B;
}}
QPushButton[role="primary"]:pressed {{
    background: {COLORS['coral_dark']};
}}
QPushButton[role="primary"]:disabled {{
    background: #EBC8BB;
    color: #FFF8F4;
}}
QPushButton[role="secondary"] {{
    background: {COLORS['surface']};
    color: {COLORS['coral_dark']};
    border: 1px solid #F3CDBA;
    border-radius: 11px;
    padding: 8px 15px;
    font-weight: 600;
}}
QPushButton[role="secondary"]:hover {{
    background: #FFF3EB;
    border-color: {COLORS['coral']};
}}
QPushButton[role="ghost"] {{
    background: transparent;
    color: {COLORS['ink_soft']};
    border: 1px solid transparent;
    border-radius: 9px;
    padding: 6px 10px;
}}
QPushButton[role="ghost"]:hover {{
    background: #F8EEE5;
    color: {COLORS['ink']};
}}
QPushButton[role="danger"] {{
    background: {COLORS['danger_soft']};
    color: {COLORS['danger']};
    border: 1px solid #F6C9CF;
    border-radius: 10px;
    padding: 8px 14px;
    font-weight: 600;
}}
QPushButton[role="danger"]:hover {{
    background: #FBD6DC;
}}
QPushButton[role="iconbutton"] {{
    background: transparent;
    border: 1px solid {COLORS['line']};
    border-radius: 9px;
    padding: 4px;
    color: {COLORS['ink_soft']};
}}
QPushButton[role="iconbutton"]:hover {{
    background: {COLORS['surface_alt']};
    border-color: {COLORS['line_strong']};
}}
QPushButton[role="chip"] {{
    background: {COLORS['surface']};
    border: 1px solid {COLORS['line']};
    color: {COLORS['ink_soft']};
    border-radius: 11px;
    padding: 5px 11px;
    font-size: 8.5pt;
}}
QPushButton[role="chip"]:hover {{
    border-color: {COLORS['peach']};
    background: #FFF5EE;
    color: {COLORS['coral_dark']};
}}
QPushButton#Segment {{
    background: transparent;
    color: {COLORS['muted']};
    border: 0;
    border-radius: 8px;
    padding: 6px 14px;
    font-weight: 600;
}}
QPushButton#Segment:hover {{
    color: {COLORS['ink']};
}}
QPushButton#Segment:checked {{
    background: {COLORS['surface']};
    color: {COLORS['coral_dark']};
}}
QFrame#SegmentBar {{
    background: #F6ECE3;
    border: 1px solid #F2E2D5;
    border-radius: 11px;
}}

/* ------------------------------------------------------------------ input */
QLineEdit, QPlainTextEdit, QTextEdit, QSpinBox, QDoubleSpinBox, QComboBox {{
    background: {COLORS['surface']};
    border: 1px solid {COLORS['line_strong']};
    border-radius: 10px;
    padding: 7px 10px;
    color: {COLORS['ink']};
    selection-background-color: {COLORS['coral_soft']};
}}
QLineEdit:focus, QPlainTextEdit:focus, QTextEdit:focus, QSpinBox:focus,
QDoubleSpinBox:focus, QComboBox:focus {{
    border: 1px solid {COLORS['coral']};
    background: #FFFCF9;
}}
QLineEdit:disabled, QPlainTextEdit:disabled, QTextEdit:disabled,
QComboBox:disabled, QSpinBox:disabled {{
    background: #F8F3ED;
    color: #B6AAA0;
    border-color: #F0E4D9;
}}
QComboBox {{
    padding-right: 30px;
}}
QComboBox::drop-down {{
    border: 0;
    width: 28px;
}}
QComboBox QAbstractItemView {{
    background: {COLORS['surface']};
    border: 1px solid {COLORS['line']};
    border-radius: 10px;
    padding: 4px;
    selection-background-color: {COLORS['coral_soft']};
    selection-color: {COLORS['ink']};
    outline: 0;
}}
QPlainTextEdit#ChatInput {{
    background: transparent;
    border: 0;
    padding: 6px 4px;
    font-size: 9.5pt;
}}
QPlainTextEdit#ChatInput:focus {{
    background: transparent;
    border: 0;
}}
QFrame#Composer {{
    background: {COLORS['surface']};
    border: 1px solid {COLORS['line_strong']};
    border-radius: 16px;
}}
QFrame#Composer:focus-within {{
    border-color: {COLORS['coral']};
}}
QLineEdit#TerminalInput {{
    background: {COLORS['dark_soft']};
    border: 1px solid #4A434F;
    color: #F9F1E8;
    font-family: "__MONO_FONT__";
}}
QLineEdit#TerminalInput:focus {{
    border-color: {COLORS['teal']};
}}
QComboBox#DarkCombo {{
    background: {COLORS['dark_soft']};
    color: #F0E7DE;
    border: 1px solid #4A434F;
}}
QCheckBox {{
    spacing: 7px;
    color: {COLORS['ink_soft']};
}}
QCheckBox::indicator {{
    width: 16px;
    height: 16px;
    border-radius: 5px;
    border: 1px solid {COLORS['line_strong']};
    background: white;
}}
QCheckBox::indicator:checked {{
    background: {COLORS['coral']};
    border-color: {COLORS['coral']};
    image: url({(Path(__file__).resolve().parents[2] / 'assets' / 'check.png').as_posix()});
}}
QSpinBox::up-button, QSpinBox::down-button {{
    width: 0;
    height: 0;
    border: 0;
}}
QSpinBox {{
    padding-right: 10px;
}}
QSlider::groove:horizontal {{
    height: 5px;
    background: #F1E2D6;
    border-radius: 2px;
}}
QSlider::sub-page:horizontal {{
    background: {COLORS['peach']};
    border-radius: 2px;
}}
QSlider::handle:horizontal {{
    background: {COLORS['coral']};
    width: 15px;
    height: 15px;
    margin: -5px 0;
    border-radius: 7px;
}}

/* --------------------------------------------------------------- scrollbar */
QScrollArea {{
    border: 0;
    background: transparent;
}}
QScrollBar:vertical {{
    background: transparent;
    width: 9px;
    margin: 2px;
}}
QScrollBar::handle:vertical {{
    background: #E3D1C2;
    border-radius: 4px;
    min-height: 30px;
}}
QScrollBar::handle:vertical:hover {{
    background: #D2B9A6;
}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0;
}}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
    background: transparent;
}}
QScrollBar:horizontal {{
    background: transparent;
    height: 9px;
}}
QScrollBar::handle:horizontal {{
    background: #E3D1C2;
    border-radius: 4px;
    min-width: 30px;
}}

/* --------------------------------------------------------------- chat */
QFrame#Bubble {{
    border-radius: 15px;
}}
QFrame#Bubble[role="me"] {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 #FFE4D7, stop:1 #FFD9C7);
    border: 1px solid #F8C7AF;
}}
QFrame#Bubble[role="peer"] {{
    background: {COLORS['surface']};
    border: 1px solid {COLORS['line']};
}}
QLabel#BubbleName {{
    color: {COLORS['muted']};
    font-size: 8.5pt;
    font-weight: 600;
}}
QLabel#BubbleTime {{
    color: #AD9F93;
    font-size: 7.5pt;
}}
QLabel#BubbleText {{
    color: {COLORS['ink']};
    font-size: 9.5pt;
}}
QFrame#Avatar {{
    border-radius: 16px;
}}
QLabel#AvatarText {{
    color: white;
    font-weight: 700;
    font-size: 10pt;
}}
QLabel#SystemNote {{
    background: #F5EEE6;
    color: #8E8074;
    border-radius: 9px;
    padding: 4px 12px;
    font-size: 8.5pt;
}}
QFrame#Typing {{
    background: {COLORS['surface']};
    border: 1px solid {COLORS['line']};
    border-radius: 13px;
}}

/* --------------------------------------------------------------- terminal */
QPlainTextEdit#TerminalOutput {{
    background: {COLORS['dark']};
    border: 0;
    border-radius: 14px;
    color: #F4EDE4;
    font-family: "__MONO_FONT__";
    font-size: 9.5pt;
    padding: 14px;
    selection-background-color: #5A4B52;
}}

/* --------------------------------------------------------------- progress */
QProgressBar {{
    background: #F6EADF;
    border: 0;
    border-radius: 4px;
    height: 8px;
    text-align: center;
    color: transparent;
}}
QProgressBar::chunk {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 {COLORS['peach']}, stop:1 {COLORS['coral']});
    border-radius: 4px;
}}
QProgressBar#Teal::chunk {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 #8ADBCF, stop:1 {COLORS['teal']});
}}

/* --------------------------------------------------------------- tabs */
QTabWidget::pane {{
    border: 0;
    background: transparent;
}}
QTabBar::tab {{
    background: transparent;
    color: {COLORS['muted']};
    padding: 8px 16px;
    margin-right: 4px;
    border-radius: 9px;
    font-weight: 600;
}}
QTabBar::tab:selected {{
    background: {COLORS['surface']};
    color: {COLORS['coral_dark']};
}}

/* --------------------------------------------------------------- dialogs */
QDialog {{
    background: {COLORS['bg']};
}}
QMessageBox {{
    background: {COLORS['bg']};
}}
QMessageBox QLabel {{
    color: {COLORS['ink']};
}}
QMenu {{
    background: white;
    border: 1px solid {COLORS['line']};
    border-radius: 8px;
    padding: 5px;
}}
QMenu::item {{
    padding: 6px 24px 6px 12px;
    border-radius: 6px;
}}
QMenu::item:selected {{
    background: {COLORS['coral_soft']};
}}
"""

STYLESHEET += f"""
QPushButton[role="primary"] {{
    background: {COLORS['coral']};
    color: white;
    border: 0;
    border-radius: 11px;
    padding: 9px 18px;
    font-weight: 600;
}}
QPushButton[role="primary"]:hover {{ background: #F0654B; }}
QPushButton[role="primary"]:pressed {{ background: {COLORS['coral_dark']}; }}
QPushButton[role="primary"]:disabled {{ background: #EBC8BB; color: #FFF8F4; }}
QPushButton[role="secondary"] {{
    background: {COLORS['surface']};
    color: {COLORS['coral_dark']};
    border: 1px solid #F3CDBA;
    border-radius: 11px;
    padding: 8px 15px;
    font-weight: 600;
}}
QPushButton[role="secondary"]:hover {{ background: #FFF3EB; border-color: {COLORS['coral']}; }}
QPushButton[role="ghost"] {{
    background: transparent;
    color: {COLORS['ink_soft']};
    border: 1px solid transparent;
    border-radius: 9px;
    padding: 6px 10px;
}}
QPushButton[role="ghost"]:hover {{ background: #F8EEE5; color: {COLORS['ink']}; }}
QPushButton#TokenPreset {{
    background: #FFF8F2;
    color: {COLORS['muted']};
    border: 1px solid #F2DECF;
    border-radius: 7px;
    padding: 1px 6px;
    font-size: 8.5pt;
}}
QPushButton#TokenPreset:hover {{
    background: #FFF0E6;
    color: {COLORS['coral_dark']};
    border-color: #EEC5B2;
}}
QPushButton[role="danger"] {{
    background: {COLORS['danger_soft']};
    color: {COLORS['danger']};
    border: 1px solid #F6C9CF;
    border-radius: 10px;
    padding: 8px 14px;
    font-weight: 600;
}}
QPushButton[role="terminal"] {{
    background: transparent;
    color: #CFC3D1;
    border: 1px solid #514852;
    border-radius: 8px;
    padding: 3px 10px;
    font-size: 8.5pt;
}}
QPushButton[role="terminal"]:hover {{ background: #413A45; color: white; }}

QFrame#Segmented {{
    background: #F6ECE3;
    border: 1px solid #F2E2D5;
    border-radius: 12px;
}}
QFrame#Segmented QPushButton#Segment {{
    padding: 6px 18px;
}}
QFrame#PeerBar {{
    background: #FFFCF8;
    border-bottom: 1px solid {COLORS['line']};
    border-top-left-radius: 18px;
    border-top-right-radius: 18px;
}}
QFrame#TopBar {{
    background: {COLORS['surface']};
    border-bottom: 1px solid {COLORS['line']};
}}
QFrame#TitleBar {{
    background: #FFFDFB;
    border-bottom: 1px solid {COLORS['line']};
}}
QPushButton#WinButton {{
    background: transparent;
    border: 0;
    border-radius: 7px;
    color: {COLORS['muted']};
    font-size: 13pt;
    padding: 0;
}}
QPushButton#WinButton:hover {{ background: #F4E9DF; color: {COLORS['ink']}; }}
QPushButton#WinButtonClose:hover {{ background: {COLORS['danger']}; color: white; }}
QPushButton#LangButton {{
    background: {COLORS['surface_warm']};
    border: 1px solid {COLORS['line']};
    border-radius: 8px;
    color: {COLORS['coral_dark']};
    font-size: 8.5pt;
    font-weight: 700;
}}
QPushButton#LangButton:hover {{
    background: {COLORS['coral_soft']};
    border-color: {COLORS['coral']};
}}
QFrame#AuthorRow {{
    background: #FFFCF8;
    border: 1px solid {COLORS['line']};
    border-radius: 11px;
}}
QDialog#AboutDialog {{
    background: #FFF9F4;
}}
QFrame#StatusBar {{
    background: #FFFDFB;
    border-top: 1px solid {COLORS['line']};
}}
QLabel#Body {{ font-size: 8.5pt; color: {COLORS['ink_soft']}; }}
QLabel#StatValue {{ font-size: 12pt; font-weight: 700; color: {COLORS['ink']}; }}
QLabel#Strong {{ font-size: 9.5pt; font-weight: 600; color: {COLORS['ink']}; }}
QLabel#DropTitle {{ font-size: 10.5pt; font-weight: 600; color: {COLORS['ink']}; }}
QLabel#TransferName {{
    font-size: 9.5pt;
    font-weight: 600;
    color: {COLORS['ink']};
}}
QFrame#TransferCard {{
    background: #FFFCF8;
    border: 1px solid {COLORS['line']};
    border-radius: 13px;
}}
QFrame#TerminalBar {{
    background: {COLORS['dark']};
    border-top-left-radius: 18px;
    border-top-right-radius: 18px;
}}
QPlainTextEdit#Terminal {{
    background: {COLORS['dark']};
    border: 0;
    border-radius: 0;
    color: #F4EDE4;
    font-size: 9.5pt;
    padding: 12px 14px;
    selection-background-color: #5A4B52;
}}
QFrame#TerminalInputBar {{
    background: {COLORS['dark']};
    border-bottom-left-radius: 18px;
    border-bottom-right-radius: 18px;
}}
QLabel#TerminalHint {{ color: #B9ABBD; font-size: 8.5pt; }}
QLabel#TerminalPrompt {{ color: {COLORS['teal']}; font-size: 14pt; font-weight: 700; }}
QCheckBox#TerminalCheck {{ color: #CFC3D1; font-size: 8.5pt; spacing: 5px; }}
QCheckBox#TerminalCheck::indicator {{
    background: #3A3540;
    border: 1px solid #5B5060;
    border-radius: 4px;
}}
QCheckBox#TerminalCheck::indicator:checked {{
    background: {COLORS['teal']};
    border-color: {COLORS['teal']};
    image: url({(Path(__file__).resolve().parents[2] / 'assets' / 'check.png').as_posix()});
}}
QScrollArea#ChatScroll, QScrollArea#ChatScroll > QWidget > QWidget {{
    background: transparent;
}}
QLabel#Pill[tone="warm"] {{
    background: {COLORS['amber_soft']};
    color: #9A6C0E;
}}
QLabel#Pill[tone="error"] {{
    background: {COLORS['danger_soft']};
    color: {COLORS['danger']};
}}
QFrame#ImageChip {{
    background: #FFF8F1;
    border: 1px solid #F2DFCF;
    border-radius: 10px;
}}
QLabel#ImageThumb {{
    background: #F4E8DD;
    border-radius: 7px;
}}
QLabel#BubbleImage {{
    border-radius: 9px;
    background: #FBF3EB;
}}
QSizeGrip {{ background: transparent; }}
"""
