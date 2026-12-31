from __future__ import annotations

import math
import time
from typing import Any

from PyQt5.QtCore import QPointF, QRectF, QSize, Qt, QTimer, pyqtSignal
from PyQt5.QtGui import (
    QBrush,
    QColor,
    QFont,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)
from PyQt5.QtWidgets import (
    QComboBox,
    QFrame,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from .theme import COLORS, mono_font, ui_font, ui_font_family


class IconBadge(QWidget):
    """Small painted icon tile; avoids external image assets."""

    def __init__(self, kind: str, color: str = COLORS["coral"], size: int = 38, parent=None) -> None:
        super().__init__(parent)
        self.kind = kind
        self.color = QColor(color)
        self.setFixedSize(size, size)

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        rect = QRectF(0.5, 0.5, self.width() - 1, self.height() - 1)
        gradient = QLinearGradient(rect.topLeft(), rect.bottomRight())
        gradient.setColorAt(0, self.color.lighter(112))
        gradient.setColorAt(1, self.color)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QBrush(gradient))
        painter.drawRoundedRect(rect, 11, 11)
        pen = QPen(QColor("#FFFFFF"))
        pen.setWidthF(max(1.6, self.width() / 22))
        pen.setCapStyle(Qt.RoundCap)
        pen.setJoinStyle(Qt.RoundJoin)
        painter.setPen(pen)
        painter.setBrush(QColor("#FFFFFF"))
        w, h = self.width(), self.height()
        cx, cy = w / 2, h / 2
        if self.kind == "uart":
            for index, y in enumerate((0.38, 0.5, 0.62)):
                x1 = w * (0.28 + index * 0.03)
                x2 = w * (0.72 - index * 0.03)
                painter.drawLine(QPointF(x1, h * y), QPointF(x2, h * y))
            painter.drawEllipse(QPointF(w * 0.3, h * 0.5), w * 0.06, w * 0.06)
        elif self.kind == "usb":
            painter.drawLine(QPointF(cx, h * 0.70), QPointF(cx, h * 0.34))
            painter.drawLine(QPointF(cx, h * 0.55), QPointF(w * 0.34, h * 0.43))
            painter.drawLine(QPointF(w * 0.34, h * 0.43), QPointF(w * 0.34, h * 0.31))
            painter.drawLine(QPointF(cx, h * 0.60), QPointF(w * 0.66, h * 0.49))
            painter.drawEllipse(QPointF(w * 0.66, h * 0.49), w * 0.055, w * 0.055)
            painter.drawEllipse(QPointF(cx, h * 0.30), w * 0.065, w * 0.065)
        elif self.kind == "llm":
            star = QPainterPath()
            star.moveTo(cx, h * 0.24)
            star.quadTo(cx + w * 0.04, cy - h * 0.04, w * 0.76, cy)
            star.quadTo(cx + w * 0.04, cy + h * 0.04, cx, h * 0.76)
            star.quadTo(cx - w * 0.04, cy + h * 0.04, w * 0.24, cy)
            star.quadTo(cx - w * 0.04, cy - h * 0.04, cx, h * 0.24)
            painter.drawPath(star)
        elif self.kind == "settings":
            for index, y in enumerate((0.36, 0.5, 0.64)):
                painter.drawLine(QPointF(w * 0.27, h * y), QPointF(w * 0.73, h * y))
                x = w * (0.42 if index != 1 else 0.58)
                painter.drawEllipse(QPointF(x, h * y), w * 0.065, w * 0.065)
        elif self.kind == "file":
            path = QPainterPath()
            path.moveTo(w * 0.34, h * 0.26)
            path.lineTo(w * 0.58, h * 0.26)
            path.lineTo(w * 0.66, h * 0.36)
            path.lineTo(w * 0.66, h * 0.72)
            path.lineTo(w * 0.34, h * 0.72)
            path.closeSubpath()
            painter.drawPath(path)
            painter.drawLine(QPointF(w * 0.4, h * 0.48), QPointF(w * 0.6, h * 0.48))
            painter.drawLine(QPointF(w * 0.4, h * 0.58), QPointF(w * 0.6, h * 0.58))
        elif self.kind == "terminal":
            painter.drawLine(QPointF(w * 0.31, h * 0.38), QPointF(w * 0.44, h * 0.5))
            painter.drawLine(QPointF(w * 0.44, h * 0.5), QPointF(w * 0.31, h * 0.62))
            painter.drawLine(QPointF(w * 0.52, h * 0.63), QPointF(w * 0.7, h * 0.63))
        elif self.kind == "chat":
            path = QPainterPath()
            path.addRoundedRect(QRectF(w * 0.27, h * 0.3, w * 0.46, h * 0.33), 5, 5)
            painter.drawPath(path)
            painter.drawLine(QPointF(w * 0.4, h * 0.63), QPointF(w * 0.35, h * 0.72))
            painter.drawLine(QPointF(w * 0.35, h * 0.72), QPointF(w * 0.5, h * 0.63))
        else:
            painter.drawEllipse(QPointF(cx, cy), w * 0.18, w * 0.18)


class LogoMark(QWidget):
    def __init__(self, size: int = 48, parent=None) -> None:
        super().__init__(parent)
        self.setFixedSize(size, size)

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        rect = QRectF(0.5, 0.5, self.width() - 1, self.height() - 1)
        gradient = QLinearGradient(rect.topLeft(), rect.bottomRight())
        gradient.setColorAt(0, QColor("#FF9B72"))
        gradient.setColorAt(1, QColor("#F25F4B"))
        painter.setPen(Qt.NoPen)
        painter.setBrush(gradient)
        painter.drawRoundedRect(rect, 15, 15)
        pen = QPen(QColor("#FFFFFF"))
        pen.setWidthF(max(2.0, self.width() / 18))
        pen.setCapStyle(Qt.RoundCap)
        painter.setPen(pen)
        painter.setBrush(Qt.NoBrush)
        r = self.width() * 0.13
        painter.drawEllipse(QPointF(self.width() * 0.33, self.height() * 0.36), r, r)
        painter.drawEllipse(QPointF(self.width() * 0.67, self.height() * 0.64), r, r)
        painter.drawLine(
            QPointF(self.width() * 0.4, self.height() * 0.44),
            QPointF(self.width() * 0.6, self.height() * 0.56),
        )


class NavItem(QFrame):
    clicked = pyqtSignal()

    def __init__(
        self,
        key: str,
        title: str,
        subtitle: str,
        icon_kind: str,
        color: str,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.key = key
        self.setObjectName("NavItem")
        self.setProperty("active", False)
        self.setAttribute(Qt.WA_Hover, True)
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedHeight(62)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 8, 12, 8)
        layout.setSpacing(11)
        self.badge = IconBadge(icon_kind, color, 36)
        layout.addWidget(self.badge)
        text_box = QVBoxLayout()
        text_box.setContentsMargins(0, 0, 0, 0)
        text_box.setSpacing(1)
        self.title = QLabel(title)
        self.title.setObjectName("NavTitle")
        self.subtitle = QLabel(subtitle)
        self.subtitle.setObjectName("NavSub")
        text_box.addWidget(self.title)
        text_box.addWidget(self.subtitle)
        layout.addLayout(text_box, 1)

    def set_active(self, active: bool) -> None:
        if bool(self.property("active")) != active:
            self.setProperty("active", active)
            self.style().unpolish(self)
            self.style().polish(self)
            self.update()

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.LeftButton:
            self.clicked.emit()
        super().mousePressEvent(event)


class Pill(QLabel):
    def __init__(self, text: str = "", tone: str = "neutral", parent=None) -> None:
        super().__init__(text, parent)
        self.setObjectName("Pill")
        self.setAlignment(Qt.AlignCenter)
        self.set_tone(tone)

    def set_tone(self, tone: str) -> None:
        self.setProperty("tone", tone)
        self.style().unpolish(self)
        self.style().polish(self)

    def set_status(self, text: str, tone: str) -> None:
        self.setText(text)
        self.set_tone(tone)


class Card(QFrame):
    def __init__(self, parent=None, *, soft: bool = False, dark: bool = False, margins=(20, 18, 20, 18), spacing: int = 12) -> None:
        super().__init__(parent)
        self.setObjectName("DarkCard" if dark else ("SoftCard" if soft else "Card"))
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(*margins)
        self.body.setSpacing(spacing)

    def add(self, widget: QWidget, stretch: int = 0) -> QWidget:
        self.body.addWidget(widget, stretch)
        return widget


def add_shadow(widget: QWidget, blur: int = 28, y: int = 6, alpha: int = 26) -> None:
    effect = QGraphicsDropShadowEffect(widget)
    effect.setBlurRadius(blur)
    effect.setOffset(0, y)
    effect.setColor(QColor(120, 80, 60, alpha))
    widget.setGraphicsEffect(effect)


class SectionHeader(QWidget):
    def __init__(self, title: str, subtitle: str = "", right: QWidget | None = None, parent=None) -> None:
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)
        text = QVBoxLayout()
        text.setContentsMargins(0, 0, 0, 0)
        text.setSpacing(2)
        self.title = QLabel(title)
        self.title.setObjectName("H2")
        text.addWidget(self.title)
        if subtitle:
            self.subtitle = QLabel(subtitle)
            self.subtitle.setObjectName("Sub")
            text.addWidget(self.subtitle)
        layout.addLayout(text, 1)
        if right is not None:
            layout.addWidget(right, 0, Qt.AlignVCenter)


class EmptyState(QWidget):
    def __init__(self, icon: str, title: str, text: str, parent=None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 30, 20, 30)
        layout.setSpacing(8)
        layout.setAlignment(Qt.AlignCenter)
        self.icon = QLabel(icon)
        self.icon.setObjectName("EmptyIcon")
        self.icon.setAlignment(Qt.AlignCenter)
        self.title = QLabel(title)
        self.title.setObjectName("EmptyTitle")
        self.title.setAlignment(Qt.AlignCenter)
        self.text = QLabel(text)
        self.text.setObjectName("EmptyText")
        self.text.setAlignment(Qt.AlignCenter)
        self.text.setWordWrap(True)
        self.text.setMaximumWidth(420)
        layout.addWidget(self.icon)
        layout.addWidget(self.title)
        layout.addWidget(self.text)


class Avatar(QFrame):
    def __init__(self, text: str, color: str, size: int = 34, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("Avatar")
        self.setFixedSize(size, size)
        self.setStyleSheet(
            f"QFrame#Avatar {{ background: {color}; border-radius: {size // 2}px; }}"
        )
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        label = QLabel((text or "?").strip()[:1].upper())
        label.setObjectName("AvatarText")
        label.setAlignment(Qt.AlignCenter)
        layout.addWidget(label)


class ChatBubble(QWidget):
    """One chat message with an avatar, name, timestamp and optional status."""

    def __init__(
        self,
        text: str,
        *,
        mine: bool,
        nickname: str,
        timestamp: str = "",
        color: str = COLORS["teal"],
        image_path: str = "",
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.mine = mine
        outer = QHBoxLayout(self)
        outer.setContentsMargins(2, 4, 2, 4)
        outer.setSpacing(10)
        avatar = Avatar("我" if mine else "友", color)
        bubble = QFrame()
        bubble.setObjectName("Bubble")
        bubble.setProperty("role", "me" if mine else "peer")
        bubble_layout = QVBoxLayout(bubble)
        bubble_layout.setContentsMargins(14, 9, 14, 10)
        bubble_layout.setSpacing(3)
        header = QHBoxLayout()
        header.setContentsMargins(0, 0, 0, 0)
        header.setSpacing(8)
        name = QLabel(("我" if mine else nickname) or "对方")
        name.setObjectName("BubbleName")
        time_label = QLabel(timestamp or time.strftime("%H:%M"))
        time_label.setObjectName("BubbleTime")
        header.addWidget(name)
        header.addStretch(1)
        header.addWidget(time_label)
        self.body = QLabel(text)
        self.body.setObjectName("BubbleText")
        self.body.setProperty("i18n_skip", True)
        self.body.setWordWrap(True)
        self.body.setTextFormat(Qt.PlainText)
        self.body.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.body.setMaximumWidth(600)
        self.body.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Minimum)
        self.status = QLabel("")
        self.status.setObjectName("BubbleTime")
        self.status.setAlignment(Qt.AlignRight)
        bubble_layout.addLayout(header)
        bubble_layout.addWidget(self.body)
        if image_path:
            pixmap = QPixmap(image_path)
            if not pixmap.isNull():
                image = QLabel()
                image.setObjectName("BubbleImage")
                image.setPixmap(
                    pixmap.scaled(240, 160, Qt.KeepAspectRatio, Qt.SmoothTransformation)
                )
                bubble_layout.addWidget(image)
        bubble_layout.addWidget(self.status)
        bubble.setMinimumWidth(260)
        bubble.setMaximumWidth(600)
        if mine:
            outer.addStretch(1)
            outer.addWidget(bubble, 0, Qt.AlignTop)
            outer.addWidget(avatar, 0, Qt.AlignTop)
        else:
            outer.addWidget(avatar, 0, Qt.AlignTop)
            outer.addWidget(bubble, 0, Qt.AlignTop)
            outer.addStretch(1)

    def set_status(self, text: str, tone: str = "muted") -> None:
        colors = {
            "muted": COLORS["muted"],
            "success": COLORS["success"],
            "danger": COLORS["danger"],
        }
        self.status.setText(text)
        self.status.setStyleSheet(f"color: {colors.get(tone, COLORS['muted'])}; font-size: 7.5pt;")

    def text(self) -> str:
        return self.body.text()


class MarkdownBubble(QWidget):
    """Assistant bubble that renders Markdown and grows while streaming."""

    def __init__(self, nickname: str = "WarmLink AI", parent=None) -> None:
        super().__init__(parent)
        outer = QHBoxLayout(self)
        outer.setContentsMargins(2, 4, 2, 4)
        outer.setSpacing(10)
        outer.addWidget(Avatar("AI", COLORS["plum"]), 0, Qt.AlignTop)
        bubble = QFrame()
        bubble.setObjectName("Bubble")
        bubble.setProperty("role", "peer")
        layout = QVBoxLayout(bubble)
        layout.setContentsMargins(14, 9, 14, 8)
        layout.setSpacing(4)
        header = QHBoxLayout()
        header.setContentsMargins(0, 0, 0, 0)
        name = QLabel(nickname)
        name.setObjectName("BubbleName")
        self.time_label = QLabel(time.strftime("%H:%M"))
        self.time_label.setObjectName("BubbleTime")
        header.addWidget(name)
        header.addStretch(1)
        header.addWidget(self.time_label)
        self.view = QTextBrowser()
        self.view.setOpenExternalLinks(True)
        self.view.setFrameShape(QFrame.NoFrame)
        self.view.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.view.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.view.setStyleSheet(
            "QTextBrowser { background: transparent; border: 0; color: #37322E;"
            f" font-family: '{ui_font_family()}'; font-size: 9.5pt; padding: 0; }}"
        )
        self.view.setMinimumWidth(320)
        self.view.setMaximumWidth(620)
        self.view.document().setDocumentMargin(0)
        self.view.document().setDefaultStyleSheet(
            f"""
            body {{ color: #37322E; font-family: '{ui_font_family()}'; font-size: 9.5pt; }}
            p {{ margin: 4px 0; }}
            h1, h2, h3, h4 {{ color: #3B332D; margin-top: 10px; margin-bottom: 4px; }}
            h1 {{ font-size: 13pt; }}
            h2 {{ font-size: 11.5pt; }}
            h3 {{ font-size: 10.5pt; }}
            ul, ol {{ margin-top: 4px; margin-bottom: 4px; }}
            li {{ margin: 2px 0; }}
            table {{ border-collapse: collapse; margin: 7px 0; }}
            th {{ background: #FBF1E9; color: #5B4B41; font-weight: 600; }}
            th, td {{ border: 1px solid #EADDD2; padding: 5px 9px; }}
            code {{ background: #F7EDE5; color: #A34E3E; padding: 1px 4px; }}
            pre {{ background: #FBF5EF; color: #4A4038; padding: 8px; margin: 6px 0; }}
            blockquote {{ color: #6B5B50; margin-left: 0; padding-left: 9px; }}
            a {{ color: {COLORS['coral']}; }}
            """
        )
        self._text = ""
        layout.addLayout(header)
        layout.addWidget(self.view)
        self.status = QLabel("正在生成…")
        self.status.setObjectName("BubbleTime")
        layout.addWidget(self.status)
        outer.addWidget(bubble, 0, Qt.AlignTop)
        outer.addStretch(1)
        self._bubble = bubble
        self._update_height()

    def set_markdown(self, text: str, *, done: bool = False) -> None:
        changed = text != self._text
        self._text = text
        if changed:
            self.view.document().setMarkdown(text)
            self._update_height()
            QTimer.singleShot(0, self._update_height)
        if done:
            self.status.setText("")
        else:
            self.status.setText("正在生成…")

    def append(self, text: str) -> None:
        self.set_markdown(self._text + text)

    def _update_height(self) -> None:
        width = self.view.viewport().width() or self.view.width()
        width = max(300, min(620, width - 2))
        self.view.document().setTextWidth(width)
        height = int(self.view.document().size().height()) + 6
        self.view.setFixedHeight(max(26, min(700, height)))
        self.view.verticalScrollBar().setValue(0)

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        QTimer.singleShot(0, self._update_height)


class ChatInput(QWidget):
    submitted = pyqtSignal()

    def __init__(self, placeholder: str = "说点什么…", parent=None) -> None:
        super().__init__(parent)
        from PyQt5.QtWidgets import QPlainTextEdit

        self.edit = QPlainTextEdit()
        self.edit.setObjectName("ChatInput")
        self.edit.setPlaceholderText(placeholder)
        self.edit.setFixedHeight(52)
        self.edit.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.edit.installEventFilter(self)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.edit)

    def eventFilter(self, obj, event):  # noqa: N802
        from PyQt5.QtCore import QEvent
        from PyQt5.QtGui import QKeyEvent

        if obj is self.edit and event.type() == QEvent.KeyPress:
            key = event  # type: QKeyEvent
            if key.key() in (Qt.Key_Return, Qt.Key_Enter) and not (key.modifiers() & Qt.ShiftModifier):
                self.submitted.emit()
                return True
        return super().eventFilter(obj, event)

    def text(self) -> str:
        return self.edit.toPlainText()

    def clear(self) -> None:
        self.edit.clear()

    def setFocus(self) -> None:  # noqa: N802
        self.edit.setFocus()


class NoWheelComboBox(QComboBox):
    def wheelEvent(self, event) -> None:  # noqa: N802
        if self.hasFocus():
            super().wheelEvent(event)
        else:
            event.ignore()

    def paintEvent(self, event) -> None:  # noqa: N802
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        color = QColor(COLORS["muted"] if self.isEnabled() else COLORS["line_strong"])
        pen = QPen(color, 1.6)
        pen.setCapStyle(Qt.RoundCap)
        pen.setJoinStyle(Qt.RoundJoin)
        painter.setPen(pen)
        x = self.width() - 16
        y = self.height() / 2 - 1
        painter.drawLine(QPointF(x - 4, y - 2), QPointF(x, y + 2))
        painter.drawLine(QPointF(x, y + 2), QPointF(x + 4, y - 2))
        painter.end()


class Toast(QLabel):
    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setObjectName("Toast")
        self.setAlignment(Qt.AlignCenter)
        self.setWordWrap(True)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.setStyleSheet(
            f"QLabel#Toast {{ background: {COLORS['dark']}; color: white;"
            " border-radius: 10px; padding: 9px 16px; font-size: 9pt; }"
        )
        self.hide()

    def show_message(self, text: str, msec: int = 3200) -> None:
        self.setText(text)
        self.adjustSize()
        parent = self.parentWidget()
        if parent:
            x = max(12, (parent.width() - self.width()) // 2)
            y = parent.height() - self.height() - 28
            self.move(x, y)
        self.show()
        self.raise_()
        from PyQt5.QtCore import QTimer

        QTimer.singleShot(msec, self.hide)


class StatItem(QWidget):
    def __init__(self, label: str, value: str = "—", parent=None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(1)
        self.value = QLabel(value)
        self.value.setObjectName("StatValue")
        self.value.setStyleSheet(
            f"font-size: 13pt; font-weight: 700; color: {COLORS['ink']};"
        )
        self.label = QLabel(label)
        self.label.setObjectName("Tiny")
        layout.addWidget(self.value)
        layout.addWidget(self.label)

    def set_value(self, text: str) -> None:
        self.value.setText(text)
