# Research results

| Table | English | Original |
|---|---|---|
| 1. Applicable version selection | [selection.en.csv](selection.en.csv) | [selection.csv](selection.csv) |
| 2. Algorithm variants | [algorithm.en.csv](algorithm.en.csv) | [algorithm.csv](algorithm.csv) |
| 3. Comparison with language models | [llm.en.csv](llm.en.csv) | [llm.csv](llm.csv) |
| 4. Rule extraction | [extraction.en.csv](extraction.en.csv) | [extraction.csv](extraction.csv) |
| 5. Agreement between runs | [agreement.en.csv](agreement.en.csv) | [agreement.csv](agreement.csv) |
| Reproducibility | [reproducibility.csv](reproducibility.csv) | Same file |

English tables translate labels only. The values in the original result files are preserved. In Table 4, both metrics report first → second run; the second metric counts candidates passing structural validation and all diagnostic checks.

From the repository root:

```bash
python run.py results
```

Detailed results and underlying data are in [experiments/](../experiments/). The data sources for the tables are listed in [provenance.json](provenance.json).

The asterisk for Claude denotes the selected pair of runs in set C. Reproducibility was assessed with three executions of the same 30-scenario set, not 90 independent tasks.

[Русский](README.md)
