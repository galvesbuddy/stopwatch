"""Clock face and controls used at both sizes."""

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QPainterPath, QPolygonF, QColor, QFont, QFontMetricsF, QIcon, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QHBoxLayout, QPushButton, QSizePolicy, QWidget

from core.stopwatch import format_time


def font(size, family="Segoe UI"):
    f = QFont(family)
    f.setPixelSize(size)
    return f


def app_icon():
    icon = QIcon()
    for size in (16, 24, 32, 48, 64, 128, 256):
        image = QPixmap(size, size)
        image.fill(Qt.transparent)
        p = QPainter(image)
        p.setRenderHint(QPainter.Antialiasing)
        p.scale(size / 64, size / 64)
        p.setPen(QPen(QColor("#aeb9c5"), 5, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(32, 5, 32, 13)
        p.drawLine(26, 4, 38, 4)
        p.drawLine(49, 17, 53, 13)
        p.setBrush(QColor("#242831"))
        p.setPen(QPen(QColor("#eef2f6"), 4))
        p.drawEllipse(QPointF(32, 36), 24, 24)
        p.setPen(QPen(QColor("#67cef7"), 4, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(32, 36, 32, 20)
        p.drawLine(32, 36, 43, 42)
        p.end()
        icon.addPixmap(image)
    return icon


def button(text, tip, slot, size=32, *, symbol=True):
    b = QPushButton(text)
    b.setAccessibleName(tip)
    b.setToolTip(tip)
    b.clicked.connect(slot)
    b.setFixedHeight(size)
    b.setFocusPolicy(Qt.TabFocus)
    if symbol:
        b.setFixedWidth(size)
        b.setFont(font(14, "Segoe MDL2 Assets"))
    else:
        b.setStyleSheet('padding: 0 10px;')
    return b


class Face(QWidget):
    """Paint fixed-width digit slots. Only repaint changed portions of the clock."""

    def __init__(self, compact):
        super().__init__()
        self.compact = compact
        self.digits = 29 if compact else 100
        self.value = ""
        self.active = False
        self.setFixedHeight(58 if compact else 134)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setAccessibleName("Elapsed time")
        self._fraction = None

        if not compact:
            self.adjust = QPushButton(self)
            self.adjust.setToolTip("Adjust time")
            self.adjust.setAccessibleName("Adjust time")
            self.adjust.setCursor(Qt.PointingHandCursor)
            self.adjust.setFocusPolicy(Qt.TabFocus)
            self.adjust.setStyleSheet("""
                QPushButton:hover { background: rgba(255,255,255,14); border-radius: 8px; }
                QPushButton:pressed { background: rgba(255,255,255,23); }
            """)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if not self.compact:
            width = min(self.width(), round(self.digits * 5.1))
            self.adjust.setGeometry((self.width() - width) // 2, 0, width, self.digits + 3)

    def set_digits(self, digits, height):
        if self.digits != digits or self.height() != height:
            self.digits = digits
            self._fraction = None
            self.setFixedHeight(height)
            self.update()

    def display(self, watch, now):
        value = format_time(watch.elapsed(now))
        if value == self.value and self.active == watch.running:
            return
        partial = (watch.running == self.active and value[:-2] == self.value[:-2]
                   and self._fraction is not None)
        self.active, self.value = watch.running, value
        if partial:
            self.update(self._fraction)
        else:
            self.update()

    def paintEvent(self, event):
        if not self.value:
            return
        p = QPainter(self)
        p.setPen(QColor("#ffffff" if self.active else "#cccccc"))
        large, small = self.value.split(".")
        base = self.digits
        big, little = font(base), font(round(base * .72))
        metrics, frac = QFontMetricsF(big), QFontMetricsF(little)
        total = metrics.horizontalAdvance(large + ".") + frac.horizontalAdvance(small)
        scale = min(1., (self.width() - 8) / total)
        p.translate(self.width() / 2, 0)
        p.scale(scale, scale)
        baseline = base if self.compact else round(base * .94)
        x = -total / 2
        p.setFont(big)
        p.drawText(QPointF(x, baseline), large + ".")
        fraction_x = x + metrics.horizontalAdvance(large + ".")
        p.setFont(little)
        p.drawText(QPointF(fraction_x, baseline), small)
        self._fraction = p.transform().mapRect(
            QRectF(fraction_x - 3, 0, frac.horizontalAdvance(small) + 8, baseline + 5)
        ).toAlignedRect()
        p.setFont(font(round(13 + (base - 29) / 10) if self.compact else max(13, base // 5)))
        for part, unit in zip(large.split(":"), ("hr", "min", "sec")):
            length = metrics.horizontalAdvance(part)
            y = base + 2 if self.compact else round(base * 1.05)
            p.drawText(QRectF(x, y, length, 27 if self.compact else max(19, round(base * .30))),
                       Qt.AlignCenter, unit)
            x += length + metrics.horizontalAdvance(":")
        p.end()


class CircleButton(QPushButton):
    """Paint the glyph independently of the button's hover/pressed background."""

    def __init__(self, name, size, slot):
        super().__init__()
        self.setFixedSize(size, size)
        self.set_action(name)
        self.clicked.connect(slot)

    def set_action(self, name):
        self.setAccessibleName(name)
        self.setToolTip(name)
        self.update()

    def paintEvent(self, event):
        super().paintEvent(event)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.translate(self.width() / 2, self.height() / 2)
        scale = self.width() / 64
        p.scale(scale, scale)
        p.setPen(Qt.NoPen)
        name = self.accessibleName()
        p.setBrush(Qt.black)
        if name == "Start":
            path = QPainterPath()
            path.moveTo(-9, -8)
            path.quadTo(-9, -12, -5, -10)
            path.lineTo(10, -2)
            path.quadTo(13, 0, 10, 2)
            path.lineTo(-5, 10)
            path.quadTo(-9, 12, -9, 8)
            path.closeSubpath()
            p.drawPath(path)
        elif name == "Pause":
            for x in (-10.5, 2.5):
                p.drawRoundedRect(QRectF(x, -10.5, 8, 21), 2, 2)
        elif name == "Lap":
            p.setBrush(QColor("#ffffff" if self.isEnabled() else "#777777"))
            p.drawPolygon(QPolygonF([QPointF(x, y) for x, y in (
                (-9, 12), (-9, -11), (11, -11), (6, -3), (11, 4), (-7, 4), (-7, 12)
            )]))
        elif name == "Adjust time":
            p.rotate(45)
            p.setPen(QPen(Qt.white, 2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.setBrush(Qt.NoBrush)
            p.drawPolygon(QPolygonF([QPointF(x, y) for x, y in (
                (-4, -13), (4, -13), (4, 8), (0, 14), (-4, 8)
            )]))
            p.drawLine(-4, -8, 4, -8)
        elif name == "Reset":
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(Qt.white, 1.7, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            path = QPainterPath()
            path.moveTo(-6, -12)
            path.lineTo(-11, -7)
            path.lineTo(-6, -2)
            path.moveTo(-11, -7)
            path.lineTo(1, -7)
            path.arcTo(QRectF(-8, -7, 18, 18), 90, -263)
            p.drawPath(path)
        p.end()


class Controls(QWidget):
    def __init__(self, watch, compact, host):
        super().__init__()
        self.watch = watch
        size = 36 if compact else 64
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12 if compact else 24)
        layout.setAlignment(Qt.AlignCenter)
        self.play = CircleButton("Start", size, lambda: host.toggle(watch))
        self.lap = CircleButton("Lap", size, lambda: host.lap(watch))
        self.reset = CircleButton("Reset", size, lambda: host.reset(watch))
        self.buttons = [self.play, self.lap, self.reset]
        if compact:
            self.adjust = CircleButton("Adjust time", size, lambda: host.adjust(watch))
            self.buttons.append(self.adjust)
        for b in self.buttons:
            b.setObjectName("circle")
            b.setProperty("primary", b is self.play)
            b.setStyleSheet(f"QPushButton#circle {{ border-radius: {size // 2}px; }}")
            layout.addWidget(b)
        self.sync()

    def set_diameter(self, size, spacing=None):
        self.layout().setSpacing(round(size / 3) if spacing is None else spacing)
        if self.play.width() == size:
            return
        for b in self.buttons:
            b.setFixedSize(size, size)
            b.setStyleSheet(f"QPushButton#circle {{ border-radius: {size // 2}px; }}")

    def sync(self):
        running = self.watch.running
        self.play.set_action("Pause" if running else "Start")
        self.lap.setEnabled(running)


STYLE = """
QWidget {color: #fff;}
QWidget#main, QWidget#card, QDialog {background: #272727;}
QWidget#compact {background: #202020; border: 1px solid #414141;}
QScrollArea, QScrollArea > QWidget > QWidget, QTableWidget {
    background: transparent; border: none;
}
QPushButton {background: transparent; border: 1px solid transparent; border-radius: 4px;}
QPushButton:hover {background: #383838;}
QPushButton:pressed {background: #303030; color: #bbb;}
QPushButton:focus {border-color: #aaa;}
QCheckBox#selectionRow {
    background: #303030; border: 1px solid #373737; border-radius: 5px; padding-left: 17px;
}
QCheckBox#selectionRow::indicator {width: 18px; height: 18px;}
QCheckBox#selectionRow:hover {background: #383838;}
QCheckBox#selectionRow:checked {background: #414141; border-color: #808080;}
QCheckBox#selectionRow:checked:hover {background: #494949;}
QCheckBox#selectionRow:focus {border-color: #ccc;}
QPushButton#deleteSelected:disabled {color: #818181;}
QPushButton#deleteSelected:enabled {background: #414141;}
QPushButton#deleteSelected:hover:enabled {background: #c42b1c;}
QPushButton#caption, QPushButton#captionClose {border:none; border-radius:0; color:white;}
QPushButton#caption:hover {background:#3a3a3a;}
QPushButton#caption:pressed {background:#484848;}
QPushButton#captionClose:hover {background:#c42b1c;}
QPushButton#captionClose:pressed {background:#a52316;}
QPushButton#close:hover {background:#c42b1c; border-radius:0;}
QPushButton#circle {border: 2px solid #414141; background: #343434;}
QPushButton#circle:hover {background: #474747;}
QPushButton#circle:pressed {background: #2c2c2c;}
QPushButton#circle:disabled {color:#818181; background: #303030; border-color:#383838;}
QPushButton#circle[primary="true"] {background:#858383; border:none; color:#000;}
QPushButton#circle[primary="true"]:hover {background:#9b9999;}
QPushButton#circle[primary="true"]:pressed {background:#777575;}
QPushButton#circle:focus {border: 1px solid #aaa;}
QWidget#compact QPushButton#circle[primary="false"] {border-width:1px; background:#2d2d2d;}
QWidget#compact QPushButton#circle[primary="false"]:hover {background:#414141;}
QMenu, QToolTip {background:#2c2c2c; color:white; border:1px solid #454545; padding:4px;}
QMenu::item {padding:7px 28px; border-radius:4px;}
QMenu::item:selected {background:#414141;}
QMenu::separator {height:1px; background:#484848; margin:4px;}
QHeaderView::section {background:#272727; border:0; border-bottom:1px solid #444;
    font-weight:600; padding:7px 0px; text-align:left;}
QWidget#compact QHeaderView::section {background:#202020;}
QScrollBar:vertical {width:8px; background:transparent; margin:0;}
QScrollBar::handle:vertical {min-height:30px; margin:0 2px; background:#888; border-radius:2px;}
QScrollBar::handle:vertical:hover {margin:0 1px; background:#aaa; border-radius:3px;}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {height:0;}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {background:transparent;}
QFrame#divider {background:#383838; border:none;}
QDialog QPushButton {background:#414141; min-width:72px; padding:7px;}
QDialog QPushButton:hover {background:#505050;}
QDialog QPushButton:default {background:#ccc; color:#181818;}
QLineEdit, QSpinBox, QComboBox {border:1px solid #575757; border-radius:4px;
    background:#353535; padding:6px; selection-background-color:#555;}
QLineEdit:focus, QSpinBox:focus {border-bottom:2px solid #ccc;}
"""
