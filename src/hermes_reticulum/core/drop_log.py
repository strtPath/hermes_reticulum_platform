"""Rate-limited logging for inbound drops.

A dropped message is an operator signal and belongs at WARNING, but its volume
is attacker-controlled: any sender can produce unverified packets, each with a
source hash of their choosing, and these lines are written from the RNS
transport thread where a slow sink stalls the event loop for every peer.
So the signal is per source per window, carrying the number of lines it
suppressed; a flood costs one line a minute, not one line a packet.
"""

import threading
import time
from collections import OrderedDict


class DropLogger:
    """One WARNING per source per window, with a suppressed count.

    The entry map is bounded: sources are attacker-chosen, so an unbounded
    dict would be its own denial of service. The oldest entry is evicted when
    the bound is reached, which only means a loud source may earn a fresh
    line slightly sooner.
    """

    WINDOW_SECONDS = 60.0
    MAX_SOURCES = 128

    def __init__(self, logger, window=WINDOW_SECONDS, max_sources=MAX_SOURCES, clock=None):
        self._log = logger
        self._window = float(window)
        self._max_sources = int(max_sources)
        self._clock = clock if clock is not None else time.monotonic
        self._seen: OrderedDict = OrderedDict()  # source -> [window_start, suppressed]
        self._lock = threading.Lock()

    def drop(self, source, reason) -> None:
        """Log a drop for ``source`` unless one was logged this window."""
        now = self._clock()
        with self._lock:
            entry = self._seen.get(source)
            if entry is None:
                while len(self._seen) >= self._max_sources:
                    self._seen.popitem(last=False)
                self._seen[source] = [now, 0]
                log_now = (True, 0)
            else:
                self._seen.move_to_end(source)
                if now - entry[0] < self._window:
                    entry[1] += 1
                    log_now = (False, 0)
                else:
                    suppressed = entry[1]
                    entry[0] = now
                    entry[1] = 0
                    log_now = (True, suppressed)

        if not log_now[0]:
            return
        if log_now[1]:
            self._log.warning(
                "Dropping LXMF with unverified signature from %s (%s; %d more "
                "in the last %.0fs)",
                source,
                reason,
                log_now[1],
                self._window,
            )
        else:
            self._log.warning(
                "Dropping LXMF with unverified signature from %s (%s)",
                source,
                reason,
            )
