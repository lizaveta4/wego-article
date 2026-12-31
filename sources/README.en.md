# Official sources

| File | Contents |
|---|---|
| [registry.csv](registry.csv) | Official source register |
| [evidence.csv](evidence.csv) | Information on archived materials |
| [links.csv](links.csv) | Links between sources and control tasks |
| [raw/](raw/) | Archived HTML pages |

From the repository root:

```bash
python run.py sources
```

Evidence status:

- `verified` – the archived HTML checksum matches the register.
- `hash_only` – the text and original HTML checksum are available, but not the original HTML.
- `not_recorded` – no original HTML checksum was recorded.

The register covers several experiments. Source links for R, E and the historical experiment come from the original tasks; links for C were compiled from the saved scenario descriptions. These materials reflect requirements at the time of the study, not current travel advice.

[Русский](README.md)
