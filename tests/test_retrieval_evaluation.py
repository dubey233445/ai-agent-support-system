import json
from pathlib import Path

import pytest

from app.services.retrieval_evaluation import evaluate_rankings


DATASET = Path(__file__).parent / "data" / "policy_questions.json"


def test_recall_at_four_and_mrr_for_ranked_results():
    cases = [
        {"question": "first", "relevant_doc_ids": ["a", "b"]},
        {"question": "second", "relevant_doc_ids": ["z"]},
    ]
    rankings = {
        "first": ["x", "a", "y", "w"],
        "second": ["x", "y", "z"],
    }

    report = evaluate_rankings(cases, lambda question, k: rankings[question], k=4)

    assert report["query_count"] == 2
    assert report["recall_at_k"] == pytest.approx(0.75)
    assert report["mrr"] == pytest.approx((0.5 + 1 / 3) / 2)


def test_labeled_dataset_covers_all_policy_documents():
    cases = json.loads(DATASET.read_text(encoding="utf-8"))
    labeled_ids = {doc_id for case in cases for doc_id in case["relevant_doc_ids"]}

    assert len(cases) == 16
    assert labeled_ids == {
        "refund_policy",
        "return_window",
        "shipping",
        "cancellation",
        "privacy",
        "refund_timing",
        "damaged",
        "shipping_cost",
    }


@pytest.mark.parametrize(
    "cases,k",
    [
        ([{"question": "question", "relevant_doc_ids": ["doc"]}], 0),
        ([{"question": "question", "relevant_doc_ids": []}], 4),
        ([], 4),
    ],
)
def test_evaluation_rejects_invalid_inputs(cases, k):
    with pytest.raises(ValueError):
        evaluate_rankings(cases, lambda question, top_k: [], k=k)
