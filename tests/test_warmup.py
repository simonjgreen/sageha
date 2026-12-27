"""Progress is distinct from actual readiness."""

import pytest

from custom_components.sagecoffee.warmup import WarmUp


@pytest.mark.parametrize("start", [23, 85])
def test_cycle(start):
    w = WarmUp()
    w.update("asleep", None, None, 0)
    w.update("warming", start, 95, 10)
    assert w.progress == 0
    w.update("warming", (95 + start) / 2, 95, 20)
    assert w.progress == 50
    w.update("warming", 96, 95, 30)
    assert w.progress == 99
    w.update("ready", 94, 95, 40)
    assert (w.progress, w.last_duration) == (100, 30)
    w.update("ready", 94, 95, 41)
    w.update("warming", None, None, 42)
    assert w.progress is None
    w.update("asleep", None, None, 50)
    assert (w.progress, w.last_duration) == (0, 30)


def test_discontinuous():
    w = WarmUp()
    w.update("warming", 40, 93, 10)
    w.update("ready", 93, 93, 12)
    assert w.last_duration is None
    w.update("asleep", None, None, 13)
    w.update("warming", 30, 93, 14)
    w.update("warming", 29, 93, 15)
    assert w.progress == 0
    w.update("warming", 40, 90, 16)
    assert w.progress == 0
    w.disconnect()
    w.update("ready", 90, 90, 18)
    assert w.last_duration is None
