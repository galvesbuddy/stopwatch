import os
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QAbstractAnimation, QPoint, Qt, QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMessageBox

from core.stopwatch import SECOND
from main import Session, configure
from ui.adjust import AdjustDialog, StepButton
from ui.motion import SmoothBar


class WindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        configure(cls.app)

    def setUp(self):
        self.s = Session()
        self.first = self.s.watches[0]
        self.app.processEvents()

    def tearDown(self):
        self.s.timer.stop()
        for window in (self.s.main, self.s.mini):
            window.hide()
            window.deleteLater()
        self.app.processEvents()

    def add_second(self):
        with patch.object(self.s, "title_prompt", return_value="Second"):
            self.s.add()
        self.app.processEvents()
        return self.s.watches[-1]

    def test_selection_clicks_live_time_and_escape(self):
        s, m = self.s, self.s.main
        self.add_second()
        m.resize(410, 370)
        self.app.processEvents()
        page = m.area.verticalScrollBar()
        page.setValue(65)
        before = page.value()
        with patch("main.perf_counter_ns", return_value=SECOND) as now:
            s.toggle(self.first)
            m.select_button.click()
            self.app.processEvents()
            view = m.selection
            row = view.cards[self.first]
            self.assertFalse(view.delete_button.isEnabled())
            for widget in (row.title, row.face, row):
                pos = widget.mapTo(m, widget.rect().center())
                checked = row.isChecked()
                QTest.mouseClick(m.windowHandle(), Qt.LeftButton, Qt.NoModifier, pos)
                self.assertEqual(row.isChecked(), not checked)
            self.assertEqual(view.delete_button.text(), "Delete (1)")
            now.return_value = 9 * SECOND
            s.timer.timeout.emit()
            self.assertEqual(row.face.value, "00:00:08.00")
            QTest.keyClick(row, Qt.Key_Escape)
            self.app.processEvents()
            self.assertIsNone(m.selection)
            self.assertEqual(page.value(), before)
            self.assertTrue(self.first.running)
            self.assertEqual(m.cards[self.first].face.value, "00:00:08.00")
            self.assertEqual(len(s.watches), 2)

    def test_delete_same_titles_preserves_unselected_laps_and_pins(self):
        s, m = self.s, self.s.main
        keep = self.add_second()
        last = self.add_second()
        s.toggle(keep)
        s.lap(keep)
        saved = keep.laps.copy()
        s.toggle(last)
        s.folded.update(s.watches)
        s.pin(keep, False)
        m.select_button.click()
        view = m.selection
        view.all_button.click()
        self.assertEqual(view.all_button.text(), "Deselect all")
        view.all_button.click()
        self.assertFalse(view.delete_button.isEnabled())
        view.all_button.click()
        QTest.keyClick(view.cards[keep], Qt.Key_Space)
        self.assertEqual(view.selected(), {self.first, last})
        with patch.object(QMessageBox, "question", return_value=QMessageBox.Cancel) as ask:
            view.delete_button.click()
            self.assertIn("2 stopwatches", ask.call_args.args[2])
            self.assertIn("1 stopwatch is still running", ask.call_args.args[2])
            self.assertEqual(ask.call_args.args[-1], QMessageBox.Cancel)
        self.assertEqual(view.selected(), {self.first, last})
        self.assertTrue(last.running)
        self.assertEqual(len(s.watches), 3)
        with patch.object(QMessageBox, "question", return_value=QMessageBox.Yes):
            view.delete_button.click()
        self.assertIsNone(m.selection)
        self.assertEqual(s.watches, [keep])
        self.assertEqual(s.folded, {keep})
        self.assertTrue(keep.running and keep.pinned)
        self.assertEqual(keep.laps, saved)
        self.assertTrue(s.timer.isActive())
        s.show_compact()
        self.assertEqual(list(s.mini.cards), [keep])

    def test_delete_all_resets_to_one_fresh_watch(self):
        s, m = self.s, self.s.main
        self.add_second()
        for watch in s.watches:
            s.toggle(watch)
            s.lap(watch)
        m.select_button.click()
        m.selection.all_button.click()
        with patch.object(QMessageBox, "question", return_value=QMessageBox.Yes) as ask:
            m.selection.delete_button.click()
            self.assertIn("2 stopwatches are still running", ask.call_args.args[2])
        self.assertIsNone(m.selection)
        self.assertEqual(len(s.watches), 1)
        fresh = s.watches[0]
        self.assertIsNot(fresh, self.first)
        self.assertEqual((fresh.title, fresh.elapsed(0), fresh.laps), ("Stopwatch 1", 0, []))
        self.assertTrue(fresh.pinned)
        self.assertFalse(s.timer.isActive())

    def test_selection_available_in_list_and_cancel_clears_checks(self):
        s, m = self.s, self.s.main
        self.add_second()
        s.focus(self.first)
        self.assertTrue(m.select_button.isHidden())
        m.back.click()
        m.select_button.click()
        m.selection.all_button.click()
        m.selection.cancel_button.click()
        self.assertIsNone(m.selection)
        m.select_button.click()
        self.assertFalse(m.selection.selected())
        self.assertEqual(len(s.watches), 2)

    def test_switch_preserves_position_state_and_laps(self):
        s = self.s
        s.main.cards[self.first].controls.play.click()
        self.assertTrue(s.timer.isActive())
        s.show_compact()
        self.app.processEvents()
        self.assertTrue(s.mini.windowFlags() & Qt.WindowStaysOnTopHint)
        self.assertEqual((s.mini.width(), s.mini.height()), (288, 160))
        s.mini.move(100, 120)
        row = s.mini.cards[self.first]
        row.controls.lap.click()
        row.controls.play.click()
        self.assertFalse(s.timer.isActive())
        s.mini.restore.click()
        self.assertEqual(s.main.cards[self.first].table.rowCount(), 1)
        self.assertFalse(s.main.cards[self.first].controls.lap.isEnabled())
        s.show_compact()
        self.app.processEvents()
        self.assertEqual(s.mini.pos(), QPoint(100, 120))
        s.mini.cards[self.first].controls.reset.click()
        self.assertEqual(self.first.laps, [])

    def test_hidden_watch_continues_without_painting(self):
        other = self.add_second()
        s = self.s
        s.toggle(self.first)
        s.compact_only(other)
        self.assertFalse(s.timer.isActive())
        self.assertTrue(self.first.running)
        self.assertEqual(list(s.mini.cards), [other])
        s.pin(other, False)
        self.assertTrue(other.pinned)
        s.pin_all()
        self.assertEqual(list(s.mini.cards), s.watches)
        self.assertTrue(s.timer.isActive())
        s.show_main()
        s.main.cards[other].expand.click()
        self.assertEqual(list(s.main.cards), [other])
        self.assertFalse(s.timer.isActive())
        s.main.back.click()
        self.assertTrue(s.timer.isActive())

    def test_main_time_click_opens_adjustment(self):
        main = self.s.main
        face = main.cards[self.first].face
        self.assertEqual(face.adjust.cursor().shape(), Qt.PointingHandCursor)
        pos = face.mapTo(main, face.rect().center())
        with patch.object(self.s, "adjust") as adjust:
            QTest.mouseClick(main.windowHandle(), Qt.LeftButton, Qt.NoModifier, pos)
            adjust.assert_called_once_with(self.first)

    def test_compact_adjusts_watch_outside_main_focus(self):
        s = self.s
        other = self.add_second()
        s.focus(self.first)
        s.show_compact()
        mini = s.mini
        self.app.processEvents()
        self.assertNotIn(other, s.main.cards)
        row = mini.cards[other]
        before = mini.geometry()
        observed = []

        def apply():
            dialog = self.app.activeModalWidget()
            try:
                dialog.mode.setCurrentIndex(1)
                dialog.fields[1].setValue(5)
                dialog.ok.click()
                observed.append((dialog.parent() is mini, dialog.watch is other,
                                 row.face.value, other.running))
            finally:
                dialog.reject()

        with patch("main.perf_counter_ns", return_value=SECOND), patch(
                "ui.adjust.perf_counter_ns", return_value=SECOND):
            for running in (False, True):
                if running:
                    s.toggle(other)
                QTimer.singleShot(0, apply)
                row.controls.adjust.click()
                self.assertEqual(mini.geometry(), before)
                self.assertTrue(mini.isVisible())
                self.assertFalse(s.main.isVisible())
        self.assertEqual(observed, [(True, True, "00:05:00.00", False),
                                    (True, True, "00:10:00.00", True)])
        self.assertEqual(self.first.elapsed(0), 0)

    def test_compact_adjust_button_fits(self):
        self.s.show_compact()
        mini = self.s.mini
        controls = mini.cards[self.first].controls
        for width in (168, 288, 500):
            mini.resize(width, width)
            self.app.processEvents()
            right = -1
            for button in (controls.play, controls.lap, controls.reset, controls.adjust):
                self.assertTrue(controls.rect().contains(button.geometry()))
                self.assertGreater(button.x(), right)
                right = button.geometry().right()

    def test_compact_rows_do_not_overlap_after_reopening(self):
        s, mini = self.s, self.s.mini
        other = self.add_second()
        s.show_compact()
        self.app.processEvents()
        mini.resize(255, 160)
        mini.move(75, 90)
        self.app.processEvents()
        saved = mini.geometry()

        def check_rows(count):
            self.app.processEvents()
            rows = list(mini.cards.values())
            self.assertEqual(len(rows), count)
            for above, below in zip(rows, rows[1:]):
                self.assertGreater(below.y(), above.geometry().bottom() + 1)
            bar = mini.area.verticalScrollBar()
            self.assertEqual(bar.maximum() > 0, count > 1)
            bar.setValue(bar.maximum())
            self.assertLess(rows[-1].geometry().bottom() - bar.value(),
                            mini.area.viewport().height())

        for _ in range(3):
            check_rows(2)
            s.show_main()
            self.app.processEvents()
            s.show_compact()
            self.assertEqual(mini.geometry(), saved)
        check_rows(2)
        s.pin(other, False)
        check_rows(1)
        s.pin_all()
        check_rows(2)
        s.show_main()
        third = self.add_second()
        s.show_compact()
        check_rows(3)
        self.assertEqual(mini.geometry(), saved)
        s.show_main()
        with patch.object(QMessageBox, "question", return_value=QMessageBox.Yes):
            s.delete(third)
        s.show_compact()
        check_rows(2)
        mini.reset_size()
        for _ in range(3):
            self.app.processEvents()
            self.assertEqual(mini.height(), 319)
            self.assertEqual(mini.area.verticalScrollBar().maximum(), 0)
            self.assertEqual(mini.cards[other].y(), 159)
            s.show_main()
            s.show_compact()

    def test_compact_click_vs_drag(self):
        self.s.show_compact()
        self.app.processEvents()
        mini = self.s.mini
        face = mini.cards[self.first].face
        start = QPoint(60, 22)
        original = mini.pos()
        QTest.mousePress(face, Qt.LeftButton, Qt.NoModifier, start)
        QTest.mouseMove(face, start + QPoint(1, 0))
        QTest.mouseRelease(face, Qt.LeftButton, Qt.NoModifier, start)
        self.assertEqual(mini.pos(), original)
        self.assertIsNone(mini.press_point)
        QTest.mousePress(face, Qt.LeftButton, Qt.NoModifier, start)
        distance = QPoint(-QApplication.startDragDistance() - 10, 0)
        QTest.mouseMove(face, start + distance)
        QTest.mouseRelease(face, Qt.LeftButton, Qt.NoModifier, start)
        self.assertEqual(mini.pos(), original + distance)
        self.assertIsNone(mini.press_point)
        self.assertFalse(mini.dragging)

    def wheel(self, widget, ticks, *, finish=True):
        main = self.s.main
        pos = widget.mapTo(main, widget.rect().center())
        QTest.wheelEvent(main.windowHandle(), pos, QPoint(0, ticks * 120))
        self.app.processEvents()
        if finish:
            # Advance Qt's animation clock deterministically for end-state checks.
            for bar in main.findChildren(SmoothBar):
                if bar.motion.state() == QAbstractAnimation.Running:
                    bar.motion.setCurrentTime(bar.motion.duration())
            self.app.processEvents()

    def prepare_scroll(self, laps):
        self.first.laps = list(range(SECOND, (laps + 1) * SECOND, SECOND))
        self.add_second()
        main = self.s.main
        main.resize(800, 525)
        self.app.processEvents()
        page = main.area.verticalScrollBar()
        page.setValue(185)
        self.app.processEvents()
        return main.cards[self.first], page

    def test_lap_scroll_stays_below_header_and_at_boundaries(self):
        card, page = self.prepare_scroll(12)
        table = card.table
        bar = table.verticalScrollBar()
        self.assertEqual(bar.mapTo(table, QPoint()).y(), table.viewport().y())
        self.assertEqual(bar.height(), table.viewport().height())
        self.assertGreater(bar.maximum(), 0)
        initial = page.value()
        self.assertTrue(0 < initial < page.maximum())
        for target in (table.viewport(), table.horizontalHeader().viewport(), bar):
            for direction, end in ((-1, bar.maximum()), (1, bar.minimum())):
                self.wheel(target, direction * 10)
                self.wheel(target, direction)
                self.assertEqual(bar.value(), end)
                self.assertEqual(page.value(), initial)
        self.wheel(card.controls, -1)
        self.assertGreater(page.value(), initial)

    def test_short_and_folded_lists_let_page_scroll(self):
        card, page = self.prepare_scroll(2)
        page.setValue(45)
        before = page.value()
        self.wheel(card.table.viewport(), -1)
        self.assertGreater(page.value(), before)
        card.fold.click()
        self.app.processEvents()
        self.assertTrue(card.table.isHidden())
        page.setValue(0)
        self.wheel(card.fold, -1)
        self.assertGreater(page.value(), 0)

    def test_only_lap_rows_move_in_single_and_focused_views(self):
        s, main = self.s, self.s.main
        self.first.laps = [i * SECOND for i in range(1, 31)]
        for focused in (False, True):
            if focused:
                self.add_second()
                s.focus(self.first)
            card = main.cards[self.first]
            card.refresh_laps()
            self.app.processEvents()
            table = card.table
            edge = main.edge
            self.assertTrue(edge.isVisible())
            self.assertEqual(edge.mapTo(main, QPoint()).y(),
                             table.viewport().mapTo(main, QPoint()).y())
            self.assertEqual(edge.height(), table.viewport().height())
            self.assertEqual(table.font().pixelSize(), 14)
            fixed = (card.face, card.controls, table.horizontalHeader())
            before = [widget.mapTo(main, QPoint()) for widget in fixed]
            for widget in (table.viewport(), card.face, table.horizontalHeader(), edge):
                previous = edge.value()
                self.wheel(widget, -1)
                self.assertEqual(edge.value(), previous + 100)
                self.assertEqual(table.verticalScrollBar().value(), edge.value())
                self.assertEqual(main.area.verticalScrollBar().value(), 0)
                self.assertEqual([w.mapTo(main, QPoint()) for w in fixed], before)
            edge.setValue(edge.maximum())
            self.assertEqual(table.rowAt(table.viewport().height() - 1), 29)
            card.fold.click()
            self.app.processEvents()
            self.assertFalse(edge.isVisible())
            card.fold.click()
            self.app.processEvents()
            self.assertTrue(edge.isVisible())
            self.assertEqual(edge.value(), 0)
            self.wheel(card.face, -1, finish=False)
            self.assertEqual(edge.motion.state(), QAbstractAnimation.Running)
            card.refresh_laps()
            self.assertEqual(edge.motion.state(), QAbstractAnimation.Stopped)

    def test_short_window_has_space_for_laps_and_no_page_scroll(self):
        self.first.laps = list(range(100))
        m = self.s.main
        card = m.cards[self.first]
        card.refresh_laps()
        m.resize(410, 370)
        self.app.processEvents()
        self.app.processEvents()
        self.assertGreaterEqual(card.table.viewport().height(), card.table.rowHeight(0))
        self.assertEqual(m.area.verticalScrollBar().maximum(), 0)
        self.assertEqual(m.edge.height(), card.table.viewport().height())
        self.s.reset(self.first)
        self.app.processEvents()
        self.assertFalse(m.edge.isVisible())

    def test_popup_fits_all_three_modes(self):
        d = self.open_picker()
        for index in (0, 2):
            d.mode.setCurrentIndex(index)
            d.mode.showPopup()
            self.app.processEvents()
            view = d.mode.view()
            self.assertEqual(view.verticalScrollBar().maximum(), 0)
            height = sum(view.sizeHintForRow(i) for i in range(d.mode.count()))
            self.assertLessEqual(abs(view.viewport().height() - height), 2)
            d.mode.hidePopup()

    def test_wheel_animates_accumulates_and_reverses(self):
        card, page = self.prepare_scroll(30)
        table = card.table
        bar = table.verticalScrollBar()
        original = page.value()
        self.wheel(table.viewport(), -1, finish=False)
        self.assertEqual(bar.motion.duration(), 280)
        bar.motion.setCurrentTime(140)
        self.assertEqual(bar.value(), 75)
        self.wheel(table.viewport(), -1, finish=False)
        self.assertEqual(bar.motion.target, 200)
        # Halfway through the new tick, the first should have finished.
        bar.motion.setCurrentTime(140)
        self.assertEqual(bar.value(), 175)
        middle = bar.value()
        self.wheel(table.viewport(), 1, finish=False)
        self.assertEqual(bar.motion.target, max(0, middle - 100))
        bar.motion.setCurrentTime(bar.motion.duration())
        self.assertLess(bar.value(), middle)
        self.assertEqual(page.value(), original)

    def test_compact_bounds_reset_and_restore(self):
        s = self.s
        self.first.laps = [SECOND, 2 * SECOND]
        s.show_compact()
        mini = s.mini
        mini.resize(10, 10)
        self.app.processEvents()
        self.assertEqual((mini.width(), mini.height()), (168, 160))
        self.assertFalse(mini.cards[self.first].table.isVisible())
        mini.resize(900, 700)
        self.app.processEvents()
        self.assertEqual((mini.width(), mini.height()), (500, 500))
        row = mini.cards[self.first]
        self.assertTrue(row.table.isVisible())
        self.assertGreater(row.controls.play.width(), 36)
        s.show_main()
        s.show_compact()
        self.app.processEvents()
        self.assertEqual((mini.width(), mini.height()), (500, 500))
        mini.reset_size()
        self.assertEqual((mini.width(), mini.height()), (288, 160))

    def test_caption_toggles_and_keeps_resize_edges(self):
        m = self.s.main
        self.assertEqual(m.hit_test(200, 16), 2)
        self.assertEqual(m.hit_test(m.width() - 65, 16), 1)
        self.assertEqual(m.hit_test(1, 1), 13)
        for b in (m.caption.minimize, m.caption.maximize, m.caption.close_button):
            self.assertEqual(b.toolTip(), "")
            self.assertTrue(b.accessibleName())
        m.caption.maximize.click()
        self.app.processEvents()
        self.assertTrue(m.isMaximized())
        self.assertEqual(m.caption.maximize.toolTip(), "")
        self.assertEqual(m.caption.maximize.accessibleName(), "Restore")
        m.caption.maximize.click()
        self.app.processEvents()
        self.assertFalse(m.isMaximized())

    def open_picker(self):
        dialog = AdjustDialog(self.first, self.s.main)
        self.addCleanup(dialog.close)
        dialog.show()
        self.app.processEvents()
        return dialog

    def test_click_replace_and_clear_number(self):
        d = self.open_picker()
        d.mode.setCurrentIndex(2)
        minutes = d.fields[1]
        minutes.setValue(14)
        edit = minutes.lineEdit()
        QTest.mouseClick(edit, Qt.LeftButton)
        self.assertEqual(edit.selectedText(), "14")
        QTest.keyClicks(edit, "32")
        self.assertEqual(minutes.value(), 32)
        QTest.mouseClick(edit, Qt.LeftButton)
        QTest.keyClick(edit, Qt.Key_Delete)
        self.assertEqual(edit.text(), "")
        self.assertEqual(d.result.text(), "00:00:00.00")
        QTest.mouseClick(d.current, Qt.LeftButton)
        self.assertEqual((minutes.value(), edit.text()), (0, "00"))

    def test_chevron_keys_and_wheel_adjust_one_number(self):
        d = self.open_picker()
        seconds = d.fields[2]
        steps = {b.accessibleName(): b for b in d.findChildren(StepButton)}
        steps["Increase Seconds"].click()
        self.assertEqual(seconds.value(), 1)
        QTest.keyClick(seconds, Qt.Key_Up)
        self.assertEqual(seconds.value(), 2)
        pos = seconds.mapTo(d, seconds.rect().center())
        QTest.wheelEvent(d.windowHandle(), pos, QPoint(0, 120))
        self.assertEqual(seconds.value(), 3)
        steps["Decrease Seconds"].click()
        self.assertEqual([f.value() for f in d.fields], [0, 0, 2, 0])
        seconds.setValue(59)
        steps["Increase Seconds"].click()
        self.assertEqual(seconds.value(), 59)

    def test_repeated_apply_updates_main_before_close(self):
        observed = []

        def apply_twice():
            d = self.app.activeModalWidget()
            try:
                d.mode.setCurrentIndex(1)
                d.fields[1].setValue(5)
                for _ in range(2):
                    d.ok.click()
                    observed.append((d.isVisible(), d.current.text(), d.result.text(),
                                     self.s.main.cards[self.first].face.value))
            finally:
                d.close_button.click()

        QTimer.singleShot(0, apply_twice)
        self.s.adjust(self.first)
        self.assertEqual(observed, [
            (True, "00:05:00.00", "00:10:00.00", "00:05:00.00"),
            (True, "00:10:00.00", "00:15:00.00", "00:10:00.00"),
        ])
        self.assertEqual(self.first.elapsed(0), 600 * SECOND)

    def test_live_picker_keeps_running_and_checks_each_subtraction(self):
        self.first.toggle(0)
        with patch("ui.adjust.perf_counter_ns", return_value=70 * SECOND) as clock:
            d = self.open_picker()
            d.fields[1].setValue(1)
            d.ok.click()
            self.assertFalse(d.ok.isEnabled())
            self.assertEqual(d.current.text(), "00:00:10.00")
            self.assertTrue(self.first.running)
            clock.return_value = 125 * SECOND
            d.timer.timeout.emit()
            self.assertEqual(d.current.text(), "00:01:05.00")
            self.assertEqual(d.result.text(), "00:00:05.00")
            self.assertTrue(d.ok.isEnabled())

    def test_correction_dialog(self):
        w = self.first
        w.adjust(7250 * SECOND, 0)
        d = AdjustDialog(w, self.s.main)
        d.fields[0].setValue(3)
        self.assertFalse(d.ok.isEnabled())
        d.fields[0].setValue(1)
        self.assertTrue(d.ok.isEnabled())
        d.apply()
        self.assertEqual(w.elapsed(0), 3650 * SECOND)
        d.mode.setCurrentIndex(1)
        d.apply()
        self.assertEqual(w.elapsed(0), 7250 * SECOND)
        d.mode.setCurrentIndex(2)
        w.laps.append(4000 * SECOND)
        with patch.object(QMessageBox, "question", return_value=QMessageBox.Cancel):
            d.apply()
        self.assertEqual(w.elapsed(0), 7250 * SECOND)
        self.assertEqual(w.laps, [4000 * SECOND])
        with patch.object(QMessageBox, "question", return_value=QMessageBox.Yes):
            d.apply()
        self.assertEqual(w.elapsed(0), 3600 * SECOND)
        self.assertEqual(w.laps, [])

    def test_new_session_starts_empty(self):
        self.assertFalse(self.s.timer.isActive())
        self.assertEqual(len(self.s.watches), 1)
        self.assertEqual(self.first.elapsed(0), 0)
        self.assertIsNone(self.s.mini.position)

    def test_minimized_timer_and_lap_fold(self):
        s = self.s
        s.toggle(self.first)
        s.lap(self.first)
        card = s.main.cards[self.first]
        card.fold.click()
        self.assertTrue(card.table.isHidden())
        card.fold.click()
        self.assertFalse(card.table.isHidden())
        s.main.showMinimized()
        self.app.processEvents()
        self.assertFalse(s.timer.isActive())
        s.main.showNormal()
        self.app.processEvents()
        self.assertTrue(s.timer.isActive())

    def test_add_rename_and_compact_menu(self):
        s = self.s

        def accept_title():
            dialog = self.app.activeModalWidget()
            dialog.setTextValue("Reading")
            dialog.accept()

        QTimer.singleShot(0, accept_title)
        s.add()
        self.assertEqual(s.watches[-1].title, "Reading")
        with patch.object(s, "title_prompt", return_value="Study"):
            s.main.cards[self.first].title.click()
        self.assertEqual(self.first.title, "Study")
        s.show_compact()
        s.mini.menu_button.click()
        menu = self.app.activePopupWidget()
        action = next(a for a in menu.actions() if a.text() == "Study")
        action.trigger()
        self.assertEqual(list(s.mini.cards), [s.watches[-1]])
        self.assertFalse(self.first.pinned)
        popup = self.app.activePopupWidget()
        if popup is not None:
            popup.close()
