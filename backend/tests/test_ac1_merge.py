"""AC1: after a merge decision and a fresh preview, every row in the group
points its target_id at the master record."""

from __future__ import annotations

from .seed import seed


def test_merge_points_all_rows_to_master(client, session):
    data = seed(session)
    bid = data["batch_id"]
    gid = data["groups"]["g2"]
    master = data["rows"]["g2_a"]

    # Choose master = g2_a, pick company_name/phone from g2_a but contact_name from g2_b.
    resp = client.put(
        f"/api/imports/{bid}/dedup-groups/{gid}/decision",
        json={
            "decision": "merge",
            "master_ref": master,
            "field_choices": {
                "contact_name": data["rows"]["g2_b"],
                "phone": master,
            },
        },
        headers={"X-Actor": "reviewer-demo"},
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["decision"] == "merge"

    # A fresh preview applies pending decisions.
    prev = client.post(f"/api/imports/{bid}/preview")
    assert prev.status_code == 200, prev.text
    assert prev.json()["merged_rows"] >= 2

    rows = client.get(f"/api/imports/{bid}/rows").json()
    group_rows = [r for r in rows if r["group_key"] == "g-merge"]
    assert len(group_rows) == 2
    for row in group_rows:
        assert row["target_id"] == master

    # field_choices resolution: the master row now carries per-field chosen values.
    master_row = next(r for r in rows if r["id"] == master)
    # company_name kept from master (g2_a)
    assert master_row["company_name"] == "远航科技有限公司"
    # contact_name taken from g2_b via field_choices
    assert master_row["contact_name"] == "李肆"
    # phone stays the master's own value
    assert master_row["phone"] == "13800000011"
