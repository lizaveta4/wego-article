# Rule extraction

Language models extract requirements from official texts as JSON candidates. The candidates are checked for structure and content before inclusion in the catalog.

- `prompt.txt` – extraction instructions.
- `config.json` – rule structure and settings.
- `demo/` – example rules and control scenarios.
- `results/` – validation results.
- `reference/` and `reference_experiment/` – original experiment materials.
- `engine_snapshot/` – algorithm version used in the experiment; checksums are in `engine_hashes.json`.

From the repository root:

```bash
python run.py extraction
python run.py revalidate
```

The first command runs the validation demo. The second reevaluates previously extracted rules. After the schema was refined, the number of structurally valid candidates rose from 15 to 17 out of 18, and the number passing both structural and diagnostic checks rose from 10 to 12. The original responses and 120 diagnostic checks were unchanged.

The prototype exchanges files with the LLM. Structural validation does not replace content review. For a new online capture, use `python run.py capture`.

[Русский](README.md)
