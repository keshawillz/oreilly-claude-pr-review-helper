"""Cost per PR, read from the results of:  python eval/run_golden.py --reviewer cli"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
results = json.load(open(ROOT / "eval" / "results" / "cli.json"))

costs = []
for case in results["cases"]:
    costs.append(case["cost_usd"])

print(f"average cost per PR: ${sum(costs) / len(costs):.3f}")
print(f"total cost:          ${sum(costs):.3f}")
print(f"reviews:             {len(costs)}")
print("These are client-side estimates. Check them against your Console usage once.")
