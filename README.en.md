# WeGo

[Русская версия](README.md)
[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25827099.svg)](https://doi.org/10.5281/zenodo.25827099)

Research materials for the paper *Hybrid method of automated regulatory verification for international travels*.

**Authors:** Elizaveta Novobranova, Ekaterina Popova and Anton Aleshkin (RTU MIREA).

## How it works

Language models extract requirements from official sources. Reviewed rules are added to a versioned catalog. The algorithm selects applicable rules using the itinerary, travel dates and traveler details.

![Method architecture](figures/architecture.en.png)

[Regulatory verification algorithm](figures/algorithm.en.png)

## Project structure

| Directory | Contents |
|---|---|
| [src](src/) | Algorithm implementation |
| [experiments](experiments/README.md#english) | Experiment descriptions, scenarios and results |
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

## License

The materials in this repository (data, documentation, and related resources) are licensed
under the [Creative Commons Attribution 4.0 International (CC BY 4.0)](https://creativecommons.org/licenses/by/4.0/).

You are free to share and adapt the materials, including for commercial purposes,
provided that appropriate attribution is given:

> Copyright © 2026 Elizaveta Novobranova, Ekaterina Popova and Anton Aleshkin.
> Licensed under CC BY 4.0: https://creativecommons.org/licenses/by/4.0/

If you use them, please cite: [DOI 10.5281/zenodo.25827099](https://doi.org/10.5281/zenodo.25827099).
