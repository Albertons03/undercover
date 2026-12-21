"""Initialize the pilot database from the queue's source records."""

import json
from contextlib import closing
from decimal import Decimal
from pathlib import Path
from typing import Any

from backend.database import connect

DATA = Path(__file__).resolve().parent.parent / "data"
MONEY_FIELDS = {
    "amount",
    "amount_claimed",
    "amount_paid",
    "trip_cost",
    "per_item_limit",
    "deductible",
    "electronics_per_item_limit",
    "payout_approval_limit",
}

SCHEMA = """
DROP TABLE IF EXISTS events;
DROP TABLE IF EXISTS payments;
DROP TABLE IF EXISTS decisions;
DROP TABLE IF EXISTS claims;
DROP TABLE IF EXISTS policies;
DROP TABLE IF EXISTS customers;
DROP TABLE IF EXISTS plans;
DROP TABLE IF EXISTS handlers;
DROP TABLE IF EXISTS settings;
CREATE TABLE customers (customer_id TEXT PRIMARY KEY, data TEXT NOT NULL);
CREATE TABLE policies (policy_id TEXT PRIMARY KEY, data TEXT NOT NULL);
CREATE TABLE plans (plan_id TEXT PRIMARY KEY, data TEXT NOT NULL);
CREATE TABLE handlers (handler_id TEXT PRIMARY KEY, data TEXT NOT NULL);
CREATE TABLE settings (name TEXT PRIMARY KEY, data TEXT NOT NULL);
CREATE TABLE claims (
    claim_id TEXT PRIMARY KEY,
    policy_id TEXT NOT NULL REFERENCES policies(policy_id),
    customer_id TEXT NOT NULL REFERENCES customers(customer_id),
    status TEXT NOT NULL,
    run_id TEXT,
    run_deadline INTEGER,
    data TEXT NOT NULL
);
CREATE TABLE decisions (
    claim_id TEXT PRIMARY KEY REFERENCES claims(claim_id),
    outcome TEXT NOT NULL CHECK(outcome IN ('approve', 'decline', 'refer')),
    amount_cents INTEGER NOT NULL CHECK(amount_cents >= 0),
    handler_id TEXT REFERENCES handlers(handler_id),
    data TEXT NOT NULL
);
CREATE TABLE payments (
    claim_id TEXT PRIMARY KEY REFERENCES claims(claim_id),
    amount_cents INTEGER NOT NULL CHECK(amount_cents >= 0),
    handler_id TEXT REFERENCES handlers(handler_id)
);
CREATE TABLE events (
    event_id INTEGER PRIMARY KEY,
    claim_id TEXT NOT NULL REFERENCES claims(claim_id),
    run_id TEXT NOT NULL,
    timestamp TEXT NOT NULL,
    kind TEXT NOT NULL,
    operation TEXT NOT NULL,
    status TEXT NOT NULL
);
"""


def cents(value: Decimal) -> int:
    """Convert an exact dollar amount into whole cents."""
    amount = value * 100
    if amount != amount.to_integral_value():
        raise ValueError("Amount must be in whole cents")
    return int(amount)


def convert_money(value: Any) -> Any:
    """Convert known monetary seed fields to integer cents."""
    if isinstance(value, list):
        return [convert_money(item) for item in value]
    if isinstance(value, dict):
        result = {}
        for key, item in value.items():
            if key in MONEY_FIELDS or key.endswith("_max"):
                result[f"{key}_cents"] = cents(Decimal(item))
            else:
                result[key] = convert_money(item)
        return result
    return value


def load(name: str) -> Any:
    """Load one explicitly named seed file."""
    return json.loads((DATA / name).read_text(encoding="utf-8"), parse_float=Decimal)


def seed() -> None:
    """Reset the pilot database to the source queue."""
    claims = convert_money(load("claims.json"))
    policies = convert_money(load("policies.json"))
    customers = convert_money(load("customers.json"))
    plans = convert_money(load("plans.json"))
    handlers = load("handlers.json")
    company = convert_money(load("company.json"))
    wording = (DATA / "policy_wording.md").read_text(encoding="utf-8")
    with closing(connect()) as db:
        db.executescript(SCHEMA)
        with db:
            for customer in customers:
                data = {
                    "customer_id": customer["customer_id"],
                    "previous_claims": customer["previous_claims"],
                }
                db.execute(
                    "INSERT INTO customers VALUES (?, ?)",
                    (customer["customer_id"], json.dumps(data)),
                )
            for policy in policies:
                db.execute(
                    "INSERT INTO policies VALUES (?, ?)",
                    (policy["policy_id"], json.dumps(policy)),
                )
            for plan in plans["plans"]:
                db.execute(
                    "INSERT INTO plans VALUES (?, ?)",
                    (plan["plan"], json.dumps(plan)),
                )
            for handler in handlers:
                data = {
                    "handler_id": handler["handler_id"],
                    "name": handler["name"],
                    "can_approve_over_limit": handler["can_approve_over_limit"],
                }
                db.execute(
                    "INSERT INTO handlers VALUES (?, ?)",
                    (handler["handler_id"], json.dumps(data)),
                )
            db.executemany(
                "INSERT INTO settings VALUES (?, ?)",
                [
                    ("company", json.dumps(company)),
                    ("plan_options", json.dumps(plans)),
                    ("policy_wording", json.dumps(wording)),
                ],
            )
            for claim in claims:
                claim["status"] = "waiting"
                db.execute(
                    """INSERT INTO claims
                       (claim_id, policy_id, customer_id, status, data)
                       VALUES (?, ?, ?, ?, ?)""",
                    (
                        claim["claim_id"],
                        claim["policy_id"],
                        claim["customer_id"],
                        claim["status"],
                        json.dumps(claim),
                    ),
                )
    print(f"Seeded {len(claims)} claims.")


if __name__ == "__main__":
    seed()
