import argparse
import csv
import hashlib
import io
import json
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "sources"


def load(path):
    return json.loads((ROOT / path).read_text(encoding="utf-8-sig"))


def digest(obj):
    return hashlib.sha256(json.dumps(obj, ensure_ascii=False, sort_keys=True,
                                     separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def raw_hash(path):
    return hashlib.sha256((ROOT / path).read_bytes()).hexdigest()


def build():
    evidence = []
    links = []
    aliases = {}
    files = [
        ("pilot", "experiments/extraction/demo/pilot_bundle.json", None),
        ("historical_1", "experiments/historical/local_capture/source_bundle.json", "experiments/historical/raw_local"),
        ("historical_2", "experiments/historical/second_capture/source_bundle.json", "experiments/historical/second_capture/raw"),
        ("R", "experiments/llm/R/sources.json", "sources/raw"),
        ("C", "experiments/llm/C/sources.json", None),
        ("E", "experiments/llm/E/sources.json", None),
    ]
    for dataset, path, raw_dir in files:
        data = load(path)
        records = data["documents"] if isinstance(data, dict) else data
        for record in records:
            alias = record.get("source_id", record.get("id"))
            url = record["url"]
            aliases[dataset, alias] = url
            snapshot_id = record.get("snapshot_id", "")
            content_hash = record.get("content_sha256", "")
            raw_sha = record.get("raw_sha256") or ""
            raw_path = ""
            if raw_dir:
                candidate = f"{raw_dir}/{alias}.html"
                if (ROOT / candidate).is_file():
                    raw_path = candidate
                elif dataset == "R":
                    candidate = f"experiments/historical/raw_local/{alias}.html"
                    if (ROOT / candidate).is_file():
                        raw_path = candidate
            if raw_path:
                if raw_hash(raw_path) != raw_sha:
                    raise ValueError(f"Raw hash mismatch: {raw_path}")
            if "paragraphs" in record:
                if digest([p["text"] for p in record["paragraphs"]]) != content_hash:
                    raise ValueError(f"Text hash mismatch: {dataset}/{alias}")
                if digest({k: v for k, v in record.items() if k != "snapshot_id"}) != snapshot_id:
                    raise ValueError(f"Snapshot hash mismatch: {dataset}/{alias}")
            evidence.append({
                "dataset": dataset, "alias": alias, "url": url,
                "publisher": record["publisher"],
                "published_on": record.get("published_on") or "",
                "observed_on": record.get("observed_on", record.get("observed", "")),
                "capture_method": record.get("capture_method") or (
                    "AUTHOR_SOURCE_SUMMARY" if dataset == "C" else "ARCHIVED_EVIDENCE_RECORD"),
                "snapshot_id": snapshot_id, "content_sha256": content_hash,
                "raw_sha256": raw_sha, "raw_path": raw_path,
                "raw_status": "verified" if raw_path else ("hash_only" if raw_sha else "not_recorded"),
                "evidence_path": path,
            })
    ids = {url: f"S{i:02}" for i, url in enumerate(sorted(set(aliases.values())), 1)}
    by_url = defaultdict(list)
    for row in evidence:
        row["source_id"] = ids[row["url"]]
        by_url[row["url"]].append(row)
    registry = []
    for url, rows in sorted(by_url.items()):
        registry.append({
            "source_id": ids[url],
            "url": url,
            "aliases": " | ".join(sorted({r["alias"] for r in rows})),
            "publishers": " | ".join(sorted({r["publisher"] for r in rows})),
            "datasets": " | ".join(sorted({r["dataset"] for r in rows})),
            "published_on": " | ".join(sorted({r["published_on"] for r in rows if r["published_on"]})),
            "observed_on": " | ".join(sorted({r["observed_on"] for r in rows if r["observed_on"]})),
        })

    def link(dataset, case, check, source, basis):
        links.append(dict(dataset=dataset, case=case, check=check, alias=source,
                          source_id=ids[aliases[dataset, source]], basis=basis))

    for row in load("experiments/llm/R/gold.json"):
        for source in row["required_source_any"]:
            link("R", row["id"], "verdict", source, "original_required_source_any")

    for dataset, path in [
        ("pilot", "experiments/extraction/config.json"),
        ("historical_1", "experiments/historical/config.json"),
        ("historical_2", "experiments/historical/config.json"),
        ("E", "experiments/llm/E/config.json"),
    ]:
        for task in load(path)["tasks"]:
            for source in task["sources"]:
                if (dataset, source) in aliases:
                    link(dataset, task["id"], "", source, "original_task_sources")
                elif dataset != "E":
                    raise KeyError((dataset, source))

    c_map = {
        "SCH_ENTRIES": ["EU_VISA"],
        "SCH_ROLLING": ["EU_CALC", "EU_CODE"],
        "FR_PASSPORT_ADULT": ["FR_VISAS", "FR_MATRIX"],
        "FR_PASSPORT_CHILD": ["FR_VISAS", "FR_MATRIX"],
        "EG_SINAI": ["EG_MID"],
        "IN_ENTRY": ["IN_PORTS"], "IN_EXIT": ["IN_PORTS"],
        "LK_REENTRY": ["LK_ETA", "LK_EXTENSION"],
        "AE_EXEMPT": ["AE_MID", "AE_TRANSIT"], "AE_PASSPORT": ["AE_MID"],
        "TR_PASSPORT": ["TR_EXEMPT", "TR_PASS"],
        "CN_TRANSIT": ["CN_TRANSIT"], "CN_EXEMPT": ["CN_EXEMPT"],
        "CN_ANY": ["CN_TRANSIT", "CN_EXEMPT"],
        "TH_TDAC_FIRST": ["TH_TDAC"], "TH_TDAC_SECOND": ["TH_TDAC"],
    }
    for case in load("experiments/llm/C/tasks.json"):
        for check in case["checks"]:
            for source in c_map[check]:
                link("C", case["id"], check, source, "index_from_source_summaries")
    config = load("experiments/llm/E/config.json")
    e_tasks = {t["id"]: t["sources"] for t in config["tasks"]}
    for case in load("experiments/llm/E/tasks.json"):
        for source in e_tasks[case["task_id"]]:
            link("E", case["task_id"], case["id"], source, "diagnostic_parent_task_sources")

    return {"registry.csv": registry, "evidence.csv": evidence, "links.csv": links}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    for filename, rows in build().items():
        buffer = io.StringIO(newline="")
        writer = csv.DictWriter(buffer, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
        data = buffer.getvalue().encode("utf-8-sig")
        path = OUT / filename
        if args.check:
            if path.read_bytes() != data:
                raise ValueError(f"Registry mismatch: {filename}")
        else:
            path.write_bytes(data)
        print(f"{filename}: {len(rows)}")


if __name__ == "__main__":
    main()
