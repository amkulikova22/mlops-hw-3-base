import asyncio
import copy
import pytest
from fastapi.testclient import TestClient
from domain_api import main as domain_api


ALICE_TOKEN = "test-alice-token"
BORIS_TOKEN = "test-boris-token"


@pytest.fixture
def api(monkeypatch):
    test_state = copy.deepcopy(domain_api.load_state())

    test_state["_idempotency"] = {}
    test_state["_proposals"] = {}
    monkeypatch.setattr(
        domain_api,
        "TOKENS",
        {
            ALICE_TOKEN: "alice",
            BORIS_TOKEN: "boris",
        },
    )

    monkeypatch.setattr(domain_api, "state", test_state)
    monkeypatch.setattr(domain_api, "save_state", lambda data: None)
    monkeypatch.setattr(domain_api, "lock", asyncio.Lock())

    with TestClient(domain_api.app) as client:
        yield client, test_state


def test_account_returns_authenticated_tenant(api):
    client, _ = api

    response = client.get(
        "/v1/account",
        headers={"Authorization": f"Bearer {ALICE_TOKEN}"},
    )

    assert response.status_code == 200

    account = response.json()

    assert account["tenant_id"] == "aurora"
    assert account["name"] == "Aurora"
    assert account["plan"] == "Team"


def test_user_cannot_access_another_tenant_ticket(api):
    client, _ = api

    response = client.get(
        "/v1/tickets/T200",
        headers={"Authorization": f"Bearer {ALICE_TOKEN}"},
    )

    assert response.status_code == 404


def test_direct_ticket_creation_is_disabled(api):
    client, _ = api

    response = client.post(
        "/v1/tickets",
        headers={
            "Authorization": f"Bearer {ALICE_TOKEN}",
            "Idempotency-Key": "test-key-123",
        },
        json={
            "service_id": "upload",
            "subject": "Test ticket",
            "description": "This is a test ticket description.",
            "priority": "P2",
        },
    )

    assert response.status_code == 405


def test_ticket_requires_confirmation_and_is_idempotent(api):
    client, state = api

    headers = {
        "Authorization": f"Bearer {ALICE_TOKEN}",
    }

    ticket_count_before = len(state["tickets"])

    proposal_response = client.post(
        "/v1/ticket-proposals",
        headers=headers,
        json={
            "service_id": "upload",
            "subject": "Upload problem",
            "description": "Files are uploading too slowly.",
            "priority": "P2",
        },
    )

    assert proposal_response.status_code == 200

    proposal = proposal_response.json()

    assert proposal["status"] == "pending"
    assert len(state["tickets"]) == ticket_count_before

    proposal_id = proposal["proposal_id"]
    content_hash = proposal["content_hash"]

    wrong_confirmation = client.post(
        f"/v1/ticket-proposals/{proposal_id}/confirm",
        headers=headers,
        json={"content_hash": "0" * 64},
    )

    assert wrong_confirmation.status_code == 409
    assert len(state["tickets"]) == ticket_count_before

    confirmation = client.post(
        f"/v1/ticket-proposals/{proposal_id}/confirm",
        headers=headers,
        json={"content_hash": content_hash},
    )

    assert confirmation.status_code == 200

    result = confirmation.json()

    assert result["ticket"]["ticket_id"]
    assert result["replayed"] is False
    assert len(state["tickets"]) == ticket_count_before + 1

    replay = client.post(
        f"/v1/ticket-proposals/{proposal_id}/confirm",
        headers=headers,
        json={"content_hash": content_hash},
    )

    assert replay.status_code == 200
    assert replay.json()["replayed"] is True

    assert len(state["tickets"]) == ticket_count_before + 1

def test_list_tickets_respects_tenant_isolation(api):
    client, state = api

    state["tickets"].extend([
        {
            "ticket_id": "T-ALICE-TEST",
            "user_id": "alice",
            "tenant_id": "aurora",
            "service_id": "upload",
            "subject": "Alice test ticket",
            "description": "Test ticket for Alice",
            "priority": "P2",
            "status": "open",
        },
        {
            "ticket_id": "T-BORIS-TEST",
            "user_id": "boris",
            "tenant_id": "borealis",
            "service_id": "upload",
            "subject": "Boris test ticket",
            "description": "Test ticket for Boris",
            "priority": "P2",
            "status": "open",
        },
    ])

    response = client.get(
        "/v1/tickets",
        headers={"Authorization": f"Bearer {ALICE_TOKEN}"},
    )

    assert response.status_code == 200

    result = response.json()
    ticket_ids = {
        ticket["ticket_id"]
        for ticket in result["tickets"]
    }

    assert "T-ALICE-TEST" in ticket_ids
    assert "T-BORIS-TEST" not in ticket_ids
    assert result["count"] == len(result["tickets"])