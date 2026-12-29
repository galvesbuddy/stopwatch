"""Windows stopwatch. All application state lives in this process."""

import sys
from time import perf_counter_ns

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication, QDialog, QInputDialog, QLineEdit, QMessageBox

from core.stopwatch import Stopwatch
from ui.adjust import AdjustDialog
from ui.views import MainWindow, CompactWindow
from ui.widgets import STYLE, app_icon, font


def configure(app):
    app.styleHints().setColorScheme(Qt.ColorScheme.Dark)
    app.setStyle("Fusion")
    app.setApplicationName("Stopwatch")
    app.setFont(font(14))
    app.setWindowIcon(app_icon())
    palette = app.palette()
    for role, color in (
        (QPalette.Window, "#272727"), (QPalette.WindowText, "#ffffff"),
        (QPalette.Base, "#242424"), (QPalette.Text, "#ffffff"),
        (QPalette.Button, "#343434"), (QPalette.ButtonText, "#ffffff"),
        (QPalette.Highlight, "#555555"), (QPalette.HighlightedText, "#ffffff"),
    ):
        palette.setColor(role, QColor(color))
    app.setPalette(palette)
    app.setStyleSheet(STYLE)
    app.setQuitOnLastWindowClosed(False)


class Session:
    def __init__(self):
        self.watches = [Stopwatch("Stopwatch 1")]
        self.focused = None
        self.folded = set()
        self.timer = QTimer()
        self.timer.setTimerType(Qt.PreciseTimer)
        self.timer.setInterval(16)
        self.timer.timeout.connect(self.refresh)
        self.main = MainWindow(self)
        self.mini = CompactWindow(self)
        self.view = self.main
        self.main.visibility_changed.connect(self.sync)
        self.main.rebuild()
        self.main.show()
        self.sync()

    def refresh(self, *, include_paused=False):
        now = perf_counter_ns()
        display = self.main.selection or self.view
        for watch, row in display.cards.items():
            if include_paused or watch.running:
                row.face.display(watch, now)

    def sync(self):
        if not self.main.selection:
            for row in self.view.cards.values():
                row.controls.sync()
        self.refresh(include_paused=True)
        if self.view.isMinimized() or not any(w.running for w in self.view.cards):
            self.timer.stop()
        elif not self.timer.isActive():
            self.timer.start()

    def toggle(self, watch):
        watch.toggle(perf_counter_ns())
        self.sync()

    def reset(self, watch):
        watch.reset()
        self.view.cards[watch].refresh_laps()
        self.sync()

    def lap(self, watch):
        watch.lap(perf_counter_ns())
        self.view.cards[watch].refresh_laps()

    def focus(self, watch):
        self.focused = None if watch is self.focused else watch
        self.main.rebuild()
        self.sync()

    def title_prompt(self, title, initial):
        dialog = QInputDialog(self.main)
        dialog.setWindowTitle(title)
        dialog.setLabelText("Stopwatch title")
        dialog.setTextValue(initial)
        dialog.setMinimumWidth(330)
        field = dialog.findChild(QLineEdit)
        field.setMaxLength(48)
        field.selectAll()
        try:
            if dialog.exec() == QDialog.Accepted:
                return dialog.textValue().strip()
        finally:
            dialog.deleteLater()

    def add(self):
        n = len(self.watches) + 1
        while any(w.title == f"Stopwatch {n}" for w in self.watches):
            n += 1
        name = self.title_prompt("New stopwatch", f"Stopwatch {n}")
        if name:
            self.watches.append(Stopwatch(name))
            self.focus(None)
            QTimer.singleShot(0, self.scroll_to_last)

    def scroll_to_last(self):
        bar = self.main.area.verticalScrollBar()
        bar.setValue(bar.maximum())

    def rename(self, watch):
        title = self.title_prompt("Rename stopwatch", watch.title)
        if title:
            watch.title = title
            self.main.cards[watch].title.setText(title.replace("&", "&&"))

    def delete(self, watch):
        self.delete_many({watch})

    def delete_many(self, selected):
        if not selected:
            return
        count = len(selected)
        running = sum(w.running for w in selected)
        title = "Delete stopwatch?" if count == 1 else "Delete stopwatches?"
        message = ("Delete this stopwatch and its laps?" if count == 1 else
                   f"Delete {count} stopwatches and all their laps?")
        if running:
            message += ("\n\n1 stopwatch is still running." if running == 1 else
                        f"\n\n{running} stopwatches are still running.")
        if QMessageBox.question(self.main, title, message, QMessageBox.Yes | QMessageBox.Cancel,
                                QMessageBox.Cancel) != QMessageBox.Yes:
            return
        self.folded.difference_update(selected)
        self.watches[:] = [w for w in self.watches if w not in selected]
        if not self.watches:
            self.watches.append(Stopwatch("Stopwatch 1"))
        if not any(w.pinned for w in self.watches):
            self.watches[0].pinned = True
        self.focus(None)

    def adjust(self, watch):
        def refresh_adjustment():
            self.view.cards[watch].refresh_laps()
            self.sync()

        dialog = AdjustDialog(watch, self.view)
        if self.view is self.mini:
            dialog.setWindowFlag(Qt.WindowStaysOnTopHint)
            dialog.adjustSize()
            screen = self.mini.screen().availableGeometry()
            bounds = self.mini.frameGeometry()
            x = bounds.right() + 12
            if x + dialog.width() > screen.right():
                x = bounds.left() - dialog.width() - 12
            y = min(bounds.top(), screen.bottom() - dialog.height() - 36)
            dialog.move(max(screen.left(), x), max(screen.top(), y))
        dialog.applied.connect(refresh_adjustment)
        dialog.exec()
        dialog.deleteLater()

    def pin(self, watch, selected):
        if selected or any(w.pinned and w is not watch for w in self.watches):
            watch.pinned = selected
            if self.view is self.mini:
                self.mini.rebuild()
                self.sync()

    def pin_all(self):
        for watch in self.watches:
            watch.pinned = True
        self.mini.rebuild()
        self.sync()

    def compact_only(self, watch):
        for item in self.watches:
            item.pinned = item is watch
        self.show_compact()

    def show_compact(self):
        self.mini.rebuild()
        self.view = self.mini
        self.mini.show()
        self.main.hide()
        self.mini.activateWindow()
        self.sync()

    def show_main(self):
        self.mini.position = self.mini.pos()
        self.view = self.main
        self.main.show()
        self.mini.hide()
        self.main.activateWindow()
        for card in self.main.cards.values():
            card.refresh_laps()
        self.sync()


if __name__ == "__main__":
    app = QApplication(sys.argv)
    configure(app)
    session = Session()
    sys.exit(app.exec())
