"""Run full reproducible synthetic experiment; write JSON/CSV and optional chart."""
from __future__ import annotations

import csv
import hashlib
import json
import platform
import statistics
import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter_ns

from engine import ALGORITHMS, evaluate
from metrics import compute, exact_match, overconfident
from scenarios import CASES

HERE = Path(__file__).resolve().parent
RESULTS = HERE / "results"


def hash_sources() -> dict[str, str]:
    names = ("engine.py", "scenarios.py", "metrics.py", "run_experiment.py", "show_details.py", "test_experiment.py", "test_holdout.py")
    root = HERE.parents[1]
    paths = {
        "engine.py": root / "src/baseline/engine.py",
        "test_experiment.py": root / "tests/baseline/test_experiment.py",
        "test_holdout.py": root / "tests/baseline/test_holdout.py",
    }
    return {name: hashlib.sha256(paths.get(name, HERE / name).read_bytes()).hexdigest()
            for name in names}


def bench(algorithm: str, repeats=5, passes=200) -> float:
    # Diagnostic local timings only: NOT integrated product performance.
    times = []
    for _ in range(repeats):
        start = perf_counter_ns()
        for __ in range(passes):
            for case in CASES:
                evaluate(case, algorithm)
        times.append((perf_counter_ns() - start) / (passes * len(CASES) * 1000.0))
    return round(statistics.median(times), 3)


def main():
    RESULTS.mkdir(exist_ok=True)
    outcomes = {alg: {case.id: evaluate(case, alg) for case in CASES} for alg in ALGORITHMS}
    summaries = [compute(CASES, outcomes[alg], alg, bench(alg)) for alg in ALGORITHMS]
    failures = [(c.id, [r.signature() for r in outcomes["C"][c.id]], list(c.expected))
                for c in CASES if not exact_match(outcomes["C"][c.id], c.expected)]

    rows = []
    for case in CASES:
        for alg in ALGORITHMS:
            actual = outcomes[alg][case.id]
            rows.append({"scenario": case.id, "group": case.group, "description": case.description,
                         "algorithm": alg, "correct": int(exact_match(actual, case.expected)),
                         "overconfident": int(overconfident(actual, case.expected)),
                         "reference": json.dumps(list(case.expected), ensure_ascii=False),
                         "predicted": json.dumps([r.signature() for r in actual], ensure_ascii=False),
                         "reasons": "; ".join(r.reason for r in actual)})
    with (RESULTS / "per_scenario.csv").open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

    groups = defaultdict(lambda: {alg: {"correct": 0, "total": 0} for alg in ALGORITHMS})
    for row in rows:
        group_entry = groups[row["group"]][row["algorithm"]]
        group_entry["correct"] += row["correct"]
        group_entry["total"] += 1

    report = {
        "scope": "Synthetic author-designed scenarios; not legal validation, not real-world accuracy",
        "date_utc": datetime.now(timezone.utc).isoformat(),
        "python": sys.version,
        "platform": platform.platform(),
        "scenario_count": len(CASES),
        "algorithms": list(ALGORITHMS),
        "benchmark_method": "median of 5 rounds of 200 passes over all cases, process-local perf_counter_ns",
        "source_sha256": hash_sources(),
        "summaries": [s.serializable() for s in summaries],
        "groups": dict(groups),
        "full_method_reference_mismatches": failures,
    }
    (RESULTS / "results.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    (RESULTS / "scenarios.json").write_text(json.dumps([
        {"id": c.id, "group": c.group, "description": c.description,
         "expected": list(c.expected), "snapshot": c.snapshot.id,
         "snapshot_approved": sorted(c.snapshot.approved_version_ids),
         "route_complete": c.route_complete,
         "events": [{"id": e.id, "country": e.country, "kind": e.event_type,
                     "date": e.when.isoformat() if e.when else None} for e in c.events],
         "facts": {k: {"state": v.state, "value": v.value} for k, v in c.facts.items()}}
         for c in CASES], ensure_ascii=False, indent=2), encoding="utf-8")

    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        names = list(ALGORITHMS)
        x = range(len(names))
        width = 0.36
        fig, ax = plt.subplots(figsize=(8.5, 4.0))
        ax.bar([p - width/2 for p in x], [s.exact/s.total * 100 for s in summaries], width, label="Exact match")
        ax.bar([p + width/2 for p in x], [s.overconfident_count/s.total * 100 for s in summaries], width, label="Overconfident error")
        ax.set_xticks(list(x), names)
        ax.set_ylim(0, 105)
        ax.set_ylabel("Percent of 45 synthetic scenarios")
        ax.set_xlabel("Algorithm")
        ax.legend(frameon=False, loc="upper left")
        fig.tight_layout()
        fig.savefig(RESULTS / "comparison.png", dpi=165)
        plt.close(fig)
    except ImportError:
        pass

    print("SYNTHETIC EXPERIMENT ONLY — NOT LEGAL VALIDATION")
    print("Scenarios:", len(CASES), " | Full-method mismatches:", len(failures))
    print("Algorithm | Exact | Overconfident | Abstention correct | Decisive correct | Technical correct | Confidence | Median us")
    for s in summaries:
        print(f"{s.algorithm:9} | {s.exact:2}/{s.total} | {s.overconfident_count:2}/{s.total} | "
              f"{s.abstentions_exact:2}/{s.expected_abstentions} | {s.decisive_exact:2}/{s.expected_decisive} | "
              f"{s.technical_exact:2}/{s.expected_technical} | {s.all_confident:2}/{s.total} | {s.median_us_per_case:.2f}")
    print("Files:", RESULTS)
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
