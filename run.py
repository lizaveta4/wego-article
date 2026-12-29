import argparse
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
PATHS = [
    ROOT / "src",
    ROOT / "src/baseline",
    ROOT / "experiments/algorithm",
    ROOT / "experiments/extended",
]


def run(*args, dataset="extraction"):
    env = os.environ.copy()
    env["PYTHONPATH"] = os.pathsep.join(map(str, PATHS))
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["WEGO_DATASET"] = dataset
    return subprocess.call([sys.executable, *args], cwd=ROOT, env=env)


def main():
    if sys.argv[1:2] == ["ingestion"]:
        return run("src/ingestion.py", *sys.argv[2:])
    if sys.argv[1:2] == ["monitoring"]:
        return run("src/monitoring.py", *sys.argv[2:], dataset="historical")
    if sys.argv[1:2] == ["historical-ingestion"]:
        return run("src/ingestion.py", *sys.argv[2:], dataset="historical")
    parser = argparse.ArgumentParser()
    parser.add_argument("task", choices=["tests", "algorithm", "extended", "demo", "details", "extraction", "revalidate", "capture", "ingestion", "monitoring", "historical-ingestion", "historical", "llm", "sources", "results", "verify"])
    parser.add_argument("scenarios", nargs="*")
    args = parser.parse_args()
    if args.scenarios and args.task not in ("details", "ingestion"):
        parser.error("Extra arguments are accepted for details and ingestion.")
    if args.task == "tests":
        codes = [run("-m", "unittest", "discover", "-s", f"tests/{group}")
                 for group in ("baseline", "extended", "extraction")]
        codes.append(run("-m", "unittest", "discover", "-s", "tests/historical", dataset="historical"))
        return int(any(codes))
    if args.task == "sources":
        return run("sources/build.py", "--check")
    if args.task == "historical":
        return run("src/monitoring.py", "demo", dataset="historical")
    script = {
        "verify": "verify.py",
        "results": "results/verify.py",
        "llm": "experiments/llm/reproduce.py",
        "algorithm": "experiments/algorithm/run_experiment.py",
        "extended": "experiments/extended/scenario_suite.py",
        "demo": "experiments/extended/demo.py",
        "details": "experiments/algorithm/show_details.py",
        "extraction": "experiments/extraction/run_author_demo.py",
        "revalidate": "experiments/extraction/revalidate_previous.py",
        "capture": "experiments/extraction/prepare_full.py",
        "ingestion": "src/ingestion.py",
    }[args.task]
    return run(script, *args.scenarios)


if __name__ == "__main__":
    raise SystemExit(main())
