from functools import lru_cache

from PySide6.QtCore import QEvent, QPoint, Qt, Signal
from PySide6.QtGui import QFont, QGuiApplication, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QCheckBox, QFrame, QHBoxLayout, QHeaderView, QLabel,
    QMenu, QScrollArea, QSizePolicy, QStyledItemDelegate, QTableWidget, QTableWidgetItem,
    QVBoxLayout, QWidget,
)

from ui.frame import FramedWindow, TitleBar
from ui.motion import SmoothBar
from ui.widgets import Controls, Face, button, font


def divider():
    line = QFrame()
    line.setObjectName("divider")
    line.setFixedHeight(1)
    return line


def scroll_area():
    area = QScrollArea()
    area.setVerticalScrollBar(SmoothBar())
    area.setWidgetResizable(True)
    area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    area.setFrameShape(QFrame.NoFrame)
    area.viewport().setAutoFillBackground(False)
    return area


class PageEdgeBar(SmoothBar):
    """Keep the single-watch scrollbar at the window edge beside the lap rows."""

    def __init__(self, area, contents, table):
        super().__init__()
        self.setParent(contents)
        self.table = table
        table.refreshed.connect(self.motion.stop)
        self.page = area.viewport()
        self.rows = table.viewport()
        self.rows.destroyed.connect(self.detach)
        inner = table.verticalScrollBar()
        inner.rangeChanged.connect(self.sync_geometry)
        inner.valueChanged.connect(self.setValue)
        self.valueChanged.connect(inner.setValue)
        for widget in (contents, table, self.rows, self.page):
            widget.installEventFilter(self)
        self.sync_geometry()

    def detach(self):
        # The table's viewport can be destroyed before this sibling scrollbar.
        self.rows = None
        self.hide()

    def sync_geometry(self):
        if self.rows is None or not self.table.isVisible():
            self.hide()
            return
        inner = self.table.verticalScrollBar()
        self.setRange(inner.minimum(), inner.maximum())
        self.setPageStep(inner.pageStep())
        self.setValue(inner.value())
        top = self.rows.mapTo(self.parentWidget(), QPoint()).y()
        width = self.sizeHint().width()
        self.setGeometry(self.parentWidget().width() - width, top, width, self.rows.height())
        self.setVisible(self.maximum() > 0)

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Wheel and obj is self.page and self.isVisible():
            self.wheelEvent(event)
            return True
        if obj is not self.page:
            if event.type() == QEvent.Hide:
                self.hide()
            elif event.type() in (QEvent.Show, QEvent.Move, QEvent.Resize):
                self.sync_geometry()
        return super().eventFilter(obj, event)


class LapNumberDelegate(QStyledItemDelegate):
    """Draw neutral gray edges even when Windows uses subpixel text rendering."""

    @staticmethod
    @lru_cache(maxsize=256)
    def outline(text, face):
        path = QPainterPath()
        path.addText(0, 0, face, text)
        return path

    def paint(self, painter, option, index):
        text = index.data()
        if not text:
            return
        rect = option.rect.adjusted(3, 0, -3, 0)
        metrics = option.fontMetrics
        text = metrics.elidedText(text, option.textElideMode, rect.width())
        baseline = rect.y() + (rect.height() + metrics.ascent() - metrics.descent()) // 2
        color = option.palette.text().color()
        painter.save()
        try:
            painter.setClipRect(rect, Qt.IntersectClip)
            painter.translate(rect.x(), baseline)
            painter.setRenderHint(QPainter.Antialiasing)
            painter.setBrush(color)
            # Segoe UI Medium resolves to Regular here. Add a fractional stroke
            # while preserving the font's original spacing and column widths.
            painter.setPen(QPen(color, 0.18, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            # The view owns option.font only for this paint call. Cache a copy.
            painter.drawPath(self.outline(text, QFont(option.font)))
        finally:
            painter.restore()


class LapTable(QTableWidget):
    refreshed = Signal()

    def __init__(self, *, pinned=False, compact=False):
        super().__init__(0, 4)
        self.pinned = pinned
        self.compact = compact
        self.setVerticalScrollBar(SmoothBar())
        self.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        if pinned:
            self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.verticalHeader().hide()
        self.verticalHeader().setDefaultSectionSize(43)
        self.setHorizontalHeaderLabels(["Laps", "", "Time", "Total"])
        header = self.horizontalHeader()
        header.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        header.setSectionsClickable(False)
        header.setSectionResizeMode(QHeaderView.Fixed)
        header.setStretchLastSection(True)
        self.setShowGrid(False)
        self.setFocusPolicy(Qt.NoFocus)
        self.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.setSelectionMode(QAbstractItemView.NoSelection)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setFont(font(14))
        numbers = LapNumberDelegate(self)
        for column in (0, 2, 3):
            self.setItemDelegateForColumn(column, numbers)
        if pinned:
            self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Ignored)

        # Keep the entire scrollbar track alongside the rows, below the header.
        if not pinned:
            self.header_gap = QWidget()
            self.header_gap.setFixedHeight(header.sizeHint().height())
            self.addScrollBarWidget(self.header_gap, Qt.AlignTop)
            header.geometriesChanged.connect(self.align_track)
        header.viewport().installEventFilter(self)

    def align_track(self):
        self.header_gap.setFixedHeight(self.horizontalHeader().height())

    def wheelEvent(self, event):
        bar = self.verticalScrollBar()
        if self.pinned or bar.maximum() <= bar.minimum():
            event.ignore()
            return
        super().wheelEvent(event)

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Wheel and obj is self.horizontalHeader().viewport():
            self.wheelEvent(event)
            return True
        return super().eventFilter(obj, event)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        w = self.viewport().width()
        self.setColumnWidth(0, 42)
        self.setColumnWidth(1, max(69, int(w * .30) - 42))
        self.setColumnWidth(2, int(w * .40))

    def refresh(self, watch):
        self.setRowCount(len(watch.laps))
        for row, columns in enumerate(watch.lap_rows()):
            for col, value in enumerate(columns):
                self.setItem(row, col, QTableWidgetItem(str(value)))
        if not (self.compact or self.pinned):
            count = min(6, self.rowCount())
            self.setFixedHeight(self.horizontalHeader().sizeHint().height() +
                                count * self.verticalHeader().defaultSectionSize())
        self.verticalScrollBar().motion.stop()
        self.scrollToTop()
        self.refreshed.emit()


class Card(QWidget):
    def __init__(self, watch, host):
        super().__init__()
        self.watch, self.host = watch, host
        self.setObjectName("card")
        self.setMaximumWidth(680)
        pinned = host.focused is watch or len(host.watches) == 1
        layout = QVBoxLayout(self)
        layout.setSpacing(0)
        layout.setContentsMargins(8, 12, 8, 10 if pinned else 14)
        toolbar = QHBoxLayout()
        toolbar.setSpacing(3)
        toolbar.addSpacing(105)
        self.title = button(watch.title.replace("&", "&&"), "Rename stopwatch", lambda: host.rename(watch),
                            symbol=False)
        self.title.setFont(font(17))
        self.title.setMinimumWidth(0)
        self.title.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        toolbar.addWidget(self.title, 1)
        focused = host.focused is watch
        self.expand = button("\ue73f" if focused else "\ue740",
                             "Show all" if focused else "Focus on this stopwatch",
                             lambda: host.focus(watch))
        toolbar.addWidget(self.expand)
        toolbar.addWidget(button("\ue8a7", "Keep only this stopwatch on top",
                                 lambda: host.compact_only(watch)))
        self.more = button("\ue712", "More options", self.options)
        toolbar.addWidget(self.more)
        layout.addLayout(toolbar)
        self.face = Face(False)
        self.face.adjust.clicked.connect(lambda: host.adjust(watch))
        layout.addWidget(self.face)
        layout.addSpacing(36)
        self.top_gap = layout.itemAt(layout.count() - 1).spacerItem()
        self.controls = Controls(watch, False, host)
        layout.addWidget(self.controls)
        layout.addSpacing(12)
        self.fold = button("", "Show or hide laps", self.toggle_laps, symbol=False)
        layout.addWidget(self.fold, alignment=Qt.AlignHCenter)
        self.table = LapTable(pinned=pinned)
        layout.addWidget(self.table, 1)
        if self.table.pinned:
            layout.addStretch(0)
        self.refresh_laps()

    def fit_height(self, height):
        # Keep at least one lap visible even in a short window.
        scale = min(1., max(0., (height - 370) / 150))
        digits = round(50 + 50 * scale)
        self.face.set_digits(digits, round(digits * 1.05) + max(19, round(digits * .30)))
        self.controls.set_diameter(40 + 2 * round(12 * scale))
        self.top_gap.changeSize(0, round(4 + 32 * scale))
        self.layout().invalidate()

    def options(self):
        host, watch = self.host, self.watch
        menu = QMenu(self)
        menu.addAction("Adjust time…", lambda: host.adjust(watch))
        menu.addAction("Rename…", lambda: host.rename(watch))
        action = menu.addAction("Show in compact mode")
        action.setCheckable(True)
        action.setChecked(watch.pinned)
        action.setEnabled(not watch.pinned or sum(w.pinned for w in host.watches) > 1)
        action.triggered.connect(lambda checked: host.pin(watch, checked))
        menu.addSeparator()
        menu.addAction("Delete…", lambda: host.delete(watch))
        menu.setAttribute(Qt.WA_DeleteOnClose)
        menu.popup(self.more.mapToGlobal(QPoint(0, self.more.height())))

    def toggle_laps(self):
        self.host.folded.symmetric_difference_update({self.watch})
        self.refresh_laps()

    def refresh_laps(self):
        have_laps = bool(self.watch.laps)
        expanded = self.watch not in self.host.folded
        self.fold.setVisible(have_laps)
        self.fold.setText(("⌃" if expanded else "⌄") + f"  Laps ({len(self.watch.laps)})")
        self.table.setVisible(have_laps and expanded)
        if have_laps and expanded:
            self.table.refresh(self.watch)


class SelectionRow(QCheckBox):
    """Make the entire row one keyboard- and mouse-accessible checkbox."""

    def __init__(self, watch):
        super().__init__()
        self.watch = watch
        self.setObjectName("selectionRow")
        self.setFixedHeight(82)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        row = QHBoxLayout(self)
        row.setContentsMargins(54, 0, 18, 0)
        row.setSpacing(12)
        labels = QVBoxLayout()
        labels.setSpacing(3)
        labels.setAlignment(Qt.AlignVCenter)
        self.title = QLabel()
        self.title.setTextFormat(Qt.PlainText)
        self.title.setFont(font(17))
        self.title.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.title.installEventFilter(self)
        labels.addWidget(self.title)
        status = "Running" if watch.running else "Paused" if watch.elapsed(0) else "Ready"
        count = len(watch.laps)
        detail = QLabel(f"{status}  ·  {count} {'lap' if count == 1 else 'laps'}")
        detail.setStyleSheet("color: #c5c5c5; font-size: 13px;")
        labels.addWidget(detail)
        row.addLayout(labels, 1)
        self.face = Face(True)
        self.face.setFixedWidth(148)
        row.addWidget(self.face)
        for child in (self.title, detail, self.face):
            child.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setAccessibleName(f"{watch.title}, {detail.text()}")

    def eventFilter(self, obj, event):
        if obj is self.title and event.type() == QEvent.Resize:
            text = obj.fontMetrics().elidedText(self.watch.title, Qt.ElideRight, obj.width())
            obj.setText(text)
            self.setToolTip(self.watch.title if text != self.watch.title else "")
        return super().eventFilter(obj, event)

    def hitButton(self, point):
        return self.rect().contains(point)


class SelectionView(QWidget):
    def __init__(self, host, cancel):
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        bar = QHBoxLayout()
        bar.setContentsMargins(14, 8, 16, 4)
        self.all_button = button("Select all", "Select all", self.toggle_all, symbol=False)
        self.delete_button = button("", "Delete selected stopwatches",
                                    lambda: host.delete_many(self.selected()), symbol=False)
        self.delete_button.setObjectName("deleteSelected")
        bar.addStretch()
        bar.addWidget(self.all_button)
        bar.addWidget(self.delete_button)
        self.cancel_button = button("Cancel", "Cancel selection", cancel, symbol=False)
        bar.addWidget(self.cancel_button)
        layout.addLayout(bar)
        self.area = scroll_area()
        layout.addWidget(self.area)
        self.area.setAlignment(Qt.AlignHCenter | Qt.AlignTop)
        contents = QWidget()
        contents.setMaximumWidth(664 + 28)
        rows = QVBoxLayout(contents)
        rows.setContentsMargins(14, 12, 14, 16)
        rows.setSpacing(6)
        self.cards = {}
        for watch in host.watches:
            row = SelectionRow(watch)
            row.clicked.connect(self.update_buttons)
            rows.addWidget(row)
            self.cards[watch] = row
        rows.addStretch()
        self.area.setWidget(contents)
        contents.setAutoFillBackground(False)
        self.update_buttons()

    def selected(self):
        return {watch for watch, row in self.cards.items() if row.isChecked()}

    def toggle_all(self):
        check = len(self.selected()) != len(self.cards)
        for row in self.cards.values():
            row.setChecked(check)
        self.update_buttons()

    def update_buttons(self):
        count = len(self.selected())
        label = "Deselect all" if count == len(self.cards) else "Select all"
        self.all_button.setText(label)
        self.all_button.setAccessibleName(label)
        self.all_button.setToolTip(label)
        self.delete_button.setText(f"Delete ({count})")
        self.delete_button.setEnabled(count > 0)


class MainWindow(FramedWindow):
    visibility_changed = Signal()

    def __init__(self, host):
        super().__init__()
        self.host = host
        self.setObjectName("main")
        self.setWindowTitle("Stopwatch")
        self.resize(940, 780)
        self.setMinimumSize(410, 370)
        self.setFocusPolicy(Qt.StrongFocus)
        self.cards = {}
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.caption = TitleBar(self)
        layout.addWidget(self.caption)
        self.selection = None
        self.toolbar = QWidget()
        bar = QHBoxLayout(self.toolbar)
        bar.setContentsMargins(14, 8, 16, 4)
        self.back = button("‹  All stopwatches", "Show all", lambda: host.focus(None),
                           symbol=False)
        bar.addWidget(self.back)
        bar.addStretch()
        self.select_button = button("Select", "Select stopwatches", self.begin_selection,
                                    symbol=False)
        bar.addWidget(self.select_button)
        bar.addWidget(button("＋  New stopwatch", "Add stopwatch", host.add, symbol=False))
        bar.addSpacing(12)
        bar.addWidget(button("\ue8a7", "Keep selected stopwatches on top",
                             host.show_compact))
        layout.addWidget(self.toolbar)
        self.area = scroll_area()
        layout.addWidget(self.area)
        self.setFocus()

    def begin_selection(self):
        self.selection = SelectionView(self.host, self.cancel_selection)
        self.toolbar.hide()
        self.area.hide()
        self.layout().addWidget(self.selection)
        self.host.sync()
        self.setFocus()

    def cancel_selection(self):
        self.selection.hide()
        self.selection.deleteLater()
        self.selection = None
        self.toolbar.show()
        self.area.show()
        self.setFocus()
        self.host.sync()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape and self.selection:
            self.cancel_selection()
            return
        super().keyPressEvent(event)

    def rebuild(self):
        if self.selection:
            self.cancel_selection()
        self.cards.clear()
        self.select_button.setVisible(self.host.focused is None)
        self.back.setVisible(self.host.focused is not None)
        contents = QWidget()
        self.rows = QVBoxLayout(contents)
        self.rows.setContentsMargins(10, 0, 10, 20)
        self.rows.setSpacing(0)
        watches = [self.host.focused] if self.host.focused else self.host.watches
        for watch in watches:
            if self.cards:
                self.rows.addWidget(divider())
            self.cards[watch] = Card(watch, self.host)
            self.rows.addWidget(self.cards[watch], alignment=Qt.AlignHCenter)
        self.edge = None
        if len(watches) == 1:
            self.edge = PageEdgeBar(self.area, contents, self.cards[watches[0]].table)
        else:
            self.rows.addStretch()
        self.area.verticalScrollBar().motion.stop()
        old = self.area.takeWidget()
        if old is not None:
            old.deleteLater()
        self.area.setWidget(contents)
        contents.setAutoFillBackground(False)
        self.place_cards()

    def place_cards(self):
        gap = max(0, min(98, (self.height() - 540) // 4)) if len(self.cards) == 1 else 0
        self.rows.setContentsMargins(10, gap, 10, 0 if self.edge else 20)
        for card in self.cards.values():
            if self.edge:
                card.fit_height(self.height())
            card.setFixedWidth(max(340, min(680, self.width() - 42)))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.cards:
            self.place_cards()

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.WindowStateChange:
            self.caption.sync()
            self.visibility_changed.emit()

    def closeEvent(self, event):
        QApplication.quit()


class MiniRow(QWidget):
    MIN_HEIGHT = 158

    def __init__(self, watch, host):
        super().__init__()
        # The scroll area measures new rows before the first resize event.
        self.setMinimumHeight(self.MIN_HEIGHT)
        self.watch = watch
        self.title = QLabel(self)
        self.title.setTextFormat(Qt.PlainText)
        self.title.setFont(font(13))
        self.title.setAlignment(Qt.AlignCenter)
        self.title.setToolTip(watch.title)
        self.title.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.face = Face(True)
        self.controls = Controls(watch, True, host)
        self.table = LapTable(compact=True)
        self.table.setMinimumSize(0, 0)
        for child in (self.face, self.controls, self.table):
            child.setParent(self)
        self.table.hide()

    def refresh_laps(self):
        if self.table.isVisibleTo(self):
            self.table.refresh(self.watch)
        self.arrange()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.arrange()

    def arrange(self):
        width, height = self.width(), self.height()
        left = 36 if width < 240 else 69
        title_width = max(20, width - 69 - left)
        self.title.setGeometry(left, 0, title_width, 36)
        self.title.setText(self.title.fontMetrics().elidedText(
            self.watch.title, Qt.ElideRight, title_width))
        # Grow the digits and controls together, limited by the shorter axis.
        scale = min(1., max(0., (width - 286) / 212), max(0., (height - self.MIN_HEIGHT) / 110))
        digits = round(29 + 61 * scale)
        size = 36 + 2 * round(10 * scale)
        face_height = round(58 + 76 * scale)
        self.face.set_digits(digits, face_height)
        # Four buttons need at least three small gaps at minimum width.
        size = min(size, max(30, (width - 28) // 4))
        spacing = min(round(size / 3), max(4, (width - 4 * size - 12) // 3))
        self.controls.set_diameter(size, spacing)
        stack = face_height + 13 + size
        room = height - 51 - stack
        show_laps = bool(self.watch.laps and width >= 360 and room >= 96)
        top = 36 + (min(14, room // 6) if show_laps else max(0, room // 2))
        self.face.setGeometry(0, top, width, face_height)
        controls_y = top + face_height + 13
        self.controls.setGeometry(0, controls_y, width, size)
        if show_laps:
            y = controls_y + size + 14
            self.table.setGeometry(18, y, width - 36, height - y - 4)
            if self.table.isHidden():
                self.table.refresh(self.watch)
        self.table.setVisible(show_laps)


class CompactWindow(FramedWindow):
    def __init__(self, host):
        super().__init__(compact=True)
        self.host = host
        self.setObjectName("compact")
        self.setWindowTitle("Stopwatch • Compact")
        self.cards = {}
        self.position = None
        self.manual_size = None
        self.press_point = None
        self.drag_offset = None
        self.dragging = False
        self.area = scroll_area()
        self.area.setParent(self)
        self.area.viewport().installEventFilter(self)
        self.restore = button("\ue73f", "Return to main window", host.show_main)
        self.menu_button = button("\ue712", "Choose stopwatches", self.options)
        self.exit_button = button("\ue8bb", "Exit stopwatch", self.close)
        self.exit_button.setObjectName("close")
        for b in (self.restore, self.menu_button, self.exit_button):
            b.setParent(self)
        self.restore.move(4, 2)
        self.setMinimumSize(168, 160)
        self.setMaximumSize(500, 500)

    def options(self):
        menu = QMenu(self)
        menu.addAction("Reset size", self.reset_size)
        menu.addAction("Show all", self.host.pin_all)
        menu.addSeparator()
        selected = sum(w.pinned for w in self.host.watches)
        for watch in self.host.watches:
            action = menu.addAction(watch.title.replace("&", "&&"))
            action.setCheckable(True)
            action.setChecked(watch.pinned)
            action.setEnabled(not watch.pinned or selected > 1)
            action.triggered.connect(lambda checked, w=watch: self.host.pin(w, checked))
        menu.addSeparator()
        menu.addAction("Main window", self.host.show_main)
        menu.setAttribute(Qt.WA_DeleteOnClose)
        menu.popup(self.menu_button.mapToGlobal(QPoint(0, 32)))

    def rebuild(self):
        self.cards.clear()
        contents = QWidget()
        rows = QVBoxLayout(contents)
        rows.setContentsMargins(0, 0, 0, 0)
        rows.setSpacing(0)
        for watch in self.host.watches:
            if watch.pinned:
                if self.cards:
                    rows.addWidget(divider())
                self.cards[watch] = MiniRow(watch, self.host)
                rows.addWidget(self.cards[watch])
        self.area.verticalScrollBar().motion.stop()
        old = self.area.takeWidget()
        if old is not None:
            old.deleteLater()
        self.area.setWidget(contents)
        contents.setAutoFillBackground(False)
        screen = QGuiApplication.screenAt(self.position) if self.position is not None else None
        space = (screen or self.host.main.screen() or QGuiApplication.primaryScreen()).availableGeometry()
        if self.manual_size is None:
            self.resize(288, min(500, self.minimum_stack_height()))
            self.manual_size = None
        else:
            self.resize(self.manual_size)
        self.arrange()
        point = self.position if self.position is not None else QPoint(
            space.right() - self.width() - 18, space.top() + 18)
        self.move(max(space.left(), min(point.x(), space.right() + 1 - self.width())),
                  max(space.top(), min(point.y(), space.bottom() + 1 - self.height())))

    def minimum_stack_height(self):
        # One pixel between rows and a one-pixel border at each end.
        return (MiniRow.MIN_HEIGHT + 1) * len(self.cards) + 1

    def reset_size(self):
        self.manual_size = None
        self.rebuild()
        self.host.sync()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.isVisible() and event.oldSize().isValid():
            self.manual_size = event.size()
        self.arrange()

    def arrange(self):
        width, height = self.width(), self.height()
        self.menu_button.move(width - 69, 2)
        self.exit_button.move(width - 35, 2)
        count = max(1, len(self.cards))
        # Keep the top controls clear of scrolling titles when rows overflow.
        overflow = self.minimum_stack_height() > height
        top = 36 if overflow else 1
        self.area.setGeometry(1, top, width - 2, height - top - 1)
        row_height = max(MiniRow.MIN_HEIGHT, (height - 1) // count - 1)
        for row in self.cards.values():
            row.setFixedHeight(row_height)

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.reset_size()
            event.accept()

    def moveEvent(self, event):
        if self.isVisible():
            self.position = event.pos()
        super().moveEvent(event)

    def eventFilter(self, obj, event):
        # The scroll viewport receives background presses from the row widgets.
        if obj is self.area.viewport():
            if event.type() == QEvent.MouseButtonDblClick:
                self.mouseDoubleClickEvent(event)
                return True
            if event.type() == QEvent.MouseButtonPress:
                self.mousePressEvent(event)
                return event.isAccepted()
            if event.type() == QEvent.MouseMove and self.press_point is not None:
                self.mouseMoveEvent(event)
                return True
            if event.type() == QEvent.MouseButtonRelease and self.press_point is not None:
                self.mouseReleaseEvent(event)
                return True
        return super().eventFilter(obj, event)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.press_point = event.globalPosition().toPoint()
            self.drag_offset = self.press_point - self.pos()
            self.dragging = False
            event.accept()
        else:
            event.ignore()

    def mouseMoveEvent(self, event):
        if self.press_point is None or not event.buttons() & Qt.LeftButton:
            return
        point = event.globalPosition().toPoint()
        if (point - self.press_point).manhattanLength() >= QApplication.startDragDistance():
            self.dragging = True
        if self.dragging:
            self.move(point - self.drag_offset)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.press_point = None
            self.drag_offset = None
            self.dragging = False

    def closeEvent(self, event):
        QApplication.quit()
