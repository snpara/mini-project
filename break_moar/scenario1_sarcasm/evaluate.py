import json
from pathlib import Path
from docetl.utils_evaluation import register_eval


@register_eval
def evaluate(dataset_file_path: str, results_file_path: str) -> dict:
    # Ground truth is in ground_truth.json (same directory as data.json)
    gt_path = Path(dataset_file_path).parent / "ground_truth.json"
    with open(gt_path) as f:
        ground_truth = json.load(f)
    with open(results_file_path) as f:
        results = json.load(f)

    gt_positive = {d["id"] for d in ground_truth if d["ground_truth_sentiment"] == "positive"}
    gt_negative = {d["id"] for d in ground_truth if d["ground_truth_sentiment"] == "negative"}

    if not results:
        return {"accuracy": 0.0, "correct": 0, "total": 0}

    result = results[0] if isinstance(results, list) else results
    pred_positive = set(result.get("positive_reviews", []))

    all_ids = gt_positive | gt_negative
    correct = sum(1 for doc_id in all_ids if (doc_id in gt_positive) == (doc_id in pred_positive))
    total = len(all_ids)

    accuracy = correct / total if total > 0 else 0.0
    return {"accuracy": accuracy, "correct": correct, "total": total}
