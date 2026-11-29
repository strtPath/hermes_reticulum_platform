"""The drop logger: one line per source per window, and a bounded map.

Dropped-message lines are an operator signal (they explain why an allowlisted
client is being refused), but the volume is attacker-controlled and they are
written from the RNS transport thread. These tests pin both halves of that
bargain: the first drop is always visible, and a flood costs one line a
minute per source without growing memory on attacker-chosen hashes.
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


def _logger(window=60.0, max_sources=128):
    recorder = _Recorder()
    clock = _Clock()
    log = DropLogger(recorder, window=window, max_sources=max_sources, clock=clock)
    return log, recorder, clock


def test_first_drop_is_logged_immediately_with_hash_and_reason():
    log, rec, _ = _logger()
    log.drop("a" * 32, 2)
    assert len(rec.lines) == 1
    assert "a" * 32 in rec.lines[0]
    assert "unverified signature" in rec.lines[0]
    assert "(2)" in rec.lines[0]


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
    assert len(rec.lines) == 2
    assert "9 more" in rec.lines[1]


def test_each_source_gets_its_own_line():
    log, rec, _ = _logger()
    for i in range(10):
        log.drop(f"{i:032x}", 2)
    assert len(rec.lines) == 10


def test_map_is_bounded_under_a_flood_of_distinct_hashes():
    log, rec, _ = _logger(max_sources=8)
    for i in range(500):
        log.drop(f"{i:032x}", 2)
    assert len(log._seen) <= 8
    assert isinstance(log._seen, OrderedDict)
    # The eviction must not silence the newest sources.
    assert f"{499:032x}" in log._seen


def test_sources_are_tracked_independently_of_reason():
    """One source sending two kinds of unverified packet is still one source."""
    log, rec, _ = _logger()
    log.drop("a" * 32, 1)
    log.drop("a" * 32, 2)
    assert len(rec.lines) == 1
