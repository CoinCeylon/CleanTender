import pytest

from tests.helpers import PUBLISH_BODY, tender_payload


def test_error_format_for_validation(client):
    r = client.post("/tenders", json=tender_payload(title="x"))
    assert r.status_code == 422
    body = r.json()
    assert set(body) == {"error"}
    assert set(body["error"]) == {"code", "message"}
    assert body["error"]["code"] == "validation_error"


def test_error_format_for_404_and_405(client):
    r = client.get("/tenders/999")
    assert r.status_code == 404
    assert r.json() == {"error": {"code": "not_found", "message": "Tender not found"}}
    assert client.delete("/tenders/1").json()["error"]["code"] == "method_not_allowed"


@pytest.mark.parametrize(
    "overrides",
    [
        {"reveal_end": "2000-01-01T00:00:00Z"},  # before bidding_end
        {"budget_lovelace": 0},
        {"budget_lovelace": -5},
        {"budget_lovelace": 9_000_000},  # milestones add up to 10_000_000
        {"milestones": []},
        {"milestones": [{"amount_lovelace": 0}, {"amount_lovelace": 10_000_000}]},
        {"buyer_key_hash": "ab" * 27},  # 54 chars
        {"auditor_key_hash": "zz" * 28},  # not hex
        {"unknown_field": 1},
    ],
)
def test_create_rejects_bad_input(client, overrides):
    r = client.post("/tenders", json=tender_payload(**overrides))
    assert r.status_code == 422, overrides


def test_key_hashes_are_lowercased(client):
    r = client.post("/tenders", json=tender_payload(buyer_key_hash="AB" * 28))
    assert r.json()["buyer_key_hash"] == "ab" * 28


@pytest.mark.parametrize(
    "body",
    [
        {**PUBLISH_BODY, "escrow_tx": "aa" * 31},
        {**PUBLISH_BODY, "midnight_contract": "gg" * 32},
        {"escrow_tx": PUBLISH_BODY["escrow_tx"]},
    ],
)
def test_publish_validates_hex(client, body):
    t = client.post("/tenders", json=tender_payload()).json()
    assert client.post(f"/tenders/{t['id']}/publish", json=body).status_code == 422


def test_release_tx_must_be_64_hex(client, make_tender):
    t = make_tender("awarded")
    r = client.post(f"/tenders/{t.id}/milestones/0/released", json={"release_tx": "abc"})
    assert r.status_code == 422


def test_paging_limits(client):
    assert client.get("/tenders", params={"limit": 0}).status_code == 422
    assert client.get("/tenders", params={"limit": 201}).status_code == 422
    assert client.get("/tenders", params={"status": "bogus"}).status_code == 422


def test_health_ready_and_admin_guard(client, make_tender):
    assert client.get("/health").json()["status"] == "ok"
    assert client.get("/ready").json() == {"status": "ready"}
    t = make_tender("reveal")
    assert client.post(f"/admin/tenders/{t.id}/relay").status_code == 401
    r = client.post(f"/admin/tenders/{t.id}/sync", headers={"X-API-Key": "wrong"})
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "unauthorized"
