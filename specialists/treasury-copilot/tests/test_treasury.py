"""treasury copilot against its planted stories."""

from treasury import analytics as a


def test_every_planted_story():
    assert [k for k, v in a.evaluate().items() if not v] == []
