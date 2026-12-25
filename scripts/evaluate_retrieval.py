"""Run Recall@4 and MRR against the configured Pinecone policy index."""

import json
from pathlib import Path

from app.services.memory import embedding, index
from app.services.retrieval_evaluation import evaluate_rankings


DATASET_PATH = Path(__file__).resolve().parents[1] / "tests" / "data" / "policy_questions.json"


def retrieve_policy_ids(question, top_k):
    result = index().query(
        vector=embedding(question),
        top_k=top_k,
        include_metadata=False,
        namespace="company-policy",
    )
    return [match.id for match in result.matches]


def main():
    cases = json.loads(DATASET_PATH.read_text(encoding="utf-8"))
    report = evaluate_rankings(cases, retrieve_policy_ids, k=4)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
