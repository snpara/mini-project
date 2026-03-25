import json
from collections import defaultdict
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

    # Build ground truth: for each org, which doc_ids mention it
    gt_org_docs = defaultdict(set)
    for doc in ground_truth:
        for org in doc.get("ground_truth_organizations", []):
            gt_org_docs[org].add(doc["id"])

    if not results:
        return {"accuracy": 0.0, "correct_mentions": 0, "total_mentions": 0}

    result = results[0] if isinstance(results, list) else results

    # Build predicted: for each org, which doc_ids
    pred_org_docs = defaultdict(set)
    for org_entry in result.get("organizations", []):
        name = org_entry.get("name", "")
        doc_ids = set(org_entry.get("doc_ids", []))
        pred_org_docs[name] = doc_ids

    # Compute recall: for each ground truth (org, doc_id) pair, is it found?
    correct = 0
    total = 0
    for gt_org, gt_docs in gt_org_docs.items():
        pred_docs = set()
        for pred_org, pred_doc_ids in pred_org_docs.items():
            if pred_org.lower() == gt_org.lower():
                pred_docs = pred_doc_ids
                break
        for doc_id in gt_docs:
            total += 1
            if doc_id in pred_docs:
                correct += 1

    accuracy = correct / total if total > 0 else 0.0
    return {"accuracy": accuracy, "correct_mentions": correct, "total_mentions": total}
