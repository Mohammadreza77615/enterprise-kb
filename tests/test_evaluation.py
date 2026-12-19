import pytest

from enterprise_kb.evaluation import evaluate, percentile, score_ranking


def test_score_ranking_deduplicates_and_calculates_recall_and_rank():
    result = score_ranking({"a", "c"}, ["x", "x", "a", "c"], 3)
    assert result == {"recall": 1.0, "reciprocal_rank": 0.5}


def test_evaluation_excludes_unlabeled_cases_and_reports_measured_latency():
    cases = [
        {"id": "1", "category": "conceptual", "query": "one", "relevant_documents": ["a"]},
        {"id": "2", "category": "out-of-domain", "query": "two", "relevant_documents": []},
        {"id": "3", "category": "conceptual", "query": "three", "relevant_documents": ["b"]},
    ]
    results = {"one": ["x", "a"], "three": ["missing"]}
    report = evaluate(cases, lambda query, limit: results[query])
    assert report["count"] == 2
    assert report["recall_at_5"] == 0.5
    assert report["recall_at_10"] == 0.5
    assert report["mrr_at_10"] == 0.25
    assert report["skipped"] == [{"id": "2", "category": "out-of-domain"}]
    assert report["latency_ms_p95"] >= 0


def test_invalid_cases_and_search_errors_are_not_hidden():
    with pytest.raises(ValueError):
        score_ranking([], ["a"], 5)
    with pytest.raises(ValueError):
        evaluate([], lambda query, limit: [])
    with pytest.raises(RuntimeError):
        evaluate([{"id": "1", "category": "x", "query": "x", "relevant_documents": ["a"]}],
                 lambda query, limit: (_ for _ in ()).throw(RuntimeError("unavailable")))


def test_percentile_nearest_rank():
    assert percentile([4, 1, 2, 3], 50) == 2
    assert percentile([4, 1, 2, 3], 95) == 4
