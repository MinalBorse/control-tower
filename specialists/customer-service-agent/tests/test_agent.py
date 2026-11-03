"""The resolution agent against its planted stories."""

from csr.agent import decide, evaluate, handle


def test_every_planted_story():
    assert [k for k, v in evaluate().items() if not v] == []


def test_credit_approval_by_role():
    run = handle("CS-9204")
    run = decide(run, "approve", "agent")
    assert run["waiting"]                                   # the agent may not approve 1,500 EUR
    run = decide(run, "approve", "service lead")
    assert run["outcome"] == "resolved after approval" and "1,500 EUR" in run["reply"]
