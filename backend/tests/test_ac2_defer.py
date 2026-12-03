"""AC2: a deferred group's rows become DEDUP_PENDING after preview."""

from __future__ import annotations

from .seed import seed


def test_defer_marks_rows_dedup_pending(client, session):
    data = seed(session)
    bid = data["batch_id"]
    gid = data["groups"]["g3"]

    resp = client.put(
        f"/api/imports/{bid}/dedup-groups/{gid}/decision",
        json={"decision": "defer"},
        headers={"X-Actor": "reviewer-demo"},
    )
    assert resp.status_code == 200, resp.text

    prev = client.post(f"/api/imports/{bid}/preview")
    assert prev.status_code == 200, prev.text
    assert prev.json()["deferred_rows"] >= 2

    rows = client.get(f"/api/imports/{bid}/rows").json()
    group_rows = [r for r in rows if r["group_key"] == "g-defer"]
    assert len(group_rows) == 2
    for row in group_rows:
        assert row["row_status"] == "error"
        assert row["error_code"] == "DEDUP_PENDING"
