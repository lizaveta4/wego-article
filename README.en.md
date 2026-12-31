# WeGo

[Русская версия](README.md)

Research materials for the paper *Hybrid method of automated regulatory verification for international travels*.

**Authors:** Elizaveta Novobranova, Ekaterina Popova and Anton Alyoshkin (RTU MIREA).

## How it works

Language models extract requirements from official sources. Reviewed rules are added to a versioned catalog. The algorithm selects applicable rules using the itinerary, travel dates and traveler details.

![Method architecture](figures/architecture.en.png)

[Regulatory verification algorithm](figures/algorithm.en.png)

## Project structure

| Directory | Contents |
|---|---|
| [src](src/) | Algorithm implementation |
| [experiments](experiments/) | Experimental materials ([LLM comparison](experiments/llm/README.en.md), [historical changes](experiments/historical/README.en.md), [rule extraction](experiments/extraction/README.en.md)) |
| [tests](tests/) | Tests |
| [results](results/README.en.md) | Research results and article tables |
| [sources](sources/README.en.md) | Official sources |
| [figures](figures/README.en.md) | Diagrams |

## Run

Python 3.12.

```bash
git clone https://github.com/lizaveta4/wego-article.git
cd wego-article
python run.py verify
```

Verification requires no additional libraries or API keys. The command works on a temporary copy and preserves the saved results.

## Experiments

- Six algorithm variants evaluated on 45 scenarios.
- Historical changes in travel requirements.
- Comparison with ten language model configurations.
- Rule extraction and validation using official sources.

Scenarios, reference answers, model responses and scores are in `experiments`. Evaluation uses saved responses without making new LLM requests.
