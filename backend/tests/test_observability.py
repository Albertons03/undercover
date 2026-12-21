from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from threading import Barrier

import httpx
import pytest
from fastapi.testclient import TestClient
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage

from agent import main as agent
from backend.database import connect
from backend.main import app


class StubModel(GenericFakeChatModel):
    """Provide deterministic agent replies."""

    def bind_tools(self, tools, **kwargs):
        return self


def reply(name, args):
    return AIMessage(
        content="", tool_calls=[{"name": name, "args": args, "id": "test-call"}]
    )


def agent_backend(monkeypatch):
    monkeypatch.setattr(agent, "backend", lambda: TestClient(app))


def test_agent_timeline_excludes_untrusted_content(
    client, decision, monkeypatch, caplog
):
    agent_backend(monkeypatch)
    marker = "PRIVATE-CLAIM-CONTENT-TEST"
    with closing(connect()) as db, db:
        db.execute(
            "UPDATE claims SET data = json_set(data, '$.story', ?) WHERE claim_id = ?",
            (marker, "CLM-1001"),
        )
    replies = iter([reply("read_claim", {}), reply("Decision", decision("refer"))])
    agent.run("CLM-1001", "thread-1", StubModel(messages=replies))
    response = client.get("/api/claims/CLM-1001/execution")
    assert response.status_code == 200
    events = response.json()
    assert [event["kind"] for event in events] == [
        "start",
        "tool_start",
        "tool_result",
        "tool_start",
        "tool_result",
        "tool_start",
        "tool_result",
        "decision",
        "complete",
    ]
    assert all(event["timestamp"] and event["run_id"] for event in events)
    assert marker not in str(events)
    assert marker not in caplog.text
    assert client.get("/api/claims/CLM-1001").json()["decision"]["outcome"] == "refer"
    assert client.get("/api/agent/instructions").status_code == 200
    assert client.post("/api/agent/instructions", json={}).status_code == 405


def test_tool_failure_records_only_safe_error(client, monkeypatch):
    agent_backend(monkeypatch)

    def fail_read(claim_id):
        raise RuntimeError("PRIVATE-TOOL-ERROR")

    monkeypatch.setattr(agent, "_claim_context", fail_read)
    with pytest.raises(RuntimeError, match="PRIVATE-TOOL-ERROR"):
        agent.run("CLM-1001", "thread-1", StubModel(messages=iter([])))
    assert client.get("/api/claims/CLM-1001").json()["claim"]["status"] == "waiting"
    events = client.get("/api/claims/CLM-1001/execution").json()
    assert [event["kind"] for event in events] == [
        "start",
        "tool_start",
        "tool_result",
        "error",
    ]
    assert events[-2]["status"] == "error"
    assert events[-1]["status"] == "agent_error"
    assert "PRIVATE-TOOL-ERROR" not in str(events)


def test_expired_run_is_recovered_and_stale_writes_are_rejected(client, decision):
    old_run = client.post("/api/claims/CLM-1001/start").json()["run_id"]
    with closing(connect()) as db, db:
        db.execute(
            "UPDATE claims SET run_deadline = 0 WHERE claim_id = ?", ("CLM-1001",)
        )
    stale = {"run_id": old_run, "decision": decision("approve", 500)}
    assert client.post("/api/claims/CLM-1001/decision", json=stale).status_code == 409
    with TestClient(app) as restarted:
        assert (
            restarted.get("/api/claims/CLM-1001").json()["claim"]["status"] == "waiting"
        )
    new_run = client.post("/api/claims/CLM-1001/start").json()["run_id"]
    assert new_run != old_run
    assert client.post("/api/claims/CLM-1001/decision", json=stale).status_code == 409
    event = {
        "run_id": old_run,
        "kind": "tool_start",
        "operation": "read_claim",
        "status": "started",
    }
    assert client.post("/api/claims/CLM-1001/execution", json=event).status_code == 409
    assert (
        client.post(
            "/api/claims/CLM-1001/fail",
            json={"run_id": old_run, "error_code": "agent_error"},
        ).status_code
        == 409
    )
    with closing(connect()) as db:
        assert db.execute("SELECT COUNT(*) FROM payments").fetchone()[0] == 0
        assert db.execute("SELECT COUNT(*) FROM decisions").fetchone()[0] == 0
    result = client.post(
        "/api/claims/CLM-1001/decision",
        json={"run_id": new_run, "decision": decision("refer")},
    )
    assert result.status_code == 200
    assert client.get("/api/claims/CLM-1001").json()["decision"]["outcome"] == "refer"
    events = client.get("/api/claims/CLM-1001/execution").json()
    assert any(
        event["status"] == "expired" and event["run_id"] == old_run for event in events
    )


def test_concurrent_starts_admit_one_run(client):
    barrier = Barrier(2)

    def start():
        barrier.wait()
        return client.post("/api/claims/CLM-1001/start").status_code

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = [executor.submit(start), executor.submit(start)]
        assert sorted(result.result() for result in results) == [200, 409]
    events = client.get("/api/claims/CLM-1001/execution").json()
    assert [event["kind"] for event in events] == ["start"]


def test_events_reject_untrusted_metadata(client):
    run_id = client.post("/api/claims/CLM-1001/start").json()["run_id"]
    event = {
        "run_id": run_id,
        "kind": "tool_start",
        "operation": "pay_claim",
        "status": "started",
    }
    assert client.post("/api/claims/CLM-1001/execution", json=event).status_code == 422
    event["operation"] = "read_claim"
    event["status"] = "ok"
    assert client.post("/api/claims/CLM-1001/execution", json=event).status_code == 422
    assert client.get("/api/claims/missing/execution").status_code == 404


def test_background_run_returns_a_visible_decision(client, decision, monkeypatch):
    agent_backend(monkeypatch)
    model = StubModel(messages=iter([reply("Decision", decision("refer"))]))
    monkeypatch.setattr(agent, "model", lambda: model)
    response = client.post("/api/claims/CLM-1001/run")
    assert response.status_code == 202
    assert client.get("/api/claims/CLM-1001").json()["claim"]["status"] == "decided"
    assert client.get("/api/claims/CLM-1001/execution").json()[-1]["kind"] == "complete"
    assert client.post("/api/claims/CLM-1001/run").status_code == 409


def test_background_failure_reports_only_safe_metadata(client, monkeypatch, caplog):
    agent_backend(monkeypatch)
    marker = "PRIVATE-MODEL-OUTPUT-TEST"
    model = StubModel(messages=iter([reply("Decision", {"reason": marker})]))
    monkeypatch.setattr(agent, "model", lambda: model)
    assert client.post("/api/claims/CLM-1001/run").status_code == 202
    assert client.get("/api/claims/CLM-1001").json()["claim"]["status"] == "waiting"
    events = client.get("/api/claims/CLM-1001/execution").json()
    assert events[-1]["status"] == "structured_output_validation"
    assert marker not in str(events)
    assert marker not in caplog.text
    assert "stage=structured_output_validation" in caplog.text
    assert "error_type=StructuredOutputValidationError" in caplog.text


def test_expired_failure_recovers_only_its_own_run(client):
    run_id = client.post("/api/claims/CLM-1001/start").json()["run_id"]
    with closing(connect()) as db, db:
        db.execute(
            "UPDATE claims SET run_deadline = 0 WHERE claim_id = ?", ("CLM-1001",)
        )
    response = client.post(
        "/api/claims/CLM-1001/fail",
        json={"run_id": run_id, "error_code": "timeout"},
    )
    assert response.status_code == 200
    assert client.get("/api/claims/CLM-1001").json()["claim"]["status"] == "waiting"
    assert (
        client.get("/api/claims/CLM-1001/execution").json()[-1]["status"] == "expired"
    )


def test_reporting_error_does_not_reverse_committed_payment(
    client, decision, monkeypatch
):
    agent_backend(monkeypatch)
    original_post = agent._post

    def post(path, data):
        response = original_post(path, data)
        if path.endswith("/decision"):
            raise httpx.ReadTimeout("Lost response after commit")
        return response

    monkeypatch.setattr(agent, "_post", post)
    model = StubModel(messages=iter([reply("Decision", decision("approve", 500))]))
    with pytest.raises(RuntimeError, match="recovery could not be confirmed"):
        agent.run("CLM-1001", "thread-1", model)
    detail = client.get("/api/claims/CLM-1001").json()
    assert detail["claim"]["status"] == "decided"
    assert detail["payment"]["amount_cents"] == 500
    with closing(connect()) as db:
        assert db.execute("SELECT COUNT(*) FROM payments").fetchone()[0] == 1
