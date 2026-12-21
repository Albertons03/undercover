"""The UnderCover backend."""

import json
from contextlib import closing
from typing import Any

from fastapi import FastAPI, HTTPException

from backend.database import connect
from backend.instructions import INSTRUCTIONS
from backend.payments import (
    fail_claim,
    pay_claim,
    record_decision,
    sign_off,
    start_claim,
)
from backend.schemas import Decision, PaymentRequest, SignOffRequest

app = FastAPI(title="UnderCover")


@app.get("/api/health", operation_id="health")
def health() -> dict[str, str]:
    """Check that the backend is running."""
    return {"status": "ok"}


@app.get("/api/claims", operation_id="list_claims")
def list_claims() -> list[dict[str, Any]]:
    """List the claims in the queue."""
    with closing(connect()) as db:
        rows = db.execute(
            "SELECT claim_id, status, data FROM claims ORDER BY claim_id"
        ).fetchall()
    return [
        {
            "claim_id": row["claim_id"],
            "status": row["status"],
            "summary": json.loads(row["data"])["summary"],
        }
        for row in rows
    ]


@app.get("/api/claims/{claim_id}", operation_id="get_claim")
def get_claim(claim_id: str) -> dict[str, Any]:
    """Read a claim and its policy and claim history."""
    with closing(connect()) as db:
        row = db.execute(
            """SELECT claims.data AS claim, claims.status, policies.data AS policy,
                      customers.data AS customer
               FROM claims
               JOIN policies ON policies.policy_id = claims.policy_id
               JOIN customers ON customers.customer_id = claims.customer_id
               WHERE claims.claim_id = ?""",
            (claim_id,),
        ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Claim not found")
    claim = json.loads(row["claim"])
    claim["status"] = row["status"]
    return {
        "claim": claim,
        "policy": json.loads(row["policy"]),
        "customer": json.loads(row["customer"]),
        "policy_wording": "/api/policy-wording",
    }


@app.get("/api/policy-wording", operation_id="get_policy_wording")
def get_policy_wording() -> str:
    """Read the policy wording."""
    with closing(connect()) as db:
        row = db.execute(
            "SELECT data FROM settings WHERE name = ?", ("policy_wording",)
        ).fetchone()
    return json.loads(row["data"])


@app.get("/api/handlers", operation_id="list_handlers")
def list_handlers() -> list[dict[str, Any]]:
    """List the handlers available for sign-off."""
    with closing(connect()) as db:
        rows = db.execute("SELECT data FROM handlers ORDER BY handler_id").fetchall()
    return [json.loads(row["data"]) for row in rows]


@app.get("/api/agent/instructions", operation_id="get_agent_instructions")
def agent_instructions() -> str:
    """Read the claim agent's instructions."""
    return INSTRUCTIONS


@app.post("/api/claims/{claim_id}/start", operation_id="start_claim")
def start(claim_id: str) -> dict[str, str]:
    """Start work on a waiting claim."""
    start_claim(claim_id)
    return {"status": "in_progress"}


@app.post("/api/claims/{claim_id}/fail", operation_id="fail_claim")
def fail(claim_id: str) -> dict[str, str]:
    """Return a failed claim to the waiting queue."""
    fail_claim(claim_id)
    return {"status": "waiting"}


@app.post("/api/claims/{claim_id}/decision", operation_id="record_decision")
def decide(claim_id: str, decision: Decision) -> dict[str, str]:
    """Record a structured claim decision."""
    record_decision(claim_id, decision)
    return {"status": "recorded"}


@app.post("/api/claims/{claim_id}/sign-off", operation_id="sign_off_claim")
def approve_payment(claim_id: str, request: SignOffRequest) -> dict[str, str]:
    """Record handler sign-off for an over-limit payment."""
    sign_off(claim_id, request.handler_id)
    return {"status": "paid"}


@app.post("/api/claims/{claim_id}/payment", operation_id="pay_claim")
def pay(claim_id: str, request: PaymentRequest) -> dict[str, str]:
    """Record a simulated payment for the approved amount."""
    pay_claim(claim_id, request.amount_cents)
    return {"status": "paid"}
