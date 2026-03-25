import json
from collections import defaultdict
from docetl.utils_evaluation import register_eval


@register_eval
def evaluate(dataset_file_path: str, results_file_path: str) -> dict:
    with open(dataset_file_path) as f:
        dataset = json.load(f)
    with open(results_file_path) as f:
        results = json.load(f)

    # Compute ground truth per region
    groups = defaultdict(list)
    for item in dataset:
        groups[item["region"]].append(item)

    if not results:
        return {"accuracy": 0.0, "correct": 0, "total": 0}

    result = results[0] if isinstance(results, list) else results
    summaries = result.get("region_summaries", [])

    pred_by_region = {}
    for s in summaries:
        pred_by_region[s.get("region", "").lower()] = s

    correct = 0
    total = 0

    for region, items in groups.items():
        pred = pred_by_region.get(region.lower())
        if not pred:
            total += 3
            continue

        exp_count = len(items)
        exp_products = sorted(set(i["product"] for i in items))
        exp_revenue = round(sum(i["amount"] for i in items), 2)

        total += 1
        if pred.get("transaction_count") == exp_count:
            correct += 1

        total += 1
        pred_products = sorted(pred.get("unique_products", []))
        if pred_products == exp_products:
            correct += 1

        total += 1
        if abs(float(pred.get("total_revenue", 0)) - exp_revenue) < 0.05:
            correct += 1

    accuracy = correct / total if total > 0 else 0.0
    return {"accuracy": accuracy, "correct": correct, "total": total}
