import os
from typing import Literal
from urllib.parse import quote

import httpx


class RetrievalService:
    def __init__(self, url=None, collection=None, client=None, embedder=None, reranker=None):
        self.url = (url or os.getenv("QDRANT_URL", "http://localhost:6333")).rstrip("/")
        self.collection = collection or os.getenv("QDRANT_COLLECTION", "enterprise_kb")
        self.client = client or httpx.Client(timeout=30.0)
        self._embedder = embedder
        self._reranker = reranker

    @property
    def endpoint(self):
        return f"{self.url}/collections/{quote(self.collection, safe='')}"

    @property
    def embedder(self):
        if self._embedder is None:
            from sentence_transformers import SentenceTransformer

            self._embedder = SentenceTransformer("sentence-transformers/all-MiniLM-L6-v2")
        return self._embedder

    @property
    def reranker(self):
        if self._reranker is None:
            from sentence_transformers import CrossEncoder

            self._reranker = CrossEncoder("cross-encoder/ms-marco-MiniLM-L-6-v2")
        return self._reranker

    def request(self, method, path, body=None):
        response = self.client.request(method, self.endpoint + path, json=body)
        response.raise_for_status()
        return response.json()

    def search(self, query: str, mode: Literal["dense", "keyword", "hybrid"] = "hybrid", limit: int = 3, rerank: bool = True):
        if mode not in {"dense", "keyword", "hybrid"}:
            raise ValueError("Unknown retrieval mode")
        if not query.strip() or limit < 1:
            raise ValueError("Query and positive limit are required")
        candidate_limit = max(20, limit) if rerank or mode == "hybrid" else limit
        dense = None
        if mode in {"dense", "hybrid"}:
            dense = self.embedder.encode(query).tolist()
        keyword_query = {"query": {"text": query}, "using": "text", "limit": candidate_limit}
        dense_query = {"query": dense, "using": "dense", "limit": candidate_limit}
        if mode == "hybrid":
            body = {"prefetch": [dense_query, keyword_query], "query": {"rrf": {}}, "limit": candidate_limit}
        else:
            body = dense_query if mode == "dense" else keyword_query
        body["with_payload"] = True
        points = self.request("POST", "/points/query", body)["result"]["points"]
        results = [{**point["payload"], "id": str(point["id"]), "score": point["score"]} for point in points]
        if rerank and results:
            scores = self.reranker.predict([(query, result["text"]) for result in results])
            for result, score in zip(results, scores, strict=True):
                result["rerank_score"] = float(score)
            results.sort(key=lambda result: result["rerank_score"], reverse=True)
        return results[:limit]
