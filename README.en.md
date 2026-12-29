# WeGo

Research prototype of a hybrid method for automated assessment of international travel requirements.

**Authors:** Elizaveta Novobranova and Ekaterina Popova, RTU MIREA.

The prototype separates LLM-based rule extraction and review from deterministic evaluation of approved, versioned rules. It selects a rule version at the date of each travel event, assesses conditions and exceptions, handles missing information and explains the result.

## Reproduce the experiments

Python 3.12 (tested with Python 3.12.16); no additional dependencies are required for verification.

```bash
python run.py verify
```

The command runs offline in a temporary copy and preserves the archived results. It checks the unit tests, synthetic cases, extraction and historical experiments, saved LLM evaluations, source registry and article tables.

## Materials

- [Source code](src/) and [tests](tests/)
- [Algorithm experiments](experiments/algorithm/) and [extended scenarios](experiments/extended/)
- [Extraction](experiments/extraction/README.md) and [historical replay](experiments/historical/README.md)
- [LLM benchmark](experiments/llm/README.md): prompts, scenarios, reference answers, original model responses and scores
- [Official source registry](sources/README.md)
- [Article tables](results/README.md) and [figures](figures/README.md)

The reference answers were authored by the researchers and did not undergo independent legal review. LLM exchange is file-based; continuous monitoring is not deployed. The archived results do not establish current entry rules or guarantee admission. The archived copies use the current project name in file and folder names; original file contents are unchanged. Replay restores historical paths in a temporary directory.

[Russian documentation](README.md) · [Citation metadata](CITATION.cff)
