"""Metrics for labeled retrieval evaluation."""


def evaluate_rankings(cases, retrieve, k=4):
    if k < 1:
        raise ValueError("k must be at least 1")

    results = []
    for case in cases:
        question = case.get("question")
        expected_ids = set(case.get("relevant_doc_ids", []))
        if not question or not expected_ids:
            raise ValueError("Each case needs a question and at least one relevant_doc_id")

        retrieved_ids = list(retrieve(question, k))
        top_k = retrieved_ids[:k]
        recall = len(expected_ids.intersection(top_k)) / len(expected_ids)
        reciprocal_rank = next(
            (1 / rank for rank, doc_id in enumerate(retrieved_ids, start=1) if doc_id in expected_ids),
            0.0,
        )
        results.append({
            "question": question,
            "relevant_doc_ids": sorted(expected_ids),
            "retrieved_doc_ids": retrieved_ids,
            "recall_at_k": recall,
            "reciprocal_rank": reciprocal_rank,
        })

    if not results:
        raise ValueError("The retrieval evaluation dataset is empty")

    return {
        "k": k,
        "query_count": len(results),
        "recall_at_k": sum(row["recall_at_k"] for row in results) / len(results),
        "mrr": sum(row["reciprocal_rank"] for row in results) / len(results),
        "results": results,
    }
