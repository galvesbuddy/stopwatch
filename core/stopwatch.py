"""Session-only stopwatch state. All timestamps and durations are nanoseconds."""

from dataclasses import dataclass, field

SECOND = 1_000_000_000
CENTISECOND = SECOND // 100


def format_time(ns: int) -> str:
    seconds, hundredths = divmod(ns // CENTISECOND, 100)
    minutes, seconds = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours:02}:{minutes:02}:{seconds:02}.{hundredths:02}"


@dataclass(eq=False)
class Stopwatch:
    title: str
    pinned: bool = True
    laps: list[int] = field(default_factory=list)
    _saved: int = 0
    _start: int | None = None

    @property
    def running(self) -> bool:
        return self._start is not None

    def elapsed(self, now: int) -> int:
        if self._start is None:
            return self._saved
        return self._saved + (now - self._start)

    def toggle(self, now: int) -> None:
        self._saved = self.elapsed(now)
        self._start = None if self.running else now

    def reset(self) -> None:
        self._saved = 0
        self._start = None
        self.laps.clear()

    def lap(self, now: int) -> None:
        if self.running:
            self.laps.append(self.elapsed(now))

    def adjust(self, target: int, now: int, *, remove_later=False) -> None:
        if target < 0:
            raise ValueError("Time cannot be negative.")
        if self.laps and self.laps[-1] > target:
            if not remove_later:
                raise ValueError("This change would remove completed laps.")
            self.laps[:] = [total for total in self.laps if total <= target]
        self._saved = target
        if self.running:
            self._start = now

    def lap_rows(self):
        if not self.laps:
            return
        durations = [end - start for start, end in zip([0] + self.laps, self.laps)]
        best, worst = min(durations), max(durations)
        for i in reversed(range(len(self.laps))):
            duration = durations[i]
            tag = ""
            if best != worst:
                if duration == best:
                    tag = "Fastest"
                elif duration == worst:
                    tag = "Slowest"
            yield i + 1, tag, format_time(duration), format_time(self.laps[i])
