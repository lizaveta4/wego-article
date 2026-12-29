"""Deterministic, synthetic-only research evaluator for ViGo.

This module deliberately does not fetch, interpret or assert real legal requirements.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from enum import Enum
from typing import Any


class Tri(str, Enum):
    TRUE = "TRUE"
    FALSE = "FALSE"
    UNKNOWN = "UNKNOWN"


@dataclass(frozen=True)
class Fact:
    state: str
    value: Any = None

    @classmethod
    def known(cls, value: Any) -> "Fact":
        return cls("KNOWN", value)

    @classmethod
    def missing(cls) -> "Fact":
        return cls("MISSING")

    @classmethod
    def inconsistent(cls) -> "Fact":
        return cls("INCONSISTENT")


@dataclass(frozen=True)
class Expr:
    op: str
    key: str = ""
    value: Any = None
    children: tuple["Expr", ...] = ()


def TRUE() -> Expr:
    return Expr("TRUE")


def FALSE() -> Expr:
    return Expr("FALSE")


def EQ(key: str, value: str) -> Expr:
    return Expr("STRING_EQ", key, value)


def GTE(key: str, value: int) -> Expr:
    return Expr("INTEGER_GTE", key, value)


def AND(*parts: Expr) -> Expr:
    return Expr("AND", children=tuple(parts))


class ModelError(Exception):
    def __init__(self, code: str):
        self.code = code
        super().__init__(code)


def truth(expr: Expr, facts: dict[str, Fact]) -> Tri:
    if expr.op == "TRUE":
        return Tri.TRUE
    if expr.op == "FALSE":
        return Tri.FALSE
    if expr.op == "AND":
        if not expr.children:
            raise ModelError("EMPTY_CONJUNCTION")
        evaluated = [truth(child, facts) for child in expr.children]
        if Tri.FALSE in evaluated:
            return Tri.FALSE
        if Tri.UNKNOWN in evaluated:
            return Tri.UNKNOWN
        return Tri.TRUE
    if expr.op not in {"STRING_EQ", "INTEGER_GTE"}:
        raise ModelError("UNSUPPORTED_OPERATION")
    fact = facts.get(expr.key, Fact.missing())
    if fact.state not in {"KNOWN", "MISSING", "INCONSISTENT"}:
        raise ModelError("INVALID_FACT_STATE")
    if fact.state != "KNOWN":
        return Tri.UNKNOWN
    if expr.op == "STRING_EQ":
        if not isinstance(fact.value, str) or not isinstance(expr.value, str):
            raise ModelError("INVALID_STRING_TYPE")
        return Tri.TRUE if fact.value == expr.value else Tri.FALSE
    if isinstance(fact.value, bool) or not isinstance(fact.value, int) or type(expr.value) is not int:
        raise ModelError("INVALID_INTEGER_TYPE")
    return Tri.TRUE if fact.value >= expr.value else Tri.FALSE


@dataclass(frozen=True)
class Version:
    id: str
    valid_from: date
    valid_to: date | None
    applicability: Expr
    predicate: Expr


@dataclass(frozen=True)
class Rule:
    id: str
    country: str
    event_type: str
    versions: tuple[Version, ...]


@dataclass(frozen=True)
class Event:
    id: str
    country: str | None
    event_type: str | None
    when: date | None


@dataclass(frozen=True)
class Snapshot:
    id: str
    approved_version_ids: frozenset[str]


@dataclass(frozen=True)
class Case:
    id: str
    group: str
    description: str
    rule: Rule
    events: tuple[Event, ...]
    facts: dict[str, Fact]
    snapshot: Snapshot
    route_complete: bool
    trip_start: date | None
    expected: tuple[tuple[str | None, str | None, str, str], ...]
    # Expected rows are authored separately, NOT computed with the tested algorithm.


@dataclass(frozen=True)
class Result:
    rule_id: str
    event_id: str | None
    version_id: str | None
    determination: str
    check: str
    reason: str
    snapshot_id: str

    def signature(self) -> tuple[str | None, str | None, str, str]:
        return self.event_id, self.version_id, self.determination, self.check


def result(case: Case, event_id: str | None, version_id: str | None,
           determination: str, check: str = "NOT_RUN", reason: str = "") -> Result:
    return Result(case.rule.id, event_id, version_id, determination, check, reason, case.snapshot.id)


def event_match(rule: Rule, event: Event) -> Tri:
    parts = []
    for actual, required in [(event.event_type, rule.event_type), (event.country, rule.country)]:
        parts.append(Tri.UNKNOWN if actual is None else (Tri.TRUE if actual == required else Tri.FALSE))
    if Tri.FALSE in parts:
        return Tri.FALSE
    if Tri.UNKNOWN in parts:
        return Tri.UNKNOWN
    return Tri.TRUE


def approve_versions(case: Case) -> tuple[Version, ...]:
    seen = set()
    for version in case.rule.versions:
        if version.id in seen:
            raise ModelError("DUPLICATE_VERSION_ID")
        seen.add(version.id)
    unknown_ids = case.snapshot.approved_version_ids - seen
    if unknown_ids:
        raise ModelError("INVALID_SNAPSHOT_REFERENCE")
    approved = tuple(v for v in case.rule.versions if v.id in case.snapshot.approved_version_ids)
    for v in approved:
        if v.valid_to is not None and v.valid_from >= v.valid_to:
            raise ModelError("INVALID_VERSION_INTERVAL")
    return approved


def temporal_matches(versions: tuple[Version, ...], when: date) -> tuple[Version, ...]:
    return tuple(v for v in versions if v.valid_from <= when and (v.valid_to is None or when < v.valid_to))


def evaluate_check(case: Case, event: Event, version: Version) -> Result:
    try:
        value = truth(version.predicate, case.facts)
    except ModelError as exc:
        return result(case, event.id, version.id, "SELECTED", "ERROR", exc.code)
    outcomes = {Tri.TRUE: "SATISFIED", Tri.FALSE: "UNSATISFIED", Tri.UNKNOWN: "UNKNOWN"}
    return result(case, event.id, version.id, "SELECTED", outcomes[value], "PREDICATE_EVALUATED")


# Comparators: A/B are deliberately weak diagnostic baselines.
# All variants use the identical approved snapshot and event association.
ALGORITHMS = ("A", "B", "C1", "C2", "C3", "C")


def determine(case: Case, event: Event, approved: tuple[Version, ...], algorithm: str) -> Result:
    if not approved:
        return result(case, event.id, None, "CATALOG_UNAVAILABLE", reason="NO_APPROVED_VERSIONS")

    if algorithm == "A":
        versions = (max(approved, key=lambda v: (v.valid_from, v.id)),)
    elif algorithm == "B":
        if case.trip_start is None:
            return result(case, event.id, None, "UNKNOWN", reason="TRIP_START_UNKNOWN")
        versions = temporal_matches(approved, case.trip_start)
    else:
        if event.when is None:
            return result(case, event.id, None, "UNKNOWN", reason="EVENT_DATE_UNKNOWN")
        versions = temporal_matches(approved, event.when)

    if not versions:
        return result(case, event.id, None, "VERSION_GAP", reason="NO_APPROVED_VERSION_ON_DATE")

    if algorithm in {"A", "B", "C1"}:
        selected = list(versions)
        uncertain: list[Version] = []
    else:
        selected, uncertain = [], []
        for v in versions:
            applicability = truth(v.applicability, case.facts)
            if applicability is Tri.TRUE:
                selected.append(v)
            elif applicability is Tri.UNKNOWN and algorithm in {"C3", "C"}:
                uncertain.append(v)
            # For C2 (closed-world baseline) UNKNOWN is treated as FALSE.

    if len(selected) >= 2:
        return result(case, event.id, None, "VERSION_OVERLAP", reason="MANY_APPLICABLE_VERSIONS")
    if algorithm in {"C3", "C"} and uncertain:
        return result(case, event.id, None, "UNKNOWN", reason="POTENTIAL_OVERLAP" if selected else "APPLICABILITY_UNKNOWN")
    if not selected:
        return result(case, event.id, None, "NOT_APPLICABLE", reason="NO_APPLICABLE_VERSION")
    return evaluate_check(case, event, selected[0])


def evaluate(case: Case, algorithm: str = "C") -> tuple[Result, ...]:
    if algorithm not in ALGORITHMS:
        raise ValueError(f"Unknown algorithm: {algorithm}")
    event_ids = [e.id for e in case.events]
    if len(set(event_ids)) != len(event_ids):
        return (result(case, None, None, "ERROR", reason="DUPLICATE_EVENT_ID"),)
    try:
        approved = approve_versions(case)
    except ModelError as exc:
        return (result(case, None, None, "ERROR", reason=exc.code),)

    out: list[Result] = []
    ordered = sorted(case.events, key=lambda e: (e.when is None, e.when or date.max, e.id))
    for event in ordered:
        matched = event_match(case.rule, event)
        if matched == Tri.FALSE:
            continue
        if matched == Tri.UNKNOWN:
            if algorithm in {"C3", "C"}:
                out.append(result(case, event.id, None, "UNKNOWN", reason="EVENT_MATCH_UNKNOWN"))
            continue
        try:
            out.append(determine(case, event, approved, algorithm))
        except ModelError as exc:
            out.append(result(case, event.id, None, "ERROR", reason=exc.code))

    if algorithm == "C" and not case.route_complete:
        out.append(result(case, None, None, "UNKNOWN", reason="ROUTE_INCOMPLETE"))
    if not out:
        out.append(result(case, None, None, "NOT_APPLICABLE", reason="NO_MATCHING_EVENT"))
    return tuple(sorted(out, key=lambda r: (r.event_id is None, r.event_id or "", r.determination, r.version_id or "")))
