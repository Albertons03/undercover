from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from sqlite3 import IntegrityError
from threading import Barrier

import pytest
from fastapi import HTTPException

from backend import payments
from backend.database import connect


def prepare(client, decision, amount):
    with closing(connect()) as db, db:
        db.execute(
            """UPDATE claims SET data = json_set(
                data, '$.items[0].amount_cents', ?,
                '$.amount_claimed_cents', ?
            ) WHERE claim_id = ?""",
            (max(24500, amount), max(24500, amount) + 17500, "CLM-1001"),
        )
    run_id = client.post("/api/claims/CLM-1001/start").json()["run_id"]
    response = client.post(
        "/api/claims/CLM-1001/decision",
        json={"run_id": run_id, "decision": decision("approve", amount)},
    )
    assert response.status_code == 200


def payment_rows():
    with closing(connect()) as db:
        return db.execute("SELECT amount_cents, handler_id FROM payments").fetchall()


@pytest.mark.parametrize("amount", [0, 99999, 100000])
def test_under_limit_is_paid_automatically_once(client, decision, amount):
    prepare(client, decision, amount)
    rows = payment_rows()
    assert len(rows) == 1
    assert rows[0]["amount_cents"] == amount
    assert rows[0]["handler_id"] is None
    assert client.get("/api/claims/CLM-1001").json()["claim"]["status"] == "decided"
    assert (
        client.post(
            "/api/claims/CLM-1001/payment", json={"amount_cents": amount}
        ).status_code
        == 409
    )
    assert len(payment_rows()) == 1


def test_over_limit_requires_sign_off_and_exact_amount(client, decision):
    prepare(client, decision, 100001)
    assert client.get("/api/claims/CLM-1001").json()["claim"]["status"] == (
        "waiting_for_sign_off"
    )
    for amount in (100000, 100002):
        response = client.post(
            "/api/claims/CLM-1001/payment", json={"amount_cents": amount}
        )
        assert response.status_code == 409
        assert response.json()["detail"] == "Amount does not match approval"
    response = client.post(
        "/api/claims/CLM-1001/payment", json={"amount_cents": 100001}
    )
    assert response.status_code == 409
    assert response.json()["detail"] == "Handler sign-off is required"
    for amount in (-1, 100001.5, "100001"):
        assert (
            client.post(
                "/api/claims/CLM-1001/payment", json={"amount_cents": amount}
            ).status_code
            == 422
        )
    assert (
        client.post(
            "/api/claims/CLM-1001/sign-off", json={"handler_id": "missing"}
        ).status_code
        == 422
    )
    assert payment_rows() == []
    assert (
        client.post(
            "/api/claims/CLM-1001/sign-off", json={"handler_id": "HND-01"}
        ).status_code
        == 200
    )
    rows = payment_rows()
    assert len(rows) == 1
    assert (rows[0]["amount_cents"], rows[0]["handler_id"]) == (100001, "HND-01")
    assert client.get("/api/claims/CLM-1001").json()["claim"]["status"] == "decided"
    assert (
        client.post(
            "/api/claims/CLM-1001/sign-off", json={"handler_id": "HND-02"}
        ).status_code
        == 409
    )


def test_concurrent_sign_off_and_payment_have_one_payment(client, decision):
    prepare(client, decision, 100001)
    barrier = Barrier(3)

    def submit(path, body):
        barrier.wait()
        return client.post(path, json=body).status_code

    with ThreadPoolExecutor(max_workers=3) as executor:
        tasks = [
            executor.submit(
                submit, "/api/claims/CLM-1001/sign-off", {"handler_id": "HND-01"}
            ),
            executor.submit(
                submit, "/api/claims/CLM-1001/sign-off", {"handler_id": "HND-02"}
            ),
            executor.submit(
                submit, "/api/claims/CLM-1001/payment", {"amount_cents": 100001}
            ),
        ]
        statuses = [task.result() for task in tasks]
    assert sorted(statuses) == [200, 409, 409]
    rows = payment_rows()
    assert len(rows) == 1
    assert rows[0]["amount_cents"] == 100001
    with closing(connect()) as db:
        handler_id = db.execute(
            "SELECT handler_id FROM decisions WHERE claim_id = ?", ("CLM-1001",)
        ).fetchone()["handler_id"]
    assert rows[0]["handler_id"] == handler_id


def test_database_rejects_duplicate_payment(client, decision):
    prepare(client, decision, 100000)
    with closing(connect()) as db, pytest.raises(IntegrityError), db:
        db.execute(
            "INSERT INTO payments (claim_id, amount_cents) VALUES (?, ?)",
            ("CLM-1001", 100000),
        )
    assert len(payment_rows()) == 1


def test_failed_payment_rolls_back_sign_off(client, decision, monkeypatch):
    prepare(client, decision, 100001)

    def fail_payment(db, claim_id, amount_cents):
        raise HTTPException(status_code=409, detail="Payment unavailable")

    monkeypatch.setattr(payments, "_pay", fail_payment)
    assert (
        client.post(
            "/api/claims/CLM-1001/sign-off", json={"handler_id": "HND-01"}
        ).status_code
        == 409
    )
    with closing(connect()) as db:
        handler_id = db.execute(
            "SELECT handler_id FROM decisions WHERE claim_id = ?", ("CLM-1001",)
        ).fetchone()["handler_id"]
    assert handler_id is None
    assert payment_rows() == []
    assert client.get("/api/claims/CLM-1001").json()["claim"]["status"] == (
        "waiting_for_sign_off"
    )
