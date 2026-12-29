import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
TASKS = (
    "tests", "algorithm", "extended", "demo", "extraction", "revalidate",
    "historical", "llm", "sources", "results",
)
FILES = (
    "experiments/algorithm/results/per_scenario.csv",
    "experiments/algorithm/results/scenarios.json",
    "experiments/extended/results/expanded_demo.json",
    "experiments/extended/results/demo.json",
    "experiments/extraction/demo/author_candidates.json",
    "experiments/extraction/results/author_validation.json",
    "experiments/extraction/results/author_demo_receipts.json",
    "experiments/extraction/results/author_demo_checks.json",
    "experiments/extraction/results/revalidation_summary.csv",
    "experiments/extraction/results/revalidation_v02.json",
    "experiments/historical/results/author_candidates.json",
    "experiments/historical/results/validation.json",
    "experiments/historical/results/historical_demo_receipts.json",
    "experiments/historical/results/historical_replay.json",
)


def stable_metrics(path):
    report = json.loads(path.read_text(encoding="utf-8"))
    return {
        "scenario_count": report["scenario_count"],
        "algorithms": report["algorithms"],
        "summaries": [
            {k: v for k, v in row.items() if k != "median_us_per_case"}
            for row in report["summaries"]
        ],
        "groups": report["groups"],
        "full_method_reference_mismatches": report["full_method_reference_mismatches"],
    }


def main():
    with tempfile.TemporaryDirectory(prefix="wego-") as directory:
        work = Path(directory) / "research"
        shutil.copytree(ROOT, work, ignore=shutil.ignore_patterns(
            ".git", "__pycache__", "*.pyc", ".venv", ".pytest_cache"
        ))
        for task in TASKS:
            print(f"\n=== {task} ===", flush=True)
            subprocess.run([sys.executable, str(work / "run.py"), task], cwd=work, check=True)
        for name in FILES:
            if (work / name).read_bytes() != (ROOT / name).read_bytes():
                raise ValueError(f"Result mismatch: {name}")
        report = "experiments/algorithm/results/results.json"
        if stable_metrics(work / report) != stable_metrics(ROOT / report):
            raise ValueError("Algorithm metrics mismatch")
    print(f"\nOK: {len(TASKS)} checks; {len(FILES)} output files byte-identical; algorithm metrics match.")


if __name__ == "__main__":
    main()
