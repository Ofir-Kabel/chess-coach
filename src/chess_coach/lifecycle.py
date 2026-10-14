"""Decides when a launcher-started server should stop because its browser window is gone."""

import time
from collections.abc import Callable

GRACE_SECONDS = 15.0  # after the page says it is closing; a reload sends a heartbeat within this
STALE_SECONDS = 120.0  # no heartbeat at all (browser crashed or was killed)
NEVER_OPENED_SECONDS = 120.0  # nothing ever connected after startup


class Lifecycle:
    def __init__(
        self,
        busy: Callable[[], bool],
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.busy = busy
        self.clock = clock
        self.started = clock()
        self.last_beat: float | None = None
        self.closing_at: float | None = None

    def beat(self) -> None:
        self.last_beat = self.clock()
        self.closing_at = None

    def closing(self) -> None:
        self.closing_at = self.clock()

    def should_exit(self) -> bool:
        if self.busy():  # never cut off a running analysis
            return False
        now = self.clock()
        if self.last_beat is None:
            return now - self.started >= NEVER_OPENED_SECONDS
        if self.closing_at is not None and now - self.closing_at >= GRACE_SECONDS:
            return True
        return now - self.last_beat >= STALE_SECONDS
