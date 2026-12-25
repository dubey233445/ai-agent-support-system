from datetime import datetime, timezone
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from app import main


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(main.app.router, "on_startup", [])
    monkeypatch.setattr(main.app.router, "on_shutdown", [])
    with TestClient(main.app) as test_client:
        yield test_client


class FakeCursor:
    def __init__(self, rows):
        self.rows = rows

    def fetchall(self):
        return self.rows


class FakeConnection:
    def __init__(self, rows):
        self.rows = rows

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        return False

    def execute(self, query, params=None):
        return FakeCursor(self.rows)


class FakeWorkflow:
    def __init__(self, interrupts=None):
        self.interrupts = interrupts or []
        self.invocations = []

    def get_state(self, config):
        return SimpleNamespace(interrupts=self.interrupts)

    def invoke(self, payload, config=None):
        self.invocations.append((payload, config))


def test_home_serves_chat_ui(client):
    response = client.get("/")

    assert response.status_code == 200
    assert "How can we help?" in response.text


def test_health_reports_workflow_readiness(client, monkeypatch):
    monkeypatch.setattr(main, "workflow", object())

    response = client.get("/api/health")

    assert response.status_code == 200
    assert response.json()["ok"] is True
    assert response.json()["semantic_memory_namespace"] == "customer-memory"


def test_orders_returns_normalized_amounts(client, monkeypatch):
    rows = [{"id": "ORD-1002", "status": "Delayed", "amount": Decimal("129.00"), "refunded": False}]
    monkeypatch.setattr(main, "connect", lambda: FakeConnection(rows))

    response = client.get("/api/orders")

    assert response.status_code == 200
    assert response.json()["orders"][0]["amount"] == 129.0


def test_knowledge_lists_policy_documents(client, monkeypatch):
    monkeypatch.setattr(
        main,
        "policies",
        lambda: [{"id": "shipping", "title": "Shipping and delivery", "body": "Policy text"}],
    )

    response = client.get("/api/knowledge")

    assert response.status_code == 200
    assert response.json() == {
        "documents": [{"id": "shipping", "title": "Shipping and delivery"}],
        "source": "pinecone",
    }


def test_events_returns_serialized_timestamps(client, monkeypatch):
    created_at = datetime(2026, 1, 1, tzinfo=timezone.utc)
    monkeypatch.setattr(
        main,
        "connect",
        lambda: FakeConnection([{"kind": "answer_agent", "detail": {"intent": "status"}, "created_at": created_at}]),
    )

    response = client.get("/api/events/thread-1")

    assert response.status_code == 200
    assert response.json()[0]["created_at"] == "2026-01-01T00:00:00+00:00"


def test_history_returns_saved_messages(client, monkeypatch):
    messages = [{"role": "user", "content": "Where is ORD-1002?"}]
    monkeypatch.setattr(main, "history", lambda thread_id: messages)

    response = client.get("/api/history/thread-1")

    assert response.status_code == 200
    assert response.json() == messages


def test_memory_returns_thread_facts(client, monkeypatch):
    monkeypatch.setattr(main, "facts", lambda thread_id: {"order_id": "ORD-1002"})

    response = client.get("/api/memory/thread-1")

    assert response.status_code == 200
    assert response.json()["facts"] == {"order_id": "ORD-1002"}
    assert response.json()["thread_id"] == "thread-1"


def test_refund_requests_serializes_amount_and_timestamps(client, monkeypatch):
    created_at = datetime(2026, 1, 1, tzinfo=timezone.utc)
    rows = [{
        "id": "request-1",
        "order_id": "ORD-1002",
        "decision": "pending",
        "amount": Decimal("129.00"),
        "created_at": created_at,
        "decided_at": None,
    }]
    monkeypatch.setattr(main, "connect", lambda: FakeConnection(rows))

    response = client.get("/api/refund-requests/thread-1")

    assert response.status_code == 200
    assert response.json()[0]["amount"] == 129.0
    assert response.json()[0]["decided_at"] is None


def test_chat_runs_workflow_and_returns_answer(client, monkeypatch):
    workflow = FakeWorkflow()
    monkeypatch.setattr(main, "workflow", workflow)
    monkeypatch.setattr(main, "validate", lambda question: question)
    monkeypatch.setattr(main, "extract_facts", lambda question: {})
    monkeypatch.setattr(main, "message", Mock())
    monkeypatch.setattr(main, "view", lambda thread_id: {
        "thread_id": thread_id,
        "status": "completed",
        "answer": "Order ORD-1002 is delayed.",
    })

    response = client.post("/api/chat", json={"question": "Where is ORD-1002?"})

    assert response.status_code == 200
    assert response.json()["status"] == "completed"
    assert response.json()["answer"] == "Order ORD-1002 is delayed."
    assert workflow.invocations[0][0]["question"] == "Where is ORD-1002?"


def test_chat_returns_safe_response_for_guardrail_block(client, monkeypatch):
    event = Mock()

    def reject_question(question):
        raise ValueError("blocked")

    monkeypatch.setattr(main, "validate", reject_question)
    monkeypatch.setattr(main, "event", event)

    response = client.post("/api/chat", json={"question": "unsafe request"})

    assert response.status_code == 200
    assert response.json()["answer"] == "I cannot help with that request."
    event.assert_called_once()


def test_chat_rejects_empty_question(client):
    response = client.post("/api/chat", json={"question": ""})

    assert response.status_code == 422


def test_approve_resumes_pending_workflow(client, monkeypatch):
    workflow = FakeWorkflow(interrupts=[{"type": "refund_approval"}])
    monkeypatch.setattr(main, "workflow", workflow)
    monkeypatch.setattr(main, "view", lambda thread_id: {
        "thread_id": thread_id,
        "status": "completed",
        "answer": "Refund approved.",
    })
    message = Mock()
    monkeypatch.setattr(main, "message", message)

    response = client.post(
        "/api/approve",
        json={"thread_id": "thread-1", "approved": True},
    )

    assert response.status_code == 200
    assert response.json()["answer"] == "Refund approved."
    assert len(workflow.invocations) == 1
    message.assert_called_once_with("thread-1", "assistant", "Refund approved.")


def test_approve_returns_conflict_without_pending_approval(client, monkeypatch):
    monkeypatch.setattr(main, "workflow", FakeWorkflow())

    response = client.post(
        "/api/approve",
        json={"thread_id": "thread-1", "approved": True},
    )

    assert response.status_code == 409
