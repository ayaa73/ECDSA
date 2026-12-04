"""Shared building blocks for P3's birthday-attack and nonce-reuse Learn pages.

Everything is painted or styled from the app's own theme (theme_colors), so the pages follow the
light/dark Wine-to-Rosewood switch.  Prose uses Georgia; numbers and formulas use a typewriter face.
"""
from __future__ import annotations

import math
import time

from PySide6.QtCore import QEvent, QObject, QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen, QRadialGradient
from PySide6.QtWidgets import (
    QApplication, QComboBox, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton, QScrollArea,
    QSizePolicy, QVBoxLayout, QWidget,
)

from ecdsa_edu.gui.app import current_theme, theme_colors

SERIF = "Georgia"
TYPE_FAMILIES = ["Special Elite", "Courier New", "Consolas", "Menlo", "DejaVu Sans Mono", "monospace"]
TYPE_CSS = '"Special Elite", "Courier New", Consolas, Menlo, "DejaVu Sans Mono", monospace'
GOLD = QColor("#E8B13C")


class PageScrollComboBox(QComboBox):
    """Keep a closed dropdown from stealing the page's mouse-wheel scroll."""

    def wheelEvent(self, event) -> None:  # noqa: N802 (Qt naming)
        if self.view().isVisible():
            super().wheelEvent(event)
        else:
            # Ignoring the event lets the lesson's outer scroll area receive it.
            event.ignore()


def colors() -> dict:
    return theme_colors(current_theme())


def typewriter(pt: float = 11, bold: bool = False) -> QFont:
    f = QFont()
    f.setFamilies(TYPE_FAMILIES)
    f.setPointSizeF(pt)
    f.setBold(bold)
    f.setStyleHint(QFont.StyleHint.TypeWriter)
    return f


def N(text) -> str:
    """Rich-text span for numbers and calculations (typewriter face)."""
    return (f'<span style="font-family:\'Special Elite\',\'Courier New\',Consolas,Menlo,\'DejaVu Sans Mono\',monospace;">'
            f'{text}</span>')


def sci(L: float) -> str:
    e = math.floor(L)
    return f"{10 ** (L - e):.2f} × 10<sup>{e}</sup>"


def lesson_qss(c: dict) -> str:
    return f"""
QWidget#lessonRoot, QScrollArea#lessonScroll, QWidget#lessonCol {{ background: {c['window']}; }}
QScrollArea#messageLog, QScrollArea#messageLog > QWidget > QWidget {{ background: transparent; border: 0; }}
QLabel {{ background: transparent; color: {c['text']}; font-family: {SERIF}; font-size: 12pt; }}
QLabel#lh1 {{ font-size: 25pt; color: {c['heading']}; }}
QLabel#lede {{ color: {c['muted']}; font-style: italic; }}
QLabel#lh2 {{ font-size: 16pt; color: {c['accent'] if current_theme() == 'dark' else c['accent']}; }}
QLabel#badge {{ background: {c['accent']}; color: {c['accent_text']}; border-radius: 17px; font-family: {TYPE_CSS}; font-size: 11pt; }}
QLabel#eq {{ background: {c['surface']}; border: 1px solid {c['border']}; border-radius: 10px; padding: 10px 14px;
    font-family: {TYPE_CSS}; font-size: 12pt; }}
QLabel#dim {{ color: {c['muted']}; font-size: 11pt; }}
QLabel#why {{ background: {c['peach']}; border-left: 4px solid {c['warning']}; border-radius: 6px; padding: 8px 12px; font-size: 11pt; }}
QLabel#chip {{ background: {c['pink']}; border: 1px solid {c['accent']}; border-radius: 7px; padding: 1px 9px;
    font-family: {TYPE_CSS}; font-size: 11pt; }}
QLabel#okmsg {{ color: {c['ok']}; }} QLabel#badmsg {{ color: {c['error']}; }}
QLabel#mono {{ font-family: {TYPE_CSS}; font-size: 10.5pt; }}
QFrame#card {{ background: {c['panel']}; border: 1px solid {c['border']}; border-radius: 14px; }}
QFrame#card QLabel#eq {{ background: {c['surface']}; }}
QFrame#noteCard {{ background: {c['peach']}; border: 1px solid {c['warning']}; border-radius: 14px; }}
QFrame#warnCard {{ background: {c['invalid']}; border: 1px solid {c['error']}; border-radius: 14px; }}
QFrame#hitCard {{ background: {c['pink']}; border: 2px solid {c['accent']}; border-radius: 14px; }}
QPushButton {{ font-family: {TYPE_CSS}; font-size: 10.5pt; border: 1px solid {c['border']}; border-radius: 10px;
    padding: 7px 16px; background: {c['input']}; color: {c['text']}; }}
QPushButton:hover {{ border-color: {c['accent']}; background: {c['hover']}; }}
QPushButton:disabled {{ color: {c['disabled_text']}; background: {c['disabled']}; }}
QPushButton[primary="true"] {{ background: {c['accent']}; color: {c['accent_text']}; border-color: {c['accent']}; }}
QPushButton[primary="true"]:hover {{ background: {c['accent_hover']}; }}
QComboBox, QLineEdit {{ font-family: {TYPE_CSS}; font-size: 10.5pt; background: {c['input']}; color: {c['text']};
    border: 1px solid {c['border']}; border-radius: 8px; padding: 5px 8px; }}
QTableWidget#lessonTable {{ background: {c['panel']}; color: {c['text']}; border: 1px solid {c['border']};
    border-radius: 10px; gridline-color: {c['border']}; font-family: {TYPE_CSS}; font-size: 10.5pt; }}
QTableWidget#lessonTable::item {{ padding: 7px 10px; }}
QHeaderView::section {{ background: {c['surface']}; color: {c['heading']}; border: 0; border-bottom: 1px solid {c['border']};
    padding: 8px 10px; font-family: {SERIF}; font-size: 11pt; font-weight: bold; }}
QSlider::groove:horizontal {{ height: 6px; background: {c['border']}; border-radius: 3px; }}
QSlider::sub-page:horizontal {{ background: {c['accent']}; border-radius: 3px; }}
QSlider::handle:horizontal {{ background: {c['accent']}; width: 16px; height: 16px; margin: -6px 0; border-radius: 8px; }}
"""


# --------------------------------------------------------------------------------------- small widgets
def label(html: str, name: str | None = None) -> QLabel:
    lab = QLabel(html)
    lab.setTextFormat(Qt.TextFormat.RichText)
    lab.setWordWrap(True)
    lab.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    lab.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
    if name:
        lab.setObjectName(name)
    return lab


def eq(html: str) -> QLabel:
    lab = label(html, "eq")
    lab.setAlignment(Qt.AlignmentFlag.AlignCenter)
    return lab


def card(name: str = "card", margins=(16, 12, 16, 12)):
    frame = QFrame()
    frame.setObjectName(name)
    lay = QVBoxLayout(frame)
    lay.setContentsMargins(*margins)
    lay.setSpacing(8)
    return frame, lay


def scroll_log(widget: QWidget, height: int = 120) -> QScrollArea:
    """Put a growing message list in a fixed-height area so animations stay still."""
    area = QScrollArea()
    area.setObjectName("messageLog")
    area.setWidgetResizable(True)
    area.setFrameShape(QFrame.Shape.NoFrame)
    area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    area.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
    area.setFixedHeight(height)
    area.setWidget(widget)
    return area


class Ladder(QWidget):
    """Rows of  'plain-words label ........ typewriter value'  (the worked calculation)."""

    def __init__(self, rows: int):
        super().__init__()
        g = QGridLayout(self)
        g.setContentsMargins(0, 0, 0, 0)
        g.setVerticalSpacing(5)
        self.left = [label("") for _ in range(rows)]
        self.right = [label("") for _ in range(rows)]
        for i, (a, b) in enumerate(zip(self.left, self.right)):
            b.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            b.setSizePolicy(QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Minimum)
            g.addWidget(a, i, 0)
            g.addWidget(b, i, 1)
        g.setColumnStretch(0, 1)

    def set_rows(self, rows):
        for a, b, (x, y) in zip(self.left, self.right, rows):
            a.setText(x)
            b.setText(N(y))


class ProbBar(QWidget):
    def __init__(self):
        super().__init__()
        self.value = 0.0
        self.setFixedHeight(14)

    def set_value(self, v: float):
        self.value = max(0.0, min(1.0, v))
        self.update()

    def paintEvent(self, _):
        c = colors()
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        p.setPen(QPen(QColor(c["border"]), 1))
        p.setBrush(QColor(c["surface"]))
        p.drawRoundedRect(r, 6, 6)
        if self.value > 0:
            g = QLinearGradient(r.left(), 0, r.right(), 0)
            g.setColorAt(0, QColor(c["ok"]))
            g.setColorAt(.55, GOLD)
            g.setColorAt(1, QColor(c["error"]))
            w = max(12.0, r.width() * self.value)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(g)
            p.drawRoundedRect(QRectF(r.left(), r.top(), w, r.height()), 6, 6)


class BarChart(QWidget):
    """Histogram of 'messages needed' for repeated runs, with a dashed line at the 50% point."""

    def __init__(self):
        super().__init__()
        self.values: list[int] = []
        self.m50 = 0.0
        self.setMinimumHeight(190)

    def set_data(self, values, m50):
        self.values, self.m50 = list(values), m50
        self.update()

    def paintEvent(self, _):
        if not self.values:
            return
        c = colors()
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        W, H = self.width(), self.height()
        left, right, top, base = 14, W - 14, 26, H - 46
        mx = max(max(self.values), self.m50 * 1.2)
        bins = [0] * 12
        bw = mx / 12
        for v in self.values:
            bins[min(11, int(v / bw))] += 1
        peak = max(bins)
        step = (right - left) / 12
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(c["accent_hover"]))
        for i, b in enumerate(bins):
            h = (base - top) * b / peak
            p.drawRoundedRect(QRectF(left + i * step + 2, base - h, step - 4, h), 3, 3)
        p.setPen(QPen(QColor(c["muted"]), 1))
        p.drawLine(left, base, right, base)
        x = left + (right - left) * self.m50 / mx
        pen = QPen(QColor(c["text"]), 1.6, Qt.PenStyle.DashLine)
        p.setPen(pen)
        p.drawLine(QPointF(x, top - 8), QPointF(x, base))
        p.setFont(typewriter(9))
        p.setPen(QColor(c["text"]))
        txt = f"50% point ≈ {self.m50:.1f}" if self.m50 < 10 else f"50% point ≈ {round(self.m50):,}"
        tx = x + 6 if x < W * .6 else x - 6 - p.fontMetrics().horizontalAdvance(txt)
        p.drawText(QPointF(tx, top), txt)
        p.setPen(QColor(c["muted"]))
        p.drawText(QPointF(left, base + 18), "messages needed before the first collision →")
        p.drawText(QPointF(left, base + 34), "bar height = how many of the runs needed that many")

    def sizeHint(self):
        return QSize(500, 200)


class RingWidget(QWidget):
    """Every possible output is a slot on a ring; every sample is a dot that flies to its slot."""

    def __init__(self, slots: int = 128, center=None, dot_color: str | None = None):
        super().__init__()
        self.slots = slots
        self.center = center or (lambda: ("", ""))
        self.dot_color = dot_color  # None = theme accent
        self.dots: list[dict] = []
        self.pulse: list[int] = []
        self.fade = 0.0
        self.fade_target = 0.0
        self.setMinimumSize(300, 300)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.timer = QTimer(self)
        # About 60 frames per second, and only while the ring is visible (see showEvent and hideEvent).
        self.timer.setInterval(16)
        self.timer.timeout.connect(self._tick)

    def sizeHint(self):
        return QSize(460, 460)

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, w):
        return min(w, 440)

    def showEvent(self, e):
        self.timer.start()
        super().showEvent(e)

    def hideEvent(self, e):
        self.timer.stop()
        super().hideEvent(e)

    # -- API
    def drop(self, slot: int):
        self.dots.append(dict(s=slot, t=time.monotonic(), hit=False))

    def collide(self, *slots: int):
        self.fade_target = 1.0
        self.pulse = list(slots)
        for d in self.dots:
            if d["s"] in slots:
                d["hit"] = True

    def reset(self, slots: int | None = None):
        if slots is not None:
            self.slots = slots
        self.dots, self.pulse, self.fade, self.fade_target = [], [], 0.0, 0.0
        self.update()

    def _tick(self):
        # Ease the collision highlight toward its target a little on every frame.
        self.fade += (self.fade_target - self.fade) * .07
        self.update()

    # -- painting
    def paintEvent(self, _):
        c = colors()
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        side = min(self.width(), self.height())
        cx, cy = self.width() / 2, self.height() / 2
        R = side * .40
        slots, now = self.slots, time.monotonic()
        rd = 2.4 if slots > 2000 else 3.6 if slots > 200 else 5 if slots > 40 else 7
        rd *= max(.8, side / 460)

        def pos(s, r):
            a = (s + .5) / slots * 2 * math.pi - math.pi / 2
            return QPointF(cx + math.cos(a) * r, cy + math.sin(a) * r)

        glow = QRadialGradient(QPointF(cx, cy), R + 30)
        gc = QColor(c["pink"])
        glow.setColorAt(0, gc)
        gc2 = QColor(gc)
        gc2.setAlpha(0)
        glow.setColorAt(1, gc2)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(glow)
        p.drawEllipse(QPointF(cx, cy), R + 30, R + 30)
        ring = QColor(c["muted"])
        ring.setAlpha(150)
        p.setPen(QPen(ring, 2))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawEllipse(QPointF(cx, cy), R, R)
        if slots <= 100:
            tick = QColor(c["muted"])
            tick.setAlpha(90)
            p.setPen(QPen(tick, 1.2))
            for i in range(slots):
                p.drawLine(pos(i, R - 6), pos(i, R + 6))
        base = QColor(self.dot_color or c["accent_hover"])
        for d in self.dots:
            age = min(1.0, (now - d["t"]) / .65)
            ez = 1 - (1 - age) ** 3
            pt = pos(d["s"], R * ez)
            alpha = 1.0 if d["hit"] else 1 - .85 * self.fade
            col = QColor(GOLD if d["hit"] else base)
            if age < 1:
                tr = QColor(col)
                tr.setAlpha(int(70 * alpha))
                p.setPen(QPen(tr, 1.4))
                p.drawLine(QPointF(cx, cy), pt)
            rg = QRadialGradient(pt, rd * (4.5 if d["hit"] else 2.6))
            g1 = QColor(col)
            g1.setAlphaF(.55 * alpha)
            g0 = QColor(col)
            g0.setAlpha(0)
            rg.setColorAt(0, g1)
            rg.setColorAt(1, g0)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(rg)
            p.drawEllipse(pt, rd * (4.5 if d["hit"] else 2.6), rd * (4.5 if d["hit"] else 2.6))
            col.setAlphaF(alpha)
            p.setBrush(col)
            p.drawEllipse(pt, rd * (1.35 if d["hit"] else 1), rd * (1.35 if d["hit"] else 1))
        for s in self.pulse:
            ph = (now * 1.4) % 1
            for i in range(3):
                q = (ph + i / 3) % 1
                pc = QColor(GOLD)
                pc.setAlphaF(1 - q)
                p.setPen(QPen(pc, 2))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawEllipse(pos(s, R), 9 + q * 34, 9 + q * 34)
        big, small = self.center()
        p.setPen(QColor(c["error"] if self.pulse else c["text"]))
        f = typewriter(10)
        f.setPixelSize(int(side * .062))
        p.setFont(f)
        p.drawText(QRectF(0, cy - side * .1, self.width(), side * .12), Qt.AlignmentFlag.AlignCenter, big)
        f2 = typewriter(10)
        f2.setPixelSize(int(side * .028))
        p.setFont(f2)
        p.setPen(QColor(c["muted"]))
        p.drawText(QRectF(0, cy + side * .03, self.width(), side * .06), Qt.AlignmentFlag.AlignCenter, small)


class Bracket(QWidget):
    """An arc joining two stacked rows, with an equals sign: 'these two are the same'."""

    def __init__(self):
        super().__init__()
        self.setFixedWidth(46)

    def paintEvent(self, _):
        c = colors()
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        h = self.height()
        y1, y2 = h * .27, h * .73
        path = QPainterPath(QPointF(2, y1))
        path.cubicTo(QPointF(38, y1), QPointF(38, y2), QPointF(2, y2))
        p.setPen(QPen(QColor(c["accent"]), 2.6))
        p.drawPath(path)
        p.setFont(typewriter(15, True))
        p.setPen(QColor(c["accent"]))
        p.drawText(QRectF(22, y1, 24, y2 - y1), Qt.AlignmentFlag.AlignCenter, "=")


class CollisionCard(QFrame):
    """Two messages whose digests match, joined by a bracket."""

    def __init__(self, a_text: str, b_text: str, digest: str, footer_html: str):
        super().__init__()
        self.setObjectName("hitCard")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 12, 16, 12)
        lay.addWidget(label("<b>Two different messages produced the same digest.</b>"))
        row = QHBoxLayout()
        col = QVBoxLayout()
        for t in (a_text, b_text):
            h = QHBoxLayout()
            m = label(t)
            m.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
            ch = QLabel(digest)
            ch.setObjectName("chip")
            h.addWidget(m, 1)
            h.addWidget(ch)
            col.addLayout(h)
        row.addLayout(col, 1)
        row.addWidget(Bracket())
        lay.addLayout(row)
        lay.addWidget(label(footer_html))


class AskRow(QWidget):
    """'Your turn': type the answer, Check it, or ask to be shown it."""

    done = Signal()

    def __init__(self, prompt_html: str, answer: int, answer_name: str = "answer"):
        super().__init__()
        self.answer = answer
        self.answer_name = answer_name
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 4, 0, 4)
        v.addWidget(label(prompt_html))
        v.addWidget(label(f"Enter the final value of <b>{answer_name}</b> as one whole number.", "dim"))
        h = QHBoxLayout()
        self.edit = QLineEdit()
        self.edit.setFixedWidth(110)
        self.edit.setPlaceholderText("your answer")
        chk, show = QPushButton("Check"), QPushButton("Show me")
        chk.setProperty("primary", True)
        self.msg = QLabel("")
        for w in (self.edit, chk, show, self.msg):
            h.addWidget(w)
        h.addStretch(1)
        v.addLayout(h)
        chk.clicked.connect(self._check)
        show.clicked.connect(self._reveal)
        self.edit.returnPressed.connect(self._check)
        self._btns = (chk, show)

    def _finish(self, revealed: bool = False):
        self.edit.setText(str(self.answer))
        self.edit.setEnabled(False)
        for b in self._btns:
            b.setEnabled(False)
        self.msg.setObjectName("okmsg")
        prefix = "Answer" if revealed else "Correct"
        self.msg.setText(f"{prefix}: {self.answer_name} = {self.answer} ✓")
        self.msg.style().unpolish(self.msg)
        self.msg.style().polish(self.msg)
        self.done.emit()

    def _check(self):
        try:
            ok = int(self.edit.text().strip()) == self.answer
        except ValueError:
            ok = False
        if ok:
            self._finish()
        else:
            self.msg.setObjectName("badmsg")
            self.msg.setText("not quite, try again")
            self.msg.style().unpolish(self.msg)
            self.msg.style().polish(self.msg)

    def _reveal(self):
        self._finish(revealed=True)


class _ThemeWatcher(QObject):
    """Calls callback when the app's light/dark theme changes.

    It is parented to the page, so Qt removes the application-wide event filter automatically when the
    page is destroyed (no dangling filter, no work at interpreter shutdown).
    """

    def __init__(self, parent: QObject, callback):
        super().__init__(parent)
        self._callback = callback
        QApplication.instance().installEventFilter(self)

    def eventFilter(self, obj, event):
        try:
            # A theme switch shows up as a change to the dynamic "theme" property, so that is the only event handled.
            # RuntimeError is ignored because the page may already be deleted while Qt still delivers events.
            if event.type() == QEvent.Type.DynamicPropertyChange and event.propertyName() == b"theme":
                self._callback()
        except RuntimeError:
            pass
        return False


class LessonPage(QWidget):
    """Scrollable, centred column of numbered sections, themed from the app palette."""

    def __init__(self, title: str, lede: str):
        super().__init__()
        self.setObjectName("lessonRoot")
        self.scroll = QScrollArea(self)
        self.scroll.setObjectName("lessonScroll")
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        wrapper = QWidget()
        wrapper.setObjectName("lessonCol")
        outer = QHBoxLayout(wrapper)
        outer.setContentsMargins(24, 20, 24, 48)
        inner = QWidget()
        inner.setMaximumWidth(860)
        self.body = QVBoxLayout(inner)
        self.body.setContentsMargins(0, 0, 0, 0)
        self.body.setSpacing(26)
        outer.addStretch(1)
        # Keep the lesson column at its natural content height. Without top alignment,
        # Qt stretches every numbered section to share the full scroll-widget height.
        outer.addWidget(inner, 100, Qt.AlignmentFlag.AlignTop)
        outer.addStretch(1)
        self.scroll.setWidget(wrapper)
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.addWidget(self.scroll)
        head = QVBoxLayout()
        head.addWidget(label(title, "lh1"))
        head.addWidget(label(lede, "lede"))
        self.body.addLayout(head)
        self.restyle()
        self._theme_watcher = _ThemeWatcher(self, self.restyle)

    def restyle(self):
        self.setStyleSheet(lesson_qss(colors()))
        for w in self.findChildren(QWidget):
            w.update()

    def section(self, num: str | int, title: str) -> QVBoxLayout:
        box = QWidget()
        h = QHBoxLayout(box)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(14)
        badge = QLabel(str(num))
        badge.setObjectName("badge")
        badge.setFixedSize(34, 34)
        badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        h.addWidget(badge, 0, Qt.AlignmentFlag.AlignTop)
        body = QVBoxLayout()
        body.setSpacing(8)
        body.addWidget(label(title, "lh2"))
        h.addLayout(body, 1)
        self.body.addWidget(box)
        return body

    def ensure_visible(self, w: QWidget):
        # The page may close during the short delay, especially in fast GUI tests.
        # Qt has already deleted the scroll area in that case, so there is nothing to reveal.
        def reveal() -> None:
            try:
                self.scroll.ensureWidgetVisible(w, 20, 60)
            except RuntimeError:
                return

        QTimer.singleShot(60, reveal)
