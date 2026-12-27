"""Live time corrections with a four-column duration picker."""

from time import perf_counter_ns

from PySide6.QtCore import QPointF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import (
    QAbstractSpinBox, QComboBox, QDialog, QFrame, QGridLayout, QHBoxLayout,
    QLabel, QLineEdit, QMessageBox, QPushButton, QSpinBox, QToolButton, QVBoxLayout,
)

from core.stopwatch import CENTISECOND, SECOND, format_time
from ui.widgets import font


def chevron(widget, x, y, up=False):
    """Draw the same light stroke on the picker and mode selector."""
    p = QPainter(widget)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(QPen(QColor("#ededed"), 1.5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    dy = 2.5 if up else -2.5
    p.drawPolyline(QPolygonF([QPointF(x - 5, y + dy), QPointF(x, y - dy),
                              QPointF(x + 5, y + dy)]))
    p.end()


class ModeSelector(QComboBox):
    def showPopup(self):
        view = self.view()
        view.ensurePolished()
        rows = sum(view.sizeHintForRow(i) for i in range(self.count()))
        margins = view.contentsMargins()
        view.setFixedHeight(rows + margins.top() + margins.bottom())
        super().showPopup()

    def paintEvent(self, event):
        super().paintEvent(event)
        chevron(self, self.width() - 19, self.height() / 2)


class NumberEdit(QLineEdit):
    def mouseReleaseEvent(self, event):
        super().mouseReleaseEvent(event)
        if event.button() == Qt.LeftButton and not self.hasSelectedText():
            self.selectAll()


class TimeField(QSpinBox):
    def __init__(self, name, limit):
        super().__init__()
        self.setLineEdit(NumberEdit())
        self.setButtonSymbols(QAbstractSpinBox.NoButtons)
        self.setGroupSeparatorShown(False)
        self.setAlignment(Qt.AlignCenter)
        self.setAccessibleName(name)
        self.setRange(0, limit)
        self.setFixedSize(78, 48)
        self.lineEdit().setFont(font(28))
        self.setValue(0)

    def textFromValue(self, value):
        return f"{value:02d}"

    def fixup(self, text):
        return super().fixup(text) if text.strip() else "00"

    def commit_blank(self):
        if not self.lineEdit().text().strip():
            self.setValue(0)

    def focusOutEvent(self, event):
        self.commit_blank()
        super().focusOutEvent(event)

    def stepBy(self, steps):
        self.commit_blank()
        super().stepBy(steps)


class StepButton(QToolButton):
    def __init__(self, field, up):
        super().__init__()
        self.field = field
        self.up = up
        self.setFixedSize(60, 30)
        self.setAutoRepeat(True)
        self.setAutoRepeatDelay(400)
        self.setAutoRepeatInterval(85)
        self.setFocusPolicy(Qt.ClickFocus)
        self.setAccessibleName(("Increase " if up else "Decrease ") + field.accessibleName())
        self.clicked.connect(field.stepUp if up else field.stepDown)

    def paintEvent(self, event):
        super().paintEvent(event)
        chevron(self, self.width() / 2, self.height() / 2, self.up)

    def wheelEvent(self, event):
        self.field.wheelEvent(event)


class AdjustDialog(QDialog):
    applied = Signal()

    def __init__(self, watch, parent):
        super().__init__(parent)
        self.watch = watch
        self.setWindowTitle("Adjust time")
        self.setObjectName("adjust")
        self.setStyleSheet(PICKER_STYLE)
        self.setFixedWidth(428)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 22)
        layout.setSpacing(0)
        name = QLabel()
        name.setTextFormat(Qt.PlainText)
        name.setText(name.fontMetrics().elidedText(watch.title, Qt.ElideRight, 375))
        name.setToolTip(watch.title)
        layout.addWidget(name, alignment=Qt.AlignCenter)
        layout.addSpacing(4)
        self.current = QLabel()
        self.current.setFont(font(36))
        layout.addWidget(self.current, alignment=Qt.AlignCenter)
        layout.addSpacing(18)
        self.mode = ModeSelector()
        self.mode.setAccessibleName("Adjustment mode")
        self.mode.addItems(["Subtract", "Add", "Set time"])
        self.mode.setFixedHeight(38)
        layout.addWidget(self.mode)
        layout.addSpacing(16)

        picker = QGridLayout()
        picker.setHorizontalSpacing(0)
        picker.setVerticalSpacing(2)
        layout.addLayout(picker)
        self.fields = []
        for i, (unit, limit) in enumerate((
                ("Hours", 9999), ("Minutes", 59), ("Seconds", 59), ("Hundredths", 99))):
            field = TimeField(unit, limit)
            self.fields.append(field)
            col = i * 2
            picker.setColumnStretch(col, 1)
            for row, widget in enumerate((StepButton(field, True), field, StepButton(field, False))):
                picker.addWidget(widget, row, col, Qt.AlignCenter)
            label = QLabel(unit)
            label.setObjectName("unit")
            picker.addWidget(label, 3, col, Qt.AlignCenter)
            if i < 3:
                separator = QLabel(":" if i < 2 else ".")
                separator.setFont(font(24))
                picker.addWidget(separator, 1, col + 1, Qt.AlignCenter)
        layout.addSpacing(21)
        line = QFrame()
        line.setObjectName("divider")
        line.setFixedHeight(1)
        layout.addWidget(line)
        layout.addSpacing(14)
        preview = QHBoxLayout()
        self.result_label = QLabel("New time")
        self.result = QLabel()
        self.result.setFont(font(17))
        preview.addWidget(self.result_label)
        preview.addStretch()
        preview.addWidget(self.result)
        layout.addLayout(preview)
        layout.addSpacing(18)
        actions = QHBoxLayout()
        actions.setSpacing(10)
        self.ok = QPushButton("Apply")
        self.ok.setDefault(True)
        self.close_button = QPushButton("Close")
        self.close_button.setAutoDefault(False)
        for b in (self.ok, self.close_button):
            b.setFixedHeight(37)
            actions.addWidget(b, 1)
        layout.addLayout(actions)
        self.ok.clicked.connect(self.apply)
        self.close_button.clicked.connect(self.reject)
        self.feedback = QTimer(self)
        self.feedback.setSingleShot(True)
        self.feedback.timeout.connect(self.clear_feedback)
        self.mode.currentIndexChanged.connect(self.edited)
        for field in self.fields:
            field.valueChanged.connect(self.edited)
            field.lineEdit().textEdited.connect(self.edited)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.preview)
        if watch.running:
            self.timer.start(33)
        self.preview()

    def mousePressEvent(self, event):
        # A click on the labels or blank space also commits a cleared field.
        self.setFocus()
        super().mousePressEvent(event)

    def clear_feedback(self):
        self.feedback.stop()
        self.ok.setText("Apply")

    def edited(self):
        self.clear_feedback()
        self.preview()

    def target(self, current):
        h, m, s, cs = (f.value() if f.lineEdit().text().strip() else 0 for f in self.fields)
        delta = (3600 * h + 60 * m + s) * SECOND + cs * CENTISECOND
        return (current - delta, current + delta, delta)[self.mode.currentIndex()]

    def preview(self):
        current = self.watch.elapsed(perf_counter_ns())
        target = self.target(current)
        self.current.setText(format_time(current))
        self.ok.setEnabled(target >= 0)
        self.result_label.setText("New time" if target >= 0 else "Cannot subtract more than elapsed time.")
        self.result.setText(format_time(target) if target >= 0 else "")

    def apply(self):
        for field in self.fields:
            field.commit_blank()
        now = perf_counter_ns()
        target = self.target(self.watch.elapsed(now))
        if target < 0:
            return
        count = sum(lap > target for lap in self.watch.laps)
        if count:
            answer = QMessageBox.question(
                self, "Remove later laps?",
                f"{count} completed lap(s) end after {format_time(target)}. "
                "Remove those laps and adjust the time?",
                QMessageBox.Yes | QMessageBox.Cancel, QMessageBox.Cancel)
            if answer != QMessageBox.Yes:
                return
        # Keep counting time spent confirming a running watch.
        self.watch.adjust(target, now, remove_later=bool(count))
        self.applied.emit()
        self.preview()
        self.ok.setText("✓  Applied")
        self.feedback.start(1000)


PICKER_STYLE = """
QLabel#unit {color:#c9c9c9; font-size:13px; padding-top:4px;}
QSpinBox {background:transparent; border:1px solid transparent; padding:0;}
QSpinBox:hover {background:#323232;}
QSpinBox:focus {background:#202020; border-bottom:2px solid #ccc;}
QSpinBox QLineEdit {background:transparent; border:none; padding:0; font-size:28px;
    selection-background-color:#575757;}
QToolButton {background:transparent; border:0; border-radius:4px;}
QToolButton:hover {background:#404040;}
QToolButton:pressed {background:#333;}
QComboBox {combobox-popup:0; background:#363636; padding:0 34px 0 12px; border:1px solid #494949;
    border-radius:5px;}
QComboBox:hover {background:#3e3e3e;}
QComboBox::drop-down {width:32px; background:transparent; border:0;}
QComboBox::down-arrow {image:none; width:0; height:0;}
QComboBox QAbstractItemView {background:#303030; border:1px solid #505050;
    outline:0; padding:4px; selection-background-color:#484848;}
QComboBox QAbstractItemView::item {height:30px; padding-left:8px;}
QPushButton:default:hover {background:#e0e0e0;}
QPushButton:default:pressed {background:#ababab;}
QPushButton:disabled {background:#383838; color:#989898;}
"""
