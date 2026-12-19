import json

import pytest

from enterprise_kb.retrieval.ingest import Ingestor, chunk_markdown
from enterprise_kb.retrieval.service import RetrievalService


class Vector(list):
    def tolist(self):
        return list(self)


class Embedder:
    def get_sentence_embedding_dimension(self):
        return 2

    def encode(self, value):
        if isinstance(value, str):
            return Vector([1.0, 0.0])
        return [Vector([1.0, 0.0]) for _ in value]


class Response:
    status_code = 200

    def raise_for_status(self):
        pass

    def json(self):
        return {"result": {"points_count": 0}}


class FakeClient:
    def get(self, url):
        return Response()


class FakeService:
    endpoint = "http://example/collections/test"
    client = FakeClient()
    embedder = Embedder()

    def __init__(self):
        self.points = {}

    def request(self, method, path, body):
        if path == "/points?wait=true":
            self.points.update({point["id"]: point for point in body["points"]})
        if path == "/points/delete?wait=true":
            for point_id in body["points"]:
                self.points.pop(point_id, None)


def test_ingestion_add_update_delete_and_idempotency(tmp_path):
    corpus = tmp_path / "corpus"
    corpus.mkdir()
    document = corpus / "example.md"
    prefix = "---\ntitle: Example\nsource: original\nversion: '1'\nlicense: CC0\n---\n"
    document.write_text(prefix + "First content", encoding="utf-8")
    store = FakeService()
    ingestor = Ingestor(store, tmp_path / "manifest.json")

    assert ingestor.sync(corpus)["added"] == 1
    old_ids = set(store.points)
    assert ingestor.sync(corpus)["unchanged"] == 1
    assert set(store.points) == old_ids
    document.write_text(prefix + "Changed content", encoding="utf-8")
    assert ingestor.sync(corpus)["updated"] == 1
    assert old_ids.isdisjoint(store.points)
    document.unlink()
    assert ingestor.sync(corpus, allow_empty=True)["deleted"] == 1
    assert not store.points
    assert json.loads((tmp_path / "manifest.json").read_text())["documents"] == {}


def test_chunking_keeps_fenced_code_intact():
    text = "# Example\n\nDescription\n\n```python\nprint('hello')\nprint('world')\n```\n\nAfterwards"
    chunks = chunk_markdown(text, max_words=3, overlap_words=1)
    assert any("```python\nprint('hello')\nprint('world')\n```" in chunk for chunk in chunks)


def test_ingestion_rejects_manifest_from_another_corpus(tmp_path):
    first = tmp_path / "first"
    second = tmp_path / "second"
    first.mkdir()
    second.mkdir()
    document = "---\ntitle: Example\nsource: original\nversion: '1'\nlicense: CC0\n---\nContent"
    (first / "example.md").write_text(document, encoding="utf-8")
    (second / "example.md").write_text(document, encoding="utf-8")
    ingestor = Ingestor(FakeService(), tmp_path / "manifest.json")
    ingestor.sync(first)
    with pytest.raises(ValueError, match="another corpus"):
        ingestor.sync(second)


def test_hybrid_query_uses_two_prefetches_and_reranks():
    service = RetrievalService(embedder=Embedder(), reranker=type("Reranker", (), {"predict": lambda self, pairs: [0.1, 0.9]})())
    captured = {}

    def request(method, path, body):
        captured.update(body)
        return {"result": {"points": [
            {"id": "one", "score": 0.5, "payload": {"text": "first"}},
            {"id": "two", "score": 0.4, "payload": {"text": "second"}},
        ]}}

    service.request = request
    results = service.search("question", limit=1)
    assert [item["using"] for item in captured["prefetch"]] == ["dense", "text"]
    assert captured["query"] == {"rrf": {}}
    assert results[0]["id"] == "two"
    assert results[0]["rerank_score"] == 0.9
