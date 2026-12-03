"""Optimistic locking on dedup decisions.

Two reviewers can open the same duplicate group at the same time. Without a
version check the later write silently overwrites the earlier adjudication and
the audit trail stops matching what the reviewer saw. Every accepted write bumps
the version column of import_dedup_decision; a caller that sends a stale
expected_version gets 409 VERSION_CONFLICT instead of a silent overwrite.
"""

from __future__ import annotations

from .seed import seed


def _put(client, batch_id: str, group_id: str, body: dict):
    return client.put(
        f"/api/imports/{batch_id}/dedup-groups/{group_id}/decision",
        json=body,
        headers={"X-Actor": "reviewer-demo"},
    )


def _view(client, batch_id: str, group_id: str) -> dict:
    groups = client.get(f"/api/imports/{batch_id}/dedup-groups").json()["groups"]
    return next(g for g in groups if g["group_id"] == group_id)


def test_first_decision_declares_version_zero(client, session):
    data = seed(session)
    resp = _put(
        client,
        data["batch_id"],
        data["groups"]["g4"],
        {"decision": "distinct", "expected_version": 0},
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["version"] == 1
    assert _view(client, data["batch_id"], data["groups"]["g4"])["version"] == 1


def test_stale_expected_version_is_rejected(client, session):
    data = seed(session)
    batch_id, group_id = data["batch_id"], data["groups"]["g4"]

    first = _put(client, batch_id, group_id, {"decision": "distinct", "expected_version": 0})
    assert first.status_code == 200, first.text
    assert first.json()["version"] == 1

    # The second reviewer still holds the pre-write state (version 0) on screen.
    stale = _put(client, batch_id, group_id, {"decision": "defer", "expected_version": 0})
    assert stale.status_code == 409, stale.text
    assert stale.json()["detail"]["code"] == "VERSION_CONFLICT"

    view = _view(client, batch_id, group_id)
    assert view["decision"] == "distinct"
    assert view["version"] == 1


def test_update_with_current_version_bumps_version(client, session):
    data = seed(session)
    batch_id, group_id = data["batch_id"], data["groups"]["g2"]
    master = data["rows"]["g2_a"]

    first = _put(client, batch_id, group_id, {"decision": "defer", "expected_version": 0})
    assert first.status_code == 200, first.text

    second = _put(
        client,
        batch_id,
        group_id,
        {
            "decision": "merge",
            "master_ref": master,
            "field_choices": {"contact_name": data["rows"]["g2_b"]},
            "expected_version": 1,
        },
    )
    assert second.status_code == 200, second.text
    assert second.json()["version"] == 2
    assert second.json()["decision"] == "merge"


def test_only_one_of_two_racing_reviewers_wins(client, session):
    data = seed(session)
    batch_id, group_id = data["batch_id"], data["groups"]["g3"]
    master = data["rows"]["g3_a"]

    opened = _put(client, batch_id, group_id, {"decision": "defer", "expected_version": 0})
    assert opened.status_code == 200, opened.text

    # Both reviewers read version 1, then write with the same expected_version.
    winner = _put(client, batch_id, group_id, {"decision": "distinct", "expected_version": 1})
    loser = _put(
        client,
        batch_id,
        group_id,
        {"decision": "merge", "master_ref": master, "expected_version": 1},
    )
    assert winner.status_code == 200, winner.text
    assert loser.status_code == 409, loser.text
    assert loser.json()["detail"]["code"] == "VERSION_CONFLICT"

    view = _view(client, batch_id, group_id)
    assert view["decision"] == "distinct"
    assert view["version"] == 2


def test_expected_version_ahead_of_server_is_rejected(client, session):
    data = seed(session)
    batch_id, group_id = data["batch_id"], data["groups"]["g4"]

    resp = _put(client, batch_id, group_id, {"decision": "defer", "expected_version": 3})
    assert resp.status_code == 409, resp.text
    assert resp.json()["detail"]["code"] == "VERSION_CONFLICT"


def test_omitted_version_keeps_last_write_wins(client, session):
    """Backwards compatibility for callers that predate the lock."""

    data = seed(session)
    batch_id, group_id = data["batch_id"], data["groups"]["g4"]

    first = _put(client, batch_id, group_id, {"decision": "defer"})
    second = _put(client, batch_id, group_id, {"decision": "distinct"})
    assert first.status_code == 200 and second.status_code == 200
    assert second.json()["decision"] == "distinct"
    assert second.json()["version"] == 2
