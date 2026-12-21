"""Transactional claim decisions and simulated payments."""

import json
import re
import sqlite3
from collections import Counter
from contextlib import closing

from fastapi import HTTPException

from backend.database import connect
from backend.runs import append_event, require_current_run
from backend.schemas import Decision


def _claim(db: sqlite3.Connection, claim_id: str) -> sqlite3.Row:
    row = db.execute(
        "SELECT status FROM claims WHERE claim_id = ?", (claim_id,)
    ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Claim not found")
    return row


def _limit(db: sqlite3.Connection) -> int:
    row = db.execute("SELECT data FROM settings WHERE name = 'company'").fetchone()
    return int(json.loads(row["data"])["payout_approval_limit_cents"])


def _pay(db: sqlite3.Connection, claim_id: str, amount_cents: int) -> None:
    claim = _claim(db, claim_id)
    decision = db.execute(
        "SELECT outcome, amount_cents, handler_id FROM decisions WHERE claim_id = ?",
        (claim_id,),
    ).fetchone()
    if decision is None or decision["outcome"] != "approve":
        raise HTTPException(status_code=409, detail="Claim has no approved payout")
    if decision["amount_cents"] != amount_cents:
        raise HTTPException(status_code=409, detail="Amount does not match approval")
    if db.execute("SELECT 1 FROM payments WHERE claim_id = ?", (claim_id,)).fetchone():
        raise HTTPException(status_code=409, detail="Claim has already been paid")
    if claim["status"] not in ("in_progress", "waiting_for_sign_off"):
        raise HTTPException(status_code=409, detail="Claim is not ready for payment")
    if amount_cents > _limit(db) and decision["handler_id"] is None:
        raise HTTPException(status_code=409, detail="Handler sign-off is required")
    db.execute(
        "INSERT INTO payments (claim_id, amount_cents, handler_id) VALUES (?, ?, ?)",
        (claim_id, amount_cents, decision["handler_id"]),
    )
    db.execute("UPDATE claims SET status = 'decided' WHERE claim_id = ?", (claim_id,))


def _validate_claim_items(
    db: sqlite3.Connection, claim_id: str, decision: Decision
) -> None:
    if decision.calculation is None:
        return
    row = db.execute(
        "SELECT data FROM claims WHERE claim_id = ?", (claim_id,)
    ).fetchone()
    claim = json.loads(row["data"])
    available = Counter(
        (item["description"].strip().casefold(), item["amount_cents"])
        for item in claim["items"]
    )
    for item in decision.calculation.items:
        key = (item.description.strip().casefold(), item.claimed_cents)
        if available[key] == 0:
            raise HTTPException(
                status_code=422, detail="Calculation does not match claim items"
            )
        available[key] -= 1


def record_decision(claim_id: str, run_id: str, decision: Decision) -> None:
    """Record a decision and automatically pay eligible approvals."""
    with closing(connect()) as db, db:
        db.execute("BEGIN IMMEDIATE")
        require_current_run(db, claim_id, run_id)
        _validate_claim_items(db, claim_id, decision)
        wording = json.loads(
            db.execute(
                "SELECT data FROM settings WHERE name = 'policy_wording'"
            ).fetchone()["data"]
        )
        for section in decision.policy_sections:
            if not re.search(rf"^## {re.escape(section)}\.", wording, re.MULTILINE):
                raise HTTPException(status_code=422, detail="Unknown policy section")
        db.execute(
            """INSERT INTO decisions (claim_id, outcome, amount_cents, data)
               VALUES (?, ?, ?, ?)""",
            (
                claim_id,
                decision.outcome,
                decision.payout_cents,
                decision.model_dump_json(),
            ),
        )
        if decision.outcome != "approve":
            db.execute(
                "UPDATE claims SET status = 'decided' WHERE claim_id = ?", (claim_id,)
            )
        elif decision.payout_cents > _limit(db):
            db.execute(
                "UPDATE claims SET status = 'waiting_for_sign_off' WHERE claim_id = ?",
                (claim_id,),
            )
        else:
            _pay(db, claim_id, decision.payout_cents)
        append_event(db, claim_id, run_id, ("decision", "decision", decision.outcome))
        append_event(db, claim_id, run_id, ("complete", "run", "ok"))
        db.execute(
            "UPDATE claims SET run_id = NULL, run_deadline = NULL WHERE claim_id = ?",
            (claim_id,),
        )


def sign_off(claim_id: str, handler_id: str) -> None:
    """Sign off an over-limit approval and record its simulated payment."""
    with closing(connect()) as db, db:
        db.execute("BEGIN IMMEDIATE")
        if _claim(db, claim_id)["status"] != "waiting_for_sign_off":
            raise HTTPException(
                status_code=409, detail="Claim is not awaiting sign-off"
            )
        handler = db.execute(
            "SELECT data FROM handlers WHERE handler_id = ?", (handler_id,)
        ).fetchone()
        if handler is None or not json.loads(handler["data"])["can_approve_over_limit"]:
            raise HTTPException(status_code=422, detail="Handler cannot sign off")
        decision = db.execute(
            "SELECT amount_cents FROM decisions WHERE claim_id = ?", (claim_id,)
        ).fetchone()
        db.execute(
            "UPDATE decisions SET handler_id = ? WHERE claim_id = ?",
            (handler_id, claim_id),
        )
        _pay(db, claim_id, decision["amount_cents"])


def pay_claim(claim_id: str, amount_cents: int) -> None:
    """Record one simulated payment if all backend checks pass."""
    with closing(connect()) as db, db:
        db.execute("BEGIN IMMEDIATE")
        _pay(db, claim_id, amount_cents)
