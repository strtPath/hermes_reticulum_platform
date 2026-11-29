"""The drop logger: bounded lines AND bounded memory under a real flood.

Dropped-message lines are an operator signal (they explain why an allowlisted
client is being refused), but the volume is attacker-controlled and they are
written from the RNS transport thread. These tests pin both bounds, because
either one alone is a lie: per-source throttling alone still gives a rotating
attacker one line per packet, and a bounded map alone bounds memory while the
sink fills.
"""
import os
import sys
from collections import OrderedDict

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from hermes_reticulum.core.drop_log import DropLogger


class _Recorder:
    def __init__(self):
        self.lines = []

    def warning(self, fmt, *args):
        self.lines.append(fmt % args)


class _Clock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now


def _logger(window=60.0, max_sources=None, max_lines=None):
    """Omitted bounds fall through to the production defaults.

    The flood tests assert against ``DropLogger.MAX_LINES_PER_WINDOW`` *and*
    against a magnitude cap, so raising the shipped budget fails them instead
    of moving the goalposts with the code.
    """
    recorder = _Recorder()
    clock = _Clock()
    kwargs = {}
    if max_sources is not None:
        kwargs["max_sources"] = max_sources
    if max_lines is not None:
        kwargs["max_lines"] = max_lines
    log = DropLogger(recorder, window=window, clock=clock, **kwargs)
    return log, recorder, clock


def test_first_drop_is_logged_immediately_with_hash_and_reason():
    log, rec, _ = _logger()
    log.drop("a" * 32, 2)
    assert len(rec.lines) == 1
    assert "a" * 32 in rec.lines[0]
    assert "unverified signature" in rec.lines[0]
    assert "SIGNATURE_INVALID" in rec.lines[0]


def test_a_missing_source_hash_reads_the_same_on_both_paths():
    """The plugin and the bridge used to print '' and 'None' for the same gap."""
    first, rec_a, _ = _logger()
    first.drop(None, 2)
    second, rec_b, _ = _logger()
    second.drop(b"", 2)
    assert " from unknown " in rec_a.lines[0], rec_a.lines
    assert " from unknown " in rec_b.lines[0], rec_b.lines


def test_repeats_inside_the_window_are_counted_not_logged():
    log, rec, clock = _logger()
    for _ in range(50):
        log.drop("a" * 32, 2)
        clock.now += 0.5
    assert len(rec.lines) == 1


def test_the_suppressed_count_appears_once_the_window_turns():
    log, rec, clock = _logger(window=60.0)
    log.drop("a" * 32, 2)          # line 1
    for _ in range(9):
        clock.now += 5.0
        log.drop("a" * 32, 2)      # suppressed, counted
    clock.now += 60.0
    log.drop("a" * 32, 2)          # window turned: reports the 9
    assert len(rec.lines) == 3
    assert any(line.startswith("Suppressed 9 more") for line in rec.lines)
    assert "9 more" in rec.lines[-1]


def test_each_source_gets_its_own_line_within_the_budget():
    log, rec, _ = _logger()
    for i in range(5):
        log.drop(f"{i:032x}", 2)
    assert len(rec.lines) == 5


def test_rotating_hashes_cannot_exceed_the_line_budget():
    """The attack the per-source window alone does not stop.

    A sender varies the 16 free header bytes it controls, so no source ever
    repeats. Memory stays bounded either way; the point here is that the log
    does too.
    """
    log, rec, _ = _logger()
    for i in range(5_000):
        log.drop(f"{i:032x}", 2)
    assert len(rec.lines) == DropLogger.MAX_LINES_PER_WINDOW
    assert log._lines == DropLogger.MAX_LINES_PER_WINDOW
    # The equality alone is magnitude-blind: raising the constant to 5,000
    # would satisfy it while the docs still promise ten. The ceiling is the
    # operator promise, so it is pinned here too.
    assert DropLogger.MAX_LINES_PER_WINDOW <= 20, "the budget is the operator promise"


def test_map_is_bounded_under_a_flood_of_distinct_hashes():
    log, rec, _ = _logger(max_sources=8)
    for i in range(500):
        log.drop(f"{i:032x}", 2)
    assert len(log._seen) <= 8
    assert isinstance(log._seen, OrderedDict)
    # The eviction must not silence the newest sources.
    assert f"{499:032x}" in log._seen


def test_a_flood_is_reported_to_the_operator_when_the_window_turns():
    """Silently dropping the lines would hide the flood from the operator."""
    log, rec, clock = _logger(max_lines=3)
    for i in range(20):
        log.drop(f"{i:032x}", 2)
    assert len(rec.lines) == 3

    clock.now += 60.0
    log.drop(f"{99:032x}", 2)      # turns the window: summary + this line
    summaries = [line for line in rec.lines if line.startswith("Suppressed")]
    assert len(summaries) == 1, rec.lines
    assert "Suppressed 17 more" in summaries[0]
    assert "17 distinct sources" in summaries[0]


def test_the_summary_counts_packets_not_source_windows():
    """5,000 packets from one suppressed hash must not read as one drop.

    The per-source repeat counter never reaches the summary when the budget
    stays saturated, so the suppressed total has to count packets.
    """
    log, rec, clock = _logger(max_lines=1)
    log.drop("a" * 32, 2)                       # the one line this window allows
    for _ in range(5_000):
        log.drop("b" * 32, 2)                   # same source, never logged
    clock.now += 60.0
    log.drop("c" * 32, 2)                       # turns the window

    summaries = [line for line in rec.lines if line.startswith("Suppressed")]
    assert len(summaries) == 1, rec.lines
    assert "Suppressed 5000 more" in summaries[0], summaries
    assert "1 distinct source" in summaries[0]


def test_a_retrying_peer_is_one_distinct_source_not_zero():
    """The common case, not the exotic one: one allowlisted peer retrying.

    Its first drop gets a line, so the repeats are the only suppressed
    packets — and the source must still be named, or the line reads
    "49 drops from 0 distinct sources".
    """
    log, rec, clock = _logger()
    log.drop("d" * 32, 2)
    for _ in range(49):
        log.drop("d" * 32, 2)
    clock.now += 60.0
    log.drop("d" * 32, 2)

    summaries = [line for line in rec.lines if line.startswith("Suppressed")]
    assert len(summaries) == 1, rec.lines
    assert "Suppressed 49 more" in summaries[0]
    assert "1 distinct source" in summaries[0], summaries


def test_the_summary_says_at_least_when_the_source_map_is_capped():
    """A cap printed as an exact number understates the attack."""
    log, rec, clock = _logger(max_lines=1, max_sources=8)
    log.drop("a" * 32, 2)
    for i in range(5_000):
        log.drop(f"{i:032x}", 2)                # all distinct, all suppressed
    clock.now += 60.0
    log.drop("f" * 32, 2)

    summaries = [line for line in rec.lines if line.startswith("Suppressed")]
    assert len(summaries) == 1, rec.lines
    assert "Suppressed 5000 more" in summaries[0]
    assert "at least 8 distinct sources" in summaries[0], summaries


def test_sources_are_tracked_independently_of_reason():
    """One source sending two kinds of unverified packet is still one source."""
    log, rec, _ = _logger()
    log.drop("a" * 32, 1)
    log.drop("a" * 32, 2)
    assert len(rec.lines) == 1


def test_zero_bounds_do_not_raise():
    """max_sources=0 would have called popitem() on an empty map."""
    log, rec, _ = _logger(max_sources=0, max_lines=0)
    for i in range(5):
        log.drop(f"{i:032x}", 2)
    assert len(rec.lines) == 1
    assert len(log._seen) == 1
