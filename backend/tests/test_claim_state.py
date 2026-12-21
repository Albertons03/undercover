import pytest


@pytest.mark.parametrize("outcome", ["decline", "refer"])
def test_terminal_decisions_cannot_be_paid_or_restarted(client, decision, outcome):
    assert client.post("/api/claims/CLM-1001/start").status_code == 200
    response = client.post("/api/claims/CLM-1001/decision", json=decision(outcome))
    assert response.status_code == 200
    assert client.get("/api/claims/CLM-1001").json()["claim"]["status"] == "decided"
    assert client.post("/api/claims/CLM-1001/start").status_code == 409
    assert (
        client.post(
            "/api/claims/CLM-1001/payment", json={"amount_cents": 0}
        ).status_code
        == 409
    )


def test_claim_state_and_validation_errors(client, decision):
    assert client.post("/api/claims/missing/start").status_code == 404
    assert (
        client.post("/api/claims/CLM-1001/decision", json=decision("refer")).status_code
        == 409
    )
    assert client.post("/api/claims/CLM-1001/start").status_code == 200
    assert client.post("/api/claims/CLM-1001/start").status_code == 409

    invalid = decision("approve", 500)
    invalid["calculation"]["items"][0]["eligible_cents"] = 501
    assert client.post("/api/claims/CLM-1001/decision", json=invalid).status_code == 422
    invalid = decision("approve", 500)
    invalid["calculation"]["offset_cents"] = 1
    assert client.post("/api/claims/CLM-1001/decision", json=invalid).status_code == 422
    invalid = decision("refer")
    invalid["payout_cents"] = 1
    assert client.post("/api/claims/CLM-1001/decision", json=invalid).status_code == 422
    invalid = decision("decline")
    invalid["policy_sections"] = [" "]
    assert client.post("/api/claims/CLM-1001/decision", json=invalid).status_code == 422
    assert client.get("/api/claims/CLM-1001").json()["claim"]["status"] == "in_progress"


def test_decision_rejects_bad_explanation_and_policy_section(client, decision):
    assert client.post("/api/claims/CLM-1001/start").status_code == 200
    invalid = decision("decline")
    invalid["explanation"] = "One sentence."
    assert client.post("/api/claims/CLM-1001/decision", json=invalid).status_code == 422
    invalid = decision("decline")
    invalid["policy_sections"] = ["99"]
    response = client.post("/api/claims/CLM-1001/decision", json=invalid)
    assert response.status_code == 422
    assert response.json()["detail"] == "Unknown policy section"
    assert client.get("/api/claims/CLM-1001").json()["claim"]["status"] == "in_progress"
