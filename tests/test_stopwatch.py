import unittest

from core.stopwatch import CENTISECOND, SECOND, Stopwatch, format_time


class TimingTests(unittest.TestCase):
    def test_pause_resume_and_delayed_refresh(self):
        watch = Stopwatch("Run")
        watch.toggle(0)
        watch.toggle(30 * SECOND)
        self.assertEqual(watch.elapsed(630 * SECOND), 30 * SECOND)
        watch.toggle(630 * SECOND)
        self.assertEqual(watch.elapsed(645 * SECOND), 45 * SECOND)

    def test_independent_clocks(self):
        a, b = Stopwatch("A"), Stopwatch("B")
        a.toggle(0)
        b.toggle(SECOND)
        a.lap(2 * SECOND)
        a.reset()
        self.assertEqual(a.laps, [])
        self.assertFalse(a.running)
        self.assertTrue(b.running)
        self.assertEqual(b.elapsed(10 * SECOND), 9 * SECOND)

    def test_laps_and_reset(self):
        watch = Stopwatch("Run")
        watch.lap(0)
        self.assertEqual(watch.laps, [])
        watch.toggle(0)
        for t in (15, 20, 30):
            watch.lap(t * SECOND)
        self.assertEqual(list(watch.lap_rows()), [
            (3, "", "00:00:10.00", "00:00:30.00"),
            (2, "Fastest", "00:00:05.00", "00:00:20.00"),
            (1, "Slowest", "00:00:15.00", "00:00:15.00"),
        ])
        watch.reset()
        self.assertEqual(watch.elapsed(45 * SECOND), 0)
        self.assertFalse(watch.laps)

    def test_adjust_preserves_run_state_and_splits(self):
        watch = Stopwatch("Study")
        watch.toggle(0)
        watch.lap(8 * SECOND)
        now = 3610 * SECOND
        watch.adjust(watch.elapsed(now) - 3600 * SECOND, now)
        watch.toggle(now + SECOND)
        self.assertEqual(watch.elapsed(now + 300), 11 * SECOND)
        watch.adjust(12 * SECOND, now + 2 * SECOND)
        self.assertFalse(watch.running)
        self.assertEqual(watch.laps, [8 * SECOND])

    def test_invalid_correction_is_atomic(self):
        watch = Stopwatch("Test")
        watch.toggle(0)
        watch.lap(100)
        watch.lap(200)
        with self.assertRaises(ValueError):
            watch.adjust(100, 300)
        with self.assertRaises(ValueError):
            watch.adjust(-1, 300, remove_later=True)
        self.assertEqual(watch.laps, [100, 200])
        self.assertEqual(watch.elapsed(300), 300)
        watch.adjust(100, 300, remove_later=True)
        self.assertEqual(watch.laps, [100])
        self.assertEqual(watch.elapsed(301), 101)

    def test_format_boundaries(self):
        self.assertEqual(format_time(SECOND - 1), "00:00:00.99")
        self.assertEqual(format_time(360000 * SECOND + CENTISECOND), "100:00:00.01")
