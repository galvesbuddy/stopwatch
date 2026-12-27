"""Pixel scrolling for the main page, compact view, and lap tables."""

from PySide6.QtCore import QAbstractAnimation, Qt
from PySide6.QtWidgets import QScrollBar


class WheelMotion(QAbstractAnimation):
    """Each wheel impulse contributes velocity until it coasts to a stop."""

    def __init__(self, bar):
        super().__init__(bar)
        self.bar = bar
        self.impulses = []
        self.target = 0

    def duration(self):
        return 280

    def push(self, delta):
        current = self.bar.value()
        if self.state() == QAbstractAnimation.Running and (self.target - current) * delta > 0:
            # Preserve the age of each previous tick when restarting Qt's clock.
            elapsed = self.currentTime()
            self.impulses = [(age + elapsed, distance) for age, distance in self.impulses
                             if age + elapsed < self.duration()]
        else:
            self.impulses = []
            self.target = current
        end = max(self.bar.minimum(), min(self.bar.maximum(), self.target + delta))
        self.stop()
        if end == current:
            return
        if end != self.target:
            self.impulses.append((0, end - self.target))
            self.target = end
        self.start()

    def updateCurrentTime(self, ms):
        # Integrate linearly decaying speeds. The remaining travel is quadratic.
        remaining = sum(distance * max(0., 1 - (age + ms) / self.duration()) ** 2
                        for age, distance in self.impulses)
        self.bar.setValue(round(self.target - remaining))


class SmoothBar(QScrollBar):
    def __init__(self):
        super().__init__(Qt.Vertical)
        self.motion = WheelMotion(self)
        self.actionTriggered.connect(self.motion.stop)
        self.sliderPressed.connect(self.motion.stop)

    def hideEvent(self, event):
        self.motion.stop()
        super().hideEvent(event)

    def wheelEvent(self, event):
        if self.maximum() <= self.minimum():
            event.ignore()
            return
        event.accept()
        pixels = event.pixelDelta().y()
        if pixels:
            self.motion.stop()
            self.setValue(self.value() - pixels)
            return
        # One standard wheel detent is 120 angle units.
        delta = round(-event.angleDelta().y() * 100 / 120)
        if delta:
            self.motion.push(delta)
