# WeGo

Research materials for an algorithm that assesses international travel requirements.

**Authors:** Anton Aleshkin, Elizaveta Novobranova and Ekaterina Popova (RTU MIREA).

## How it works

Language models extract requirements from official sources. Reviewed rules are added to a versioned catalog. The algorithm selects applicable rules using the itinerary, travel dates and traveler details.

![Method architecture](figures/architecture.png)

## Project structure

| Directory | Contents |
|---|---|
| [src](src/) | Algorithm implementation |
| [experiments](experiments/) | Experimental materials |
| [tests](tests/) | Tests |
| [results](results/) | Research results |
| [sources](sources/) | Official sources |
| [figures](figures/) | Diagrams and charts |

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

[Русская версия](README.md)
