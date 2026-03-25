import json
from collections import defaultdict
from docetl.utils_evaluation import register_eval


@register_eval
def evaluate(dataset_file_path: str, results_file_path: str) -> dict:
    with open(dataset_file_path) as f:
        dataset = json.load(f)
    with open(results_file_path) as f:
        results = json.load(f)

    # Compute ground truth per category
    groups = defaultdict(list)
    for item in dataset:
        groups[item["category"]].append(item)

    # The reduce with _all produces a single result with category_summaries list
    if not results:
        return {"accuracy": 0.0, "correct": 0, "total": 0}

    result = results[0] if isinstance(results, list) else results
    summaries = result.get("category_summaries", [])

    # Build a lookup from the summaries
    pred_by_cat = {}
    for s in summaries:
        cat = s.get("category", "")
        pred_by_cat[cat.lower()] = s

    correct = 0
    total = 0

    for cat, items in groups.items():
        pred = pred_by_cat.get(cat.lower())
        if not pred:
            total += 5  # 5 fields missed
            continue

        exp_count = len(items)
        exp_avg_rating = round(sum(i["rating"] for i in items) / len(items), 2)
        exp_avg_price = round(sum(i["price"] for i in items) / len(items), 2)
        exp_highest = max(items, key=lambda x: x["rating"])["product"]
        exp_lowest = min(items, key=lambda x: x["rating"])["product"]

        checks = [
            pred.get("product_count") == exp_count,
            abs(float(pred.get("avg_rating", 0)) - exp_avg_rating) < 0.05,
            abs(float(pred.get("avg_price", 0)) - exp_avg_price) < 0.05,
            pred.get("highest_rated") == exp_highest,
            pred.get("lowest_rated") == exp_lowest,
        ]
        correct += sum(checks)
        total += len(checks)

    accuracy = correct / total if total > 0 else 0.0
    return {"accuracy": accuracy, "correct": correct, "total": total}
