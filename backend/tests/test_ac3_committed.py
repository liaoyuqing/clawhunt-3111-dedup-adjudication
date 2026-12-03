"""AC3: once the batch is committed, changing a decision returns 409."""

from __future__ import annotations

from .seed import seed


def test_committed_batch_decision_conflict(client, session):
    data = seed(session)
    bid = data["committed_batch_id"]
    gid = data["groups"]["gc"]

    resp = client.put(
        f"/api/imports/{bid}/dedup-groups/{gid}/decision",
        json={"decision": "defer"},
        headers={"X-Actor": "reviewer-demo"},
    )
    assert resp.status_code == 409, resp.text
    assert resp.json()["detail"]["code"] == "BATCH_COMMITTED"


def test_staged_batch_can_be_decided_then_locked(client, session):
    data = seed(session)
    bid = data["batch_id"]
    gid = data["groups"]["g4"]

    ok = client.put(
        f"/api/imports/{bid}/dedup-groups/{gid}/decision",
        json={"decision": "distinct"},
        headers={"X-Actor": "reviewer-demo"},
    )
    assert ok.status_code == 200, ok.text

    prev = client.post(f"/api/imports/{bid}/preview")
    assert prev.status_code == 200, prev.text

    commit = client.post(f"/api/imports/{bid}/commit")
    assert commit.status_code == 200, commit.text
    assert commit.json()["batch_status"] == "committed"

    locked = client.put(
        f"/api/imports/{bid}/dedup-groups/{gid}/decision",
        json={"decision": "merge", "master_ref": data["rows"]["g4_a"]},
        headers={"X-Actor": "reviewer-demo"},
    )
    assert locked.status_code == 409, locked.text
