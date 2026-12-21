"""The UnderCover backend."""

import json
import logging
from contextlib import closing
from typing import Any

from fastapi import BackgroundTasks, FastAPI, HTTPException

from agent import main as agent
from backend.database import connect
from backend.instructions import INSTRUCTIONS
from backend.payments import pay_claim, record_decision, sign_off
from backend.runs import (
    execution_events,
    fail_claim,
    record_event,
    recover_expired_runs,
    start_claim,
)
from backend.schemas import (
    AgentEvent,
    DecisionRequest,
    FailureRequest,
    PaymentRequest,
    SignOffRequest,
)

app = FastAPI(title="UnderCover")
logger = logging.getLogger(__name__)


@app.get("/api/health", operation_id="health")
def health() -> dict[str, str]:
    """Check that the backend is running."""
    return {"status": "ok"}


@app.get("/api/claims", operation_id="list_claims")
def list_claims() -> list[dict[str, Any]]:
    """List the claims in the queue."""
    recover_expired_runs()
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
    recover_expired_runs()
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
        decision = db.execute(
            "SELECT data, handler_id FROM decisions WHERE claim_id = ?", (claim_id,)
        ).fetchone()
        payment = db.execute(
            "SELECT amount_cents, handler_id FROM payments WHERE claim_id = ?",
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
        "decision": json.loads(decision["data"]) if decision else None,
        "sign_off_handler_id": decision["handler_id"] if decision else None,
        "payment": dict(payment) if payment else None,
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
def start(claim_id: str) -> dict[str, str | int]:
    """Start work on a waiting claim."""
    run_id, deadline = start_claim(claim_id)
    return {"status": "in_progress", "run_id": run_id, "deadline": deadline}


@app.post("/api/claims/{claim_id}/fail", operation_id="fail_claim")
def fail(claim_id: str, request: FailureRequest) -> dict[str, str]:
    """Return a failed claim to the waiting queue."""
    fail_claim(claim_id, request.run_id, request.error_code)
    return {"status": "waiting"}


@app.post("/api/claims/{claim_id}/decision", operation_id="record_decision")
def decide(claim_id: str, request: DecisionRequest) -> dict[str, str]:
    """Record a structured claim decision."""
    record_decision(claim_id, request.run_id, request.decision)
    return {"status": "recorded"}


@app.get("/api/claims/{claim_id}/execution", operation_id="get_claim_execution")
def get_execution(claim_id: str) -> list[dict[str, Any]]:
    """Read the claim's ordered execution events."""
    return execution_events(claim_id)


@app.post("/api/claims/{claim_id}/execution", operation_id="record_agent_event")
def add_execution_event(claim_id: str, event: AgentEvent) -> dict[str, str]:
    """Record sanitized metadata for an agent tool call."""
    record_event(claim_id, event)
    return {"status": "recorded"}


def _run_in_background(claim_id: str, run_id: str, deadline: int) -> None:
    try:
        agent.run(claim_id, run_id, run_id=run_id, run_deadline=deadline)
    except Exception:
        logger.warning("Claim agent failed; see the execution timeline.")


@app.post("/api/claims/{claim_id}/run", operation_id="run_claim", status_code=202)
def run_claim(claim_id: str, background_tasks: BackgroundTasks) -> dict[str, str | int]:
    """Start a claim run and execute it in the background."""
    run_id, deadline = start_claim(claim_id)
    background_tasks.add_task(_run_in_background, claim_id, run_id, deadline)
    return {"status": "in_progress", "run_id": run_id, "deadline": deadline}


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
