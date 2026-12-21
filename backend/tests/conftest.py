import pytest
from fastapi.testclient import TestClient

from backend.main import app
from backend.seed import seed


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("UNDERCOVER_DB_PATH", str(tmp_path / "pilot.sqlite3"))
    seed()
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def decision():
    def make(outcome, amount_cents=0):
        calculation = None
        if outcome == "approve":
            calculation = {
                "items": [
                    {
                        "description": "Airport hotel, one night",
                        "claimed_cents": max(24500, amount_cents),
                        "eligible_cents": amount_cents,
                    }
                ],
                "offset_cents": 0,
                "deductible_cents": 0,
                "benefit_cap_cents": amount_cents,
                "payout_cents": amount_cents,
            }
        return {
            "outcome": outcome,
            "payout_cents": amount_cents,
            "calculation": calculation,
            "reason": "The policy applies.",
            "explanation": "The policy applies. The decision follows the wording.",
            "policy_sections": ["10"],
        }

    return make
