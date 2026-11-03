"""Cyber Defense Center release 2: tabletop, threat hunting, self-improving detections, phishing screenshots."""

from cyber import release2 as r


def test_every_release2_story():
    assert [k for k, v in r.evaluate().items() if not v] == []


def test_hunt_refuses_unknown_columns():
    assert r.validate({"table": "logins", "filters": [["password", "eq", "x"]], "group_by": ""}) == ["column 'password' is not allowed"]


def test_screenshot_is_a_png(tmp_path):
    path = r.render_screenshot(r.EMAILS[0], tmp_path)
    assert path.read_bytes()[:4] == b"\x89PNG"
