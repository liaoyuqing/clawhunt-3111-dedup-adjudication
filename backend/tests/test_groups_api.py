"""GET /dedup-groups: filtering, member fields, level-1 read only semantics."""

from __future__ import annotations

from .seed import seed


def test_list_groups_and_member_fields(client, session):
    data = seed(session)
    bid = data["batch_id"]

    resp = client.get(f"/api/imports/{bid}/dedup-groups")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["total"] == 4
    assert body["decided_count"] == 0
    # Undecided first: order begins with level 1 then the level-2 groups.
    for g in body["groups"]:
        assert "members" in g and len(g["members"]) == 2
        fields = g["members"][0]["fields"]
        assert "company_name" in fields and "credit_code" in fields
    assert body["groups"][0]["level"] == 1


def test_filter_by_level_and_decided(client, session):
    data = seed(session)
    bid = data["batch_id"]
    gid = data["groups"]["g3"]

    only_level1 = client.get(f"/api/imports/{bid}/dedup-groups", params={"level": 1}).json()
    assert only_level1["total"] == 1
    assert only_level1["groups"][0]["read_only"] is True

    client.put(
        f"/api/imports/{bid}/dedup-groups/{gid}/decision",
        json={"decision": "defer"},
        headers={"X-Actor": "reviewer-demo"},
    )
    decided_only = client.get(f"/api/imports/{bid}/dedup-groups", params={"decided": "true"}).json()
    assert decided_only["total"] == 1
    undecided_only = client.get(f"/api/imports/{bid}/dedup-groups", params={"decided": "false"}).json()
    assert undecided_only["total"] == 3


def test_level1_is_read_only(client, session):
    data = seed(session)
    bid = data["batch_id"]
    gid = data["groups"]["g1"]
    resp = client.put(
        f"/api/imports/{bid}/dedup-groups/{gid}/decision",
        json={"decision": "defer"},
        headers={"X-Actor": "reviewer-demo"},
    )
    assert resp.status_code == 409, resp.text
    assert resp.json()["detail"]["code"] == "GROUP_READ_ONLY"


def test_merge_requires_valid_master(client, session):
    data = seed(session)
    bid = data["batch_id"]
    gid = data["groups"]["g2"]
    bad = client.put(
        f"/api/imports/{bid}/dedup-groups/{gid}/decision",
        json={"decision": "merge", "master_ref": "not-a-row"},
        headers={"X-Actor": "reviewer-demo"},
    )
    assert bad.status_code == 422
    assert bad.json()["detail"]["code"] == "MASTER_REF_NOT_IN_GROUP"
