from datetime import UTC, datetime, timedelta

from app.services import tender_lifecycle
from tests.helpers import PUBLISH_BODY, tender_payload


def create(client, **kw):
    r = client.post("/tenders", json=tender_payload(**kw))
    assert r.status_code == 201, r.text
    return r.json()


def test_create_publish_list_cancel(client):
    t = create(client)
    assert t["status"] == "draft"
    assert [m["position"] for m in t["milestones"]] == [0, 1]

    r = client.post(f"/tenders/{t['id']}/publish", json=PUBLISH_BODY)
    assert r.status_code == 200
    assert r.json()["status"] == "open"
    assert r.json()["escrow_tx"] == "aa" * 32

    assert [x["id"] for x in client.get("/tenders", params={"status": "open"}).json()] == [t["id"]]
    assert client.get("/tenders", params={"status": "draft"}).json() == []

    r = client.post(f"/tenders/{t['id']}/cancel")
    assert r.status_code == 200 and r.json()["status"] == "cancelled"


def test_list_is_newest_first_and_filters_category(client):
    a = create(client, category="works")
    b = create(client, category="it")
    ids = [x["id"] for x in client.get("/tenders").json()]
    assert ids == [b["id"], a["id"]]
    assert [x["id"] for x in client.get("/tenders", params={"category": "it"}).json()] == [b["id"]]
    assert len(client.get("/tenders", params={"limit": 1}).json()) == 1


def test_publish_twice_is_409(client):
    t = create(client)
    client.post(f"/tenders/{t['id']}/publish", json=PUBLISH_BODY)
    r = client.post(f"/tenders/{t['id']}/publish", json=PUBLISH_BODY)
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "illegal_transition"


def test_cancel_rules(client, make_tender):
    t = create(client)
    assert client.post(f"/tenders/{t['id']}/cancel").status_code == 200
    assert client.post(f"/tenders/{t['id']}/cancel").status_code == 409  # already cancelled
    for status in ("reveal", "awarded", "completed"):
        other = make_tender(status)
        assert client.post(f"/tenders/{other.id}/cancel").status_code == 409, status


def test_edits_only_in_draft(client, make_tender):
    t = create(client)
    r = client.patch(f"/tenders/{t['id']}", json={"title": "New title"})
    assert r.status_code == 200 and r.json()["title"] == "New title"

    client.post(f"/tenders/{t['id']}/publish", json=PUBLISH_BODY)
    r = client.patch(f"/tenders/{t['id']}", json={"title": "Again"})
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "not_editable"


def test_patch_budget_needs_matching_milestones(client):
    t = create(client)
    r = client.patch(f"/tenders/{t['id']}", json={"budget_lovelace": 5_000_000})
    assert r.status_code == 422
    r = client.patch(
        f"/tenders/{t['id']}",
        json={"budget_lovelace": 5_000_000, "milestones": [{"amount_lovelace": 5_000_000}]},
    )
    assert r.status_code == 200
    assert [m["amount_lovelace"] for m in r.json()["milestones"]] == [5_000_000]


def test_patch_rejects_deadline_order(client):
    t = create(client)
    r = client.patch(f"/tenders/{t['id']}", json={"reveal_end": "2000-01-01T00:00:00Z"})
    assert r.status_code == 422


def test_illegal_transitions_in_service(make_tender):
    import pytest

    from app.core.errors import AppError

    for old, new in [
        ("draft", "reveal"),
        ("open", "awarded"),
        ("reveal", "cancelled"),
        ("awarded", "cancelled"),
        ("completed", "open"),
        ("cancelled", "open"),
    ]:
        tender = make_tender(old)
        with pytest.raises(AppError) as exc:
            tender_lifecycle.transition(tender, new)
        assert exc.value.status_code == 409


def test_open_moves_to_reveal_when_bidding_ends(db, make_tender):
    due = make_tender("open", bidding_in_h=-1, reveal_in_h=24)
    not_due = make_tender("open", bidding_in_h=5, reveal_in_h=24)
    draft = make_tender("draft", bidding_in_h=-1, reveal_in_h=24)
    moved = tender_lifecycle.advance_open_tenders(db, datetime.now(UTC))
    assert moved == [due.id]
    db.expire_all()
    assert db.get(type(due), due.id).status == "reveal"
    assert db.get(type(due), not_due.id).status == "open"
    assert db.get(type(due), draft.id).status == "draft"
    assert tender_lifecycle.advance_open_tenders(db, datetime.now(UTC)) == []  # twice is safe


def test_milestones_flow_and_completion(client, make_tender):
    t = make_tender("awarded")
    base = f"/tenders/{t.id}/milestones"
    assert client.post(f"{base}/1/approve").status_code == 409  # previous not approved
    assert client.post(f"{base}/0/released", json={"release_tx": "ee" * 32}).status_code == 409
    assert client.post(f"{base}/0/approve").json()["status"] == "approved"
    assert client.post(f"{base}/0/approve").status_code == 200  # idempotent
    r = client.post(f"{base}/0/released", json={"release_tx": "ee" * 32})
    assert r.status_code == 200 and r.json()["status"] == "released"
    assert client.get(f"/tenders/{t.id}").json()["status"] == "awarded"

    assert client.post(f"{base}/1/approve").status_code == 200
    r = client.post(f"{base}/1/released", json={"release_tx": "ff" * 32})
    assert r.status_code == 200
    assert client.get(f"/tenders/{t.id}").json()["status"] == "completed"
    events = client.get(f"/tenders/{t.id}/events").json()
    assert {e["event_type"] for e in events} == {"milestone_released"}

    # same tx again is idempotent, a different tx is refused
    assert client.post(f"{base}/1/released", json={"release_tx": "ff" * 32}).status_code == 200
    assert client.post(f"{base}/1/released", json={"release_tx": "dd" * 32}).status_code == 409


def test_milestone_actions_need_awarded_tender(client, make_tender):
    t = make_tender("open")
    assert client.post(f"/tenders/{t.id}/milestones/0/approve").status_code == 409
    assert client.post(f"/tenders/{t.id}/milestones/9/approve").status_code == 404


def test_bidding_end_is_utc_aware(client):
    t = create(client, bidding_end="2030-01-01T00:00:00", reveal_end="2030-01-02T00:00:00")
    assert datetime.fromisoformat(t["bidding_end"]).utcoffset() == timedelta(0)
