import csv
import hashlib
from pathlib import Path
import subprocess
import sys
import tempfile
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parent
ARCHIVE = ROOT / "reference/experiment.zip"
TABLES = ("paired_metrics.csv", "agreement.csv", "item_comparison.csv")


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def read_csv(path):
    with path.open(encoding="utf-8-sig", newline="") as file:
        return list(csv.DictReader(file))


def main():
    manifest = read_csv(ROOT / "manifest.csv")
    with ZipFile(ARCHIVE) as archive:
        for row in manifest:
            actual = (ROOT / row["path"]).read_bytes()
            original = archive.read(row["original_path"].replace("ViGo", "WeGo"))
            if actual != original or sha256(actual) != row["sha256"]:
                raise ValueError(f"File mismatch: {row['path']}")
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory)
            for entry in archive.infolist():
                if not (work / entry.filename).resolve().is_relative_to(work):
                    raise ValueError(f"Unsafe archive path: {entry.filename}")
            for entry in archive.infolist():
                target = work / entry.filename.replace("WeGo", "ViGo")
                if entry.is_dir():
                    target.mkdir(parents=True, exist_ok=True)
                else:
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(archive.read(entry))
            for script in ("evaluate_run2.py", "aggregate_run2.py"):
                result = subprocess.run(
                    [sys.executable, str(work / script)],
                    cwd=work, capture_output=True, text=True, encoding="utf-8"
                )
                if result.returncode:
                    print(result.stdout, result.stderr, file=sys.stderr)
                    result.check_returncode()
            for name in TABLES:
                if read_csv(work / "results" / name) != read_csv(ROOT / "results" / name):
                    raise ValueError(f"Result mismatch: {name}")
                print(f"{name}: OK")
    rows = read_csv(ROOT / "results/item_comparison.csv")
    for block in ("M", "R", "C", "E"):
        if [r for r in rows if r["block"] == block] != read_csv(ROOT / block / "scores.csv"):
            raise ValueError(f"Scores mismatch: {block}")
    print(f"Verified files: {len(manifest)}; comparisons: {len(rows)}")


if __name__ == "__main__":
    main()
