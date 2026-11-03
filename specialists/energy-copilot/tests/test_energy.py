"""energy copilot against its planted stories."""

from energy import analytics as a


def test_every_planted_story():
    assert [k for k, v in a.evaluate().items() if not v] == []
