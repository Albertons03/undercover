from contextlib import closing
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from backend.database import connect
from backend.main import app
from backend.seed import cents, convert_money, seed


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("UNDERCOVER_DB_PATH", str(tmp_path / "pilot.sqlite3"))
    seed()
    with TestClient(app) as test_client:
        yield test_client


def test_seeded_queue(client):
    response = client.get("/api/claims")
    assert response.status_code == 200
    claims = response.json()
    assert len(claims) == 25
    assert claims[0]["claim_id"] == "CLM-1001"
    assert claims[-1]["claim_id"] == "CLM-1025"
    assert {claim["status"] for claim in claims} == {"waiting"}


def test_claim_contains_policy_and_minimal_history(client):
    response = client.get("/api/claims/CLM-1001")
    assert response.status_code == 200
    detail = response.json()
    assert detail["claim"]["documents"]
    assert detail["claim"]["amount_claimed_cents"] == 42000
    assert detail["policy"]["trip"]["trip_cost_cents"] == 310000
    assert detail["customer"]["previous_claims"]
    assert set(detail["customer"]) == {"customer_id", "previous_claims"}
    assert detail["policy_wording"] == "/api/policy-wording"


def test_missing_claim_and_read_only_reference_data(client):
    assert client.get("/api/claims/unknown").status_code == 404
    wording = client.get("/api/policy-wording")
    assert wording.status_code == 200
    assert "How we work out your payment" in wording.json()
    handlers = client.get("/api/handlers").json()
    assert len(handlers) == 3
    assert all("email" not in handler for handler in handlers)


def test_seed_resets_claim_status(client):
    with closing(connect()) as db, db:
        db.execute(
            "UPDATE claims SET status = ? WHERE claim_id = ?", ("decided", "CLM-1001")
        )
    seed()
    assert client.get("/api/claims/CLM-1001").json()["claim"]["status"] == "waiting"


def test_exact_money_conversion():
    assert cents(Decimal("1000.01")) == 100001
    assert convert_money({"amount": Decimal("12.34"), "other": 5}) == {
        "amount_cents": 1234,
        "other": 5,
    }
    with pytest.raises(ValueError, match="whole cents"):
        cents(Decimal("0.001"))
