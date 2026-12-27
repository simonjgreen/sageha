"""Measure complete warm-ups from reported state, independent of entity enablement."""

import math
from dataclasses import dataclass


@dataclass
class WarmUp:
    progress: int | None = None
    last_duration: int | None = None
    _previous: str | None = None
    _started: float | None = None
    _start_temp: float | None = None
    _target: float | None = None

    def disconnect(self) -> None:
        """Do not time an interrupted cycle or infer its end."""
        self._started = self._start_temp = self._target = None
        self._previous = None
        self.progress = None

    def update(
        self, phase: str | None, current: float | None, target: float | None, now: float
    ) -> None:
        if phase != "warming":
            if phase == "ready" and self._started is not None:
                self.last_duration = round(now - self._started)
            self.disconnect()
            self._previous = phase
            if phase in ("ready", "asleep"):
                self.progress = 100 if phase == "ready" else 0
            return

        if self._previous == "asleep":
            self._started = now
        self._previous = phase
        if (
            current is None
            or target is None
            or not math.isfinite(current)
            or not math.isfinite(target)
        ):
            self.progress = None
            return
        if self._start_temp is None or target != self._target:
            self._start_temp, self._target = current, target
        if target <= self._start_temp:
            self.progress = None
            return
        fraction = (current - self._start_temp) / (target - self._start_temp)
        self.progress = min(99, max(0, round(100 * fraction)))
