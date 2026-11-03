"""Supply Chain Tower release 2: live news pipeline, outreach, working capital, conflict minerals."""

from scrt import release2 as r


def test_every_release2_story():
    assert [k for k, v in r.evaluate().items() if not v] == []


def test_live_items_need_a_second_source():
    lone = r.verify_external([{"title": "Rumour about Elbe Steel", "outlet": "Blog", "date": "2026-11-02", "mentioned_name": "Elbe Steel", "country": "DE", "topic": "fire"}])
    assert lone["status"].iloc[0] == "unconfirmed"
