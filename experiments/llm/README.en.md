# Comparison with language models

The experiment compares WeGo with ten language model configurations.

| Set | Tasks |
|---|---|
| M | 30 synthetic scenarios |
| R | 18 scenarios based on historical changes in requirements |
| C | 16 complex itineraries, 24 checks |
| E | 3 rule extraction tasks, 20 diagnostic checks |

Each set contains the following files:

- `prompt.txt` – instructions sent to the models.
- `tasks.json` – scenarios or extraction tasks.
- `gold.json` – reference answers or evaluation criteria.
- `responses/` – original model responses.
- `scores.csv` – evaluation results.

[manifest.csv](manifest.csv) records the source filenames, checksums and selected runs. Aggregate metrics are in [results/](results/).

From the repository root:

```bash
python run.py llm
```

The evaluation uses saved responses. The original prompts, reference answers and responses are preserved. Reference answers were prepared by the authors without independent legal review.

ChatGPT Astra 6.3 was excluded from the comparison. For Claude, the follow-up response in set C was replaced by the third run because the second did not follow the requested format. All attempts are retained. The two saved DeepSeek follow-up files for set R contain the same verdicts. Qwen used the same settings across runs; DeepSeek was tested with both thinking and search enabled, and with both disabled.

[Original experiment archive](reference/experiment.zip)

[Русский](README.md)
