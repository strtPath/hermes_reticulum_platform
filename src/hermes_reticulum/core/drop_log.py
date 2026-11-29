"""Rate-limited logging for inbound drops.

A dropped message is an operator signal and belongs at WARNING, but its volume
is attacker-controlled: any sender can produce unverified packets, each with a
source hash of their choosing (16 free bytes of header), and these lines are
written from the RNS transport thread where a slow sink stalls the event loop
for every peer.

Two bounds, because one is not enough:

* per source — repeats of the same hash are counted and reported on the next
  line instead of logged;
* per window overall — a rotating attacker who never repeats a hash would
  otherwise get one line per packet, which is the same flood with a bounded
  memory footprint. After ``MAX_LINES_PER_WINDOW`` lines the remaining drops
  are counted and summarised once when the window turns.

The source map is bounded as well: sources are attacker-chosen, so an
unbounded dict would be its own denial of service.
"""

import threading
import time
from collections import OrderedDict


class DropLogger:
    """One WARNING per source per window, inside an overall per-window budget."""

    WINDOW_SECONDS = 60.0
    MAX_SOURCES = 128          # per-source memory bound
    MAX_LINES_PER_WINDOW = 10  # aggregate line budget

    def __init__(
        self,
        logger,
        window=WINDOW_SECONDS,
        max_sources=MAX_SOURCES,
        max_lines=MAX_LINES_PER_WINDOW,
        clock=None,
    ):
        self._log = logger
        self._window = float(window)
        self._max_sources = max(1, int(max_sources))
        self._max_lines = max(1, int(max_lines))
        self._clock = clock if clock is not None else time.monotonic
        self._seen: OrderedDict = OrderedDict()  # source -> [window_start, suppressed]
        self._window_start = None
        self._lines = 0
        self._suppressed = 0
        self._suppressed_sources: OrderedDict = OrderedDict()
        self._lock = threading.Lock()

    def drop(self, source, reason) -> None:
        """Log a drop for ``source`` if the budget allows, else count it."""
        now = self._clock()
        emit = None
        summary = None
        with self._lock:
            if self._window_start is None or now - self._window_start >= self._window:
                if self._suppressed:
                    summary = (self._suppressed, len(self._suppressed_sources))
                self._window_start = now
                self._lines = 0
                self._suppressed = 0
                self._suppressed_sources.clear()

            entry = self._seen.get(source)
            first_in_window = entry is None or now - entry[0] >= self._window
            suppressed_before = 0
            if entry is None:
                while len(self._seen) >= self._max_sources:
                    self._seen.popitem(last=False)
                self._seen[source] = [now, 0]
            else:
                self._seen.move_to_end(source)
                if first_in_window:
                    suppressed_before = entry[1]
                    entry[0] = now
                    entry[1] = 0
                else:
                    entry[1] += 1

            if first_in_window:
                if self._lines < self._max_lines:
                    self._lines += 1
                    emit = (source, reason, suppressed_before)
                else:
                    self._suppressed += 1
                    while len(self._suppressed_sources) >= self._max_sources:
                        self._suppressed_sources.popitem(last=False)
                    self._suppressed_sources[source] = True

        if summary is not None:
            self._log.warning(
                "Suppressed %d more unverified-signature drops from %d distinct "
                "sources in the last %.0fs",
                summary[0],
                summary[1],
                self._window,
            )
        if emit is not None:
            self._emit(emit)

    def _emit(self, event) -> None:
        source, reason, suppressed_before = event
        if suppressed_before:
            self._log.warning(
                "Dropping LXMF with unverified signature from %s (%s; %d more "
                "in the last %.0fs)",
                source,
                reason,
                suppressed_before,
                self._window,
            )
        else:
            self._log.warning(
                "Dropping LXMF with unverified signature from %s (%s)",
                source,
                reason,
            )
