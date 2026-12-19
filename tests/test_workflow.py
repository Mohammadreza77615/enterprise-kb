from fastapi.testclient import TestClient

from enterprise_kb.api import app
from enterprise_kb.llm import ProviderError
from enterprise_kb.models import GeneratedAnswer
from enterprise_kb.tickets import initialize, lookup
from enterprise_kb.workflow import build_workflow


class Retriever:
    def __init__(self, evidence=None):
        self.evidence = evidence if evidence is not None else [{"id": "chunk-1", "text": "The deployment requires approval.", "title": "Deploy", "source": "example.md", "version": "1"}]

    def search(self, query, mode, limit):
        return self.evidence


class Provider:
    def __init__(self, answer):
        self.answer = answer

    def generate(self, query, evidence):
        return self.answer, {"eval_count": 10}


def run(answer, evidence=None, query="How are deployments approved?"):
    workflow = build_workflow(Retriever(evidence), Provider(answer), lambda ticket_id: None)
    return workflow.invoke({"query": query, "request_id": "test", "trace": []})["response"]


def test_document_citation_is_resolved_and_trace_records_real_nodes():
    answer = GeneratedAnswer(status="answered", answer="Approval is required.", citation_ids=["chunk-1"])
    response = run(answer)
    assert response.status == "answered"
    assert response.citations[0].source == "example.md"
    assert [entry["node"] for entry in response.trace] == ["route", "retrieval", "generation"]
    assert response.token_usage == {"eval_count": 10}


def test_unknown_citations_refuse():
    answer = GeneratedAnswer(status="answered", answer="Made up", citation_ids=["wrong"])
    assert run(answer).refusal_reason == "invalid_citation"


def test_no_evidence_refuses_without_generation():
    answer = GeneratedAnswer(status="answered", answer="Unused", citation_ids=[])
    assert run(answer, evidence=[]).refusal_reason == "no_evidence"


def test_provider_refusal_is_preserved():
    answer = GeneratedAnswer(status="refused", answer="I cannot tell.", refusal_reason="missing evidence")
    assert run(answer).status == "refused"


def test_ticket_database_is_read_only_and_parameterized(tmp_path):
    path = tmp_path / "tickets.sqlite"
    initialize(path)
    assert lookup("TKT-1001", path)["status"] == "open"
    assert lookup("TKT-1001' OR 1=1 --", path) is None
    assert lookup("TKT-9999", path) is None


def test_http_validation_and_request_id():
    app.dependency_overrides.clear()
    with TestClient(app) as client:
        assert client.get("/health").json() == {"status": "ok"}
        response = client.post("/query", json={"query": "   "})
        assert response.status_code == 422
        assert response.headers["X-Request-ID"]


def test_ticket_via_api(monkeypatch):
    workflow = build_workflow(Retriever(), Provider(None), lambda ticket_id: {"id": ticket_id, "subject": "Example", "status": "open"})
    monkeypatch.setattr("enterprise_kb.api.get_workflow", lambda: workflow)
    with TestClient(app) as client:
        response = client.post("/query", json={"query": "Show TKT-1001"})
    assert response.status_code == 200
    assert response.json()["route"] == "ticket"
    assert response.json()["request_id"] == response.headers["X-Request-ID"]


def test_provider_failure_returns_safe_503(monkeypatch):
    class FailingProvider:
        def generate(self, query, evidence):
            raise ProviderError("private diagnostic")

    workflow = build_workflow(Retriever(), FailingProvider())
    monkeypatch.setattr("enterprise_kb.api.get_workflow", lambda: workflow)
    with TestClient(app) as client:
        response = client.post("/query", json={"query": "How do deployments work?"})
    assert response.status_code == 503
    assert "private diagnostic" not in response.text


def test_retrieval_failure_returns_safe_503(monkeypatch):
    class FailingRetriever:
        def search(self, query, mode, limit):
            raise RuntimeError("private diagnostic")

    workflow = build_workflow(FailingRetriever(), Provider(None))
    monkeypatch.setattr("enterprise_kb.api.get_workflow", lambda: workflow)
    with TestClient(app) as client:
        response = client.post("/query", json={"query": "How do deployments work?"})
    assert response.status_code == 503
    assert "private diagnostic" not in response.text
