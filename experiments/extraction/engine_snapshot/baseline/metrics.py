"""Experiment metrics with event-aware comparison and separate technical errors."""
from __future__ import annotations
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

from engine import Result

Signature = tuple[str | None, str | None, str, str]


def normalize(rows: Iterable[Signature]) -> Counter:
    return Counter(tuple(item) for item in rows)


def signatures(rows: Iterable[Result]) -> Counter:
    return normalize(result.signature() for result in rows)


def is_confident(row: Signature) -> bool:
    _, _, determination, check = row
    return determination == "NOT_APPLICABLE" or (determination == "SELECTED" and check in {"SATISFIED", "UNSATISFIED"})


def is_technical(row: Signature) -> bool:
    _, _, determination, check = row
    return determination == "ERROR" or check == "ERROR"


def is_abstention(row: Signature) -> bool:
    _, _, determination, check = row
    return determination in {"UNKNOWN", "VERSION_GAP", "VERSION_OVERLAP", "CATALOG_UNAVAILABLE"} or (determination == "SELECTED" and check == "UNKNOWN")


def exact_match(predicted: Iterable[Result], expected: Iterable[Signature]) -> bool:
    return signatures(predicted) == normalize(expected)


def overconfident(predicted: Iterable[Result], expected: Iterable[Signature]) -> bool:
    """Any EXTRA decisive row not present in the event-aligned reference.

    Note: a different version on the same event is an excess row, even when the
    total multiset of versions over the route remains unchanged.
    """
    differences = signatures(predicted) - normalize(expected)
    return any(is_confident(sig) for sig in differences.elements())


def reference_group(expected: Iterable[Signature]) -> str:
    kinds = ["technical" if is_technical(row) else "abstention" if is_abstention(row) else "decisive"
             for row in expected]
    if "technical" in kinds:
        return "technical"
    if "abstention" in kinds:
        return "abstention"
    return "decisive"


@dataclass(frozen=True)
class Summary:
    algorithm: str
    total: int
    exact: int
    overconfident_count: int
    expected_abstentions: int
    abstentions_exact: int
    expected_decisive: int
    decisive_exact: int
    expected_technical: int
    technical_exact: int
    all_confident: int
    median_us_per_case: float

    def serializable(self) -> dict[str, Any]:
        return {**vars(self), "accuracy": self.exact / self.total,
                "overconfidence_rate": self.overconfident_count / self.total,
                "abstention_exact_rate": self.abstentions_exact / self.expected_abstentions if self.expected_abstentions else None,
                "decisive_exact_rate": self.decisive_exact / self.expected_decisive if self.expected_decisive else None}


def compute(cases, outcomes, algorithm: str, median_us_per_case: float = 0.0) -> Summary:
    total = len(cases)
    exact = overconfident_n = au = ade = tech = confident_n = 0
    abstentions = decisives = technicals = 0
    for case in cases:
        actual = outcomes[case.id]
        expected = case.expected
        good = exact_match(actual, expected)
        exact += int(good)
        overconfident_n += int(overconfident(actual, expected))
        group = reference_group(expected)
        if group == "abstention":
            abstentions += 1
            au += int(good)
        elif group == "decisive":
            decisives += 1
            ade += int(good)
        else:
            technicals += 1
            tech += int(good)
        confident_n += int(all(is_confident(row) for row in (r.signature() for r in actual)))
    assert abstentions + decisives + technicals == total
    return Summary(algorithm, total, exact, overconfident_n, abstentions, au,
                   decisives, ade, technicals, tech, confident_n, median_us_per_case)
