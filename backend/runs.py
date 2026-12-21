"""Fenced claim runs and sanitized execution events."""

import sqlite3
import time
import uuid
from contextlib import closing
from datetime import UTC, datetime
from typing import Any

from fastapi import HTTPException

from backend.database import connect
from backend.schemas import AgentEvent

RUN_SECONDS = 120


def append_event(
    db: sqlite3.Connection,
    claim_id: str,
    run_id: str,
    event: tuple[str, str, str],
) -> None:
    """Append an event containing only predefined metadata."""
    db.execute(
        """INSERT INTO events (claim_id, run_id, timestamp, kind, operation, status)
           VALUES (?, ?, ?, ?, ?, ?)""",
        (
            claim_id,
            run_id,
            datetime.now(UTC).isoformat(),
            *event,
        ),
    )


def require_current_run(db: sqlite3.Connection, claim_id: str, run_id: str) -> None:
    """Reject expired, superseded or already-finished runs."""
    row = db.execute(
        "SELECT status, run_id, run_deadline FROM claims WHERE claim_id = ?",
        (claim_id,),
    ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Claim not found")
    if (
        row["status"] != "in_progress"
        or row["run_id"] != run_id
        or row["run_deadline"] <= time.time()
    ):
        raise HTTPException(status_code=409, detail="Run is no longer current")


def recover_expired(db: sqlite3.Connection) -> None:
    """Fail expired runs and return their claims to the waiting queue."""
    rows = db.execute(
        """SELECT claim_id, run_id FROM claims
           WHERE status = 'in_progress' AND run_deadline <= ?""",
        (time.time(),),
    ).fetchall()
    for row in rows:
        append_event(db, row["claim_id"], row["run_id"], ("error", "run", "expired"))
        db.execute(
            """UPDATE claims SET status = 'waiting', run_id = NULL, run_deadline = NULL
               WHERE claim_id = ?""",
            (row["claim_id"],),
        )


def recover_expired_runs() -> None:
    """Recover expired runs under a database write lock."""
    with closing(connect()) as db, db:
        db.execute("BEGIN IMMEDIATE")
        recover_expired(db)


def start_claim(claim_id: str) -> tuple[str, int]:
    """Atomically start one bounded run for a waiting claim."""
    with closing(connect()) as db, db:
        db.execute("BEGIN IMMEDIATE")
        recover_expired(db)
        row = db.execute(
            "SELECT status FROM claims WHERE claim_id = ?", (claim_id,)
        ).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Claim not found")
        if row["status"] != "waiting":
            raise HTTPException(status_code=409, detail="Claim is not waiting")
        run_id = str(uuid.uuid4())
        deadline = int(time.time()) + RUN_SECONDS
        db.execute(
            """UPDATE claims SET status = 'in_progress', run_id = ?, run_deadline = ?
               WHERE claim_id = ?""",
            (run_id, deadline, claim_id),
        )
        append_event(db, claim_id, run_id, ("start", "run", "started"))
        return run_id, deadline


def fail_claim(claim_id: str, run_id: str, error_code: str) -> None:
    """Record a safe failure and return a current run to waiting."""
    with closing(connect()) as db, db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute(
            "SELECT status, run_id, run_deadline FROM claims WHERE claim_id = ?",
            (claim_id,),
        ).fetchone()
        if (
            row is not None
            and row["status"] == "in_progress"
            and row["run_id"] == run_id
            and row["run_deadline"] <= time.time()
        ):
            recover_expired(db)
            return
        require_current_run(db, claim_id, run_id)
        append_event(db, claim_id, run_id, ("error", "run", error_code))
        db.execute(
            """UPDATE claims SET status = 'waiting', run_id = NULL, run_deadline = NULL
               WHERE claim_id = ?""",
            (claim_id,),
        )


def record_event(claim_id: str, event: AgentEvent) -> None:
    """Record a sanitized tool event for the current run."""
    with closing(connect()) as db, db:
        db.execute("BEGIN IMMEDIATE")
        require_current_run(db, claim_id, event.run_id)
        append_event(
            db, claim_id, event.run_id, (event.kind, event.operation, event.status)
        )


def execution_events(claim_id: str) -> list[dict[str, Any]]:
    """Return ordered execution events for a claim."""
    with closing(connect()) as db:
        if (
            db.execute(
                "SELECT 1 FROM claims WHERE claim_id = ?", (claim_id,)
            ).fetchone()
            is None
        ):
            raise HTTPException(status_code=404, detail="Claim not found")
        rows = db.execute(
            """SELECT event_id, run_id, timestamp, kind, operation, status FROM events
               WHERE claim_id = ? ORDER BY event_id""",
            (claim_id,),
        ).fetchall()
    return [dict(row) for row in rows]
