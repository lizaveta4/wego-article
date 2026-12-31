# Historical changes in travel requirements

The experiment uses official publications documenting changes to Chinese transit rules and UK entry requirements. The texts are compared and the same itinerary is checked against two catalog snapshots.

- `config.json` – sources and settings.
- `cases.json` – scenarios and reference answers.
- `historical_windows.json` – rule validity intervals.
- `local_capture/`, `raw_local/`, `second_capture/` – saved texts and HTML pages.
- `evidence/` – source comparison results.
- `results/` – scenario evaluation results.
- `reference/` – original module; the algorithm snapshot is in [../extraction/engine_snapshot/](../extraction/engine_snapshot/).

From the repository root:

```bash
python run.py historical
```

The experiment runs offline; all 23 control scenarios matched the reference answers.

To check saved HTML pages:

```bash
python run.py monitoring local --observed 2026-12-24 --directory replay_capture
```

For a new capture, use `scan` with the actual capture date, a new output directory and the preceding snapshot (`--previous`).

The historical experiment compares dated publications, rather than observations of a single URL at the exact moment of a rule change. Text changes require content review. Automatic rule approval and continuous background monitoring are not implemented.

[Русский](README.md)
