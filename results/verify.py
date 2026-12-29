import csv
import hashlib
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results"
LLM = ROOT / "experiments/llm"
ARCHIVE = LLM / "reference/experiment.zip"
MODELS = [
    "ChatGPT 6.2 High", "ChatGPT Free, без мышления", "ChatGPT Free, мышление",
    "DeepSeek, мышление + поиск", "DeepSeek, без мышления и поиска", "Gemini Auto",
    "Claude 5.6 Sonnet", "Алиса", "Grok Fast", "Qwen 4 Max, мышление",
]


def rows(path):
    with path.open(encoding="utf-8-sig", newline="") as file:
        return list(csv.reader(file))[1:]


def records(path):
    with path.open(encoding="utf-8-sig", newline="") as file:
        return list(csv.DictReader(file))


def check(condition, message):
    if not condition:
        raise ValueError(message)


def verify_tables(archive):
    selection = [
        ["|T|=1,|U|=0", "SELECTED"],
        ["|T|≥2", "VERSION_OVERLAP"],
        ["|T|≤1,|U|≥1", "UNKNOWN"],
        ["|T|=0,|U|=0", "NOT_APPLICABLE"],
    ]
    check(rows(OUT / "selection.csv") == selection, "Selection table")
    baseline = json.loads((ROOT / "experiments/algorithm/results/results.json").read_text())
    actual = rows(OUT / "algorithm.csv")
    check(len(actual) == len(baseline["summaries"]), "Algorithm count")
    for row, item in zip(actual, baseline["summaries"]):
        expected_pct = round(100 * item["exact"] / item["total"], 2)
        check(row[0].split(" – ")[0] == item["algorithm"] and
              int(row[1]) == item["exact"] and
              float(row[2].replace(",", ".")) == expected_pct and
              int(row[3]) == item["overconfident_count"], row[0])

    def archived(name):
        return json.loads(archive.read("run1/" + name.replace("ViGo", "WeGo")))

    baseline_m = archived("ViGo_main_review/results/summary.json")[0]["exact"]
    baseline_r = archived("ViGo_final_review/reference/results/vigo_summary.json")["ALL"]["correct"]
    baseline_c = archived("ViGo_complex_routes/results/vigo_summary.json")["check_correct"]
    llm = rows(OUT / "llm.csv")
    check(llm[0] == ["WeGo", str(baseline_m), str(baseline_r), str(baseline_c), "–"], "WeGo row")
    paired = records(LLM / "results/paired_metrics.csv")
    agreement = records(LLM / "results/agreement.csv")
    check(len(paired) == len(agreement) == len(MODELS), "Configuration count")
    extraction = rows(OUT / "extraction.csv")
    stability = rows(OUT / "agreement.csv")

    def pair(item, key):
        return f"{item[key + '_run1']} → {item[key + '_run2']}"

    for i, (name, p, a) in enumerate(zip(MODELS, paired, agreement)):
        check(p["configuration"] == a["configuration"], name + " order")
        c_note = "*" if p["C_followup_actual_run"] == "3" else ""
        expected = [name, pair(p, "M_strict"), pair(p, "R_verdict"),
                    pair(p, "C_checks") + c_note, pair(p, "E_diagnostics")]
        check(llm[i+1] == expected, name + " LLM table")
        check(extraction[i] == [name, pair(p, "E_formal_valid"),
                                pair(p, "E_valid_and_all_diagnostics")], name + " extraction table")
        check(stability[i] == [name, a["M_same_structured_30"], a["R_same_verdicts_18"],
                               a["C_same_verdicts_24"] + c_note, a["E_same_diagnostic_outcomes_20"]],
              name + " agreement table")
    print("Five article tables: OK")


def repeat(archive):
    prefix = "run1/WeGo_main_review/"
    output_names = ("vigo.jsonl", "vigo_details.json")
    original = {name: archive.read(prefix + "results/" + name) for name in output_names}
    with tempfile.TemporaryDirectory() as directory:
        work = Path(directory)
        for entry in archive.infolist():
            if not entry.filename.startswith(prefix):
                continue
            relative = entry.filename[len(prefix):].replace("WeGo", "ViGo")
            target = work / relative
            check(target.resolve().is_relative_to(work), "Unsafe archive path")
            if entry.is_dir():
                target.mkdir(parents=True, exist_ok=True)
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(archive.read(entry))
        results = []
        for seed in ("1", "2", "3"):
            subprocess.run([sys.executable, str(work / "run_vigo.py")], cwd=work,
                           env={**os.environ, "PYTHONHASHSEED": seed},
                           check=True, capture_output=True)
            hashes = {}
            for name in output_names:
                data = (work / "results" / name).read_bytes()
                check(data == original[name], f"Replay mismatch: {seed}/{name}")
                hashes[name] = hashlib.sha256(data).hexdigest()
            results.append([seed, len(original["vigo.jsonl"].splitlines()),
                            hashes["vigo.jsonl"], hashes["vigo_details.json"]])
        check(results == [[r[0], int(r[1]), r[2], r[3]] for r in rows(OUT / "reproducibility.csv")],
              "Reproducibility table")
        print("Reproducibility: 90/90, both outputs byte-identical")


def main():
    figures = ROOT / "figures"
    for line in (figures / "sha256.txt").read_text().splitlines():
        expected, name = line.split()
        check(hashlib.sha256((figures / name).read_bytes()).hexdigest() == expected,
              "Figure mismatch: " + name)
    with ZipFile(ARCHIVE) as archive:
        verify_tables(archive)
        repeat(archive)


if __name__ == "__main__":
    main()
