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
  memory footprint. After ``MAX_LINES_PER_WINDOW`` drop lines the rest are
  counted, and the total is carried by the first drop of the next window.

Every suppressed packet is counted, not every suppressed source: the number in
the summary is the number of packets the operator did not see. The distinct
source count is capped by ``MAX_SOURCES`` and says "at least" when it is, so a
measured-looking number is never quietly a ceiling.

The source map is bounded as well: sources are attacker-chosen, so an
unbounded dict would be its own denial of service.
"""

import threading
import time
from collections import OrderedDict

# LXMF's LXMessage.unverified_reason values. Spelled here rather than imported
# so this module stays free of the stack (tests/scripts/check_imports.py).
_REASON_LABELS = {1: "SOURCE_UNKNOWN", 2: "SIGNATURE_INVALID"}


class DropLogger:
    """One drop line per source per window, inside an overall per-window budget."""

    WINDOW_SECONDS = 60.0
    MAX_SOURCES = 128          # per-source memory bound
    MAX_LINES_PER_WINDOW = 10  # aggregate line budget, per logger instance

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
        # source -> [window_start, repeats, had_a_line_this_window]
        self._seen: OrderedDict = OrderedDict()
        self._window_start = None
        self._lines = 0
        self._suppressed = 0
        self._suppressed_sources: OrderedDict = OrderedDict()
        self._sources_capped = False
        self._lock = threading.Lock()

    @staticmethod
    def _source_label(source) -> str:
        """One spelling for every inbound path: lowercase hex, or 'unknown'.

        The plugin and the bridge used to format this themselves and drifted
        (empty string vs None); an operator greps one string across both logs.
        """
        if isinstance(source, (bytes, bytearray)):
            return source.hex() if source else "unknown"
        if source is None or source == "":
            return "unknown"
        return str(source)

    @staticmethod
    def _reason_label(reason) -> str:
        return _REASON_LABELS.get(reason, str(reason))

    def drop(self, source, reason) -> None:
        """Log a drop for ``source`` if the budget allows, else count it."""
        label = self._source_label(source)
        reason_label = self._reason_label(reason)
        now = self._clock()
        emit = None
        summary = None
        with self._lock:
            if self._window_start is None or now - self._window_start >= self._window:
                if self._suppressed:
                    summary = (
                        self._suppressed,
                        len(self._suppressed_sources),
                        self._sources_capped,
                    )
                self._window_start = now
                self._lines = 0
                self._suppressed = 0
                self._suppressed_sources.clear()
                self._sources_capped = False

            entry = self._seen.get(label)
            first_in_window = entry is None or now - entry[0] >= self._window
            suppressed_before = 0
            if entry is None:
                while len(self._seen) >= self._max_sources:
                    self._seen.popitem(last=False)
                entry = [now, 0, False]
                self._seen[label] = entry
            else:
                self._seen.move_to_end(label)

            if first_in_window:
                suppressed_before = entry[1]
                entry[0] = now
                entry[1] = 0
                entry[2] = False
            else:
                entry[1] += 1

            if first_in_window and self._lines < self._max_lines:
                self._lines += 1
                entry[2] = True
                emit = (label, reason_label, suppressed_before)
            else:
                # Every packet the operator will not see, counted once each,
                # and its source counted with it: repeats of a source that did
                # get a line are still suppressed packets, so their source is
                # still one of the sources the summary is talking about.
                self._suppressed += 1
                self._note_suppressed_source(label)

        if summary is not None:
            self._emit_summary(summary)
        if emit is not None:
            self._emit(emit)

    def _note_suppressed_source(self, label) -> None:
        if len(self._suppressed_sources) >= self._max_sources:
            self._sources_capped = True
            return
        self._suppressed_sources[label] = True

    def _emit_summary(self, summary) -> None:
        suppressed, sources, capped = summary
        self._log.warning(
            "Suppressed %d more unverified-signature drop%s from %s%d distinct "
            "source%s in the last %.0fs",
            suppressed,
            "" if suppressed == 1 else "s",
            "at least " if capped else "",
            sources,
            "" if sources == 1 else "s",
            self._window,
        )

    def _emit(self, event) -> None:
        label, reason_label, suppressed_before = event
        if suppressed_before:
            self._log.warning(
                "Dropping LXMF with unverified signature from %s (%s; %d more "
                "in the last %.0fs)",
                label,
                reason_label,
                suppressed_before,
                self._window,
            )
        else:
            self._log.warning(
                "Dropping LXMF with unverified signature from %s (%s)",
                label,
                reason_label,
            )
