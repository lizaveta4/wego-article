"""Versioned rule evaluation, action assessment and catalog comparison."""
from __future__ import annotations

from calendar import monthrange
from dataclasses import dataclass, field, asdict
from datetime import date
from typing import Any
from baseline.engine import Fact, Expr, Event, Tri, ModelError, TRUE, FALSE, EQ, GTE, AND

T, F, U = Tri.TRUE, Tri.FALSE, Tri.UNKNOWN


def OR(*parts):
    return Expr("OR", children=tuple(parts))


def NOT(part):
    return Expr("NOT", children=(part,))


def BOOL(key, value=True):
    return Expr("BOOL_EQ", key, value)


def LTE(key, value):
    return Expr("INTEGER_LTE", key, value)


def IN(key, values):
    return Expr("STRING_IN", key, tuple(values))


def MONTHS(key, months):
    return Expr("DATE_GTE_EVENT_PLUS_MONTHS", key, months)


def DATE_BEFORE_OR_ON_EVENT(key):
    return Expr("DATE_LTE_EVENT", key)


@dataclass(frozen=True)
class Evidence:
    op: str
    status: str
    key: str = ""
    actual: Any = None
    expected: Any = None
    relation: str = ""
    reason: str = ""
    stage: str = ""
    version_id: str | None = None


@dataclass(frozen=True)
class Logic:
    value: Tri
    evidence: tuple[Evidence, ...]
    missing: tuple[str, ...] = ()


def add_months(when: date, months: int) -> date:
    """Synthetic convention: Gregorian calendar, clamp to last day of target month."""
    if type(when) is not date or type(months) is not int or not 0 <= months <= 1200:
        raise ModelError("INVALID_DATE_ARITHMETIC")
    n = when.year * 12 + when.month - 1 + months
    year, m0 = divmod(n, 12)
    if not 1 <= year <= 9999:
        raise ModelError("DATE_OUT_OF_RANGE")
    return date(year, m0 + 1, min(when.day, monthrange(year, m0 + 1)[1]))


def logic(expr: Expr, facts: dict[str, Fact], when: date | None, depth=0) -> Logic:
    if depth > 64:
        raise ModelError("EXPRESSION_TOO_DEEP")
    op = expr.op
    if op in {"TRUE", "FALSE"}:
        if expr.children:
            raise ModelError("UNEXPECTED_CHILDREN")
        value = T if op == "TRUE" else F
        return Logic(value, (Evidence(op, value.value),))
    if op in {"AND", "OR", "NOT"}:
        if not expr.children or (op == "NOT" and len(expr.children) != 1):
            raise ModelError("INVALID_LOGIC_ARITY")
        args = tuple(logic(x, facts, when, depth + 1) for x in expr.children)
        vs = [x.value for x in args]
        if op == "AND":
            value = F if F in vs else U if U in vs else T
        elif op == "OR":
            value = T if T in vs else U if U in vs else F
        else:
            value = {T: F, F: T, U: U}[vs[0]]
        missing = tuple(sorted({k for x in args for k in x.missing})) if value == U else ()
        return Logic(value, tuple(e for x in args for e in x.evidence) +
                     (Evidence(op, value.value),), missing)
    if op not in {"STRING_EQ", "INTEGER_GTE", "INTEGER_LTE", "BOOL_EQ", "STRING_IN",
                  "DATE_GTE_EVENT_PLUS_MONTHS", "DATE_LTE_EVENT"}:
        raise ModelError("UNSUPPORTED_OPERATION")
    if not expr.key or expr.children:
        raise ModelError("INVALID_LEAF")
    expected = expr.value
    if op == "STRING_EQ" and type(expected) is not str:
        raise ModelError("INVALID_STRING_TYPE")
    if op in {"INTEGER_GTE", "INTEGER_LTE"} and type(expected) is not int:
        raise ModelError("INVALID_INTEGER_TYPE")
    if op == "BOOL_EQ" and type(expected) is not bool:
        raise ModelError("INVALID_BOOLEAN_TYPE")
    if op == "STRING_IN" and (type(expected) is not tuple or
                              not expected or any(type(x) is not str for x in expected)):
        raise ModelError("INVALID_SET")
    if op == "DATE_GTE_EVENT_PLUS_MONTHS":
        if type(expected) is not int or not 0 <= expected <= 1200:
            raise ModelError("INVALID_DATE_ARITHMETIC")
        if when is None:
            return Logic(U, (Evidence(op, U.value, expr.key, reason="EVENT_DATE_UNKNOWN"),),
                         ("event.date",))
        expected = add_months(when, expected)
    elif op == "DATE_LTE_EVENT":
        if expected is not None:
            raise ModelError("INVALID_DATE_COMPARISON")
        if when is None:
            return Logic(U, (Evidence(op, U.value, expr.key, reason="EVENT_DATE_UNKNOWN"),),
                         ("event.date",))
        if type(when) is not date:
            raise ModelError("INVALID_EVENT_DATE")
        expected = when
    fact = facts.get(expr.key, Fact.missing())
    if not isinstance(fact, Fact) and not hasattr(fact, "state"):
        raise ModelError("INVALID_FACT")
    if fact.state not in {"KNOWN", "MISSING", "INCONSISTENT"}:
        raise ModelError("INVALID_FACT_STATE")
    relation = {"STRING_EQ": "=", "BOOL_EQ": "=", "INTEGER_GTE": ">=",
                "INTEGER_LTE": "<=", "STRING_IN": "IN",
                "DATE_GTE_EVENT_PLUS_MONTHS": ">=", "DATE_LTE_EVENT": "<="}[op]
    if fact.state != "KNOWN":
        return Logic(U, (Evidence(op, U.value, expr.key, expected=expected,
                                  relation=relation, reason=fact.state),), (expr.key,))
    actual = fact.value
    if op in {"STRING_EQ", "STRING_IN"} and type(actual) is not str:
        raise ModelError("INVALID_STRING_TYPE")
    if op in {"INTEGER_GTE", "INTEGER_LTE"} and type(actual) is not int:
        raise ModelError("INVALID_INTEGER_TYPE")
    if op == "BOOL_EQ" and type(actual) is not bool:
        raise ModelError("INVALID_BOOLEAN_TYPE")
    if op in {"DATE_GTE_EVENT_PLUS_MONTHS", "DATE_LTE_EVENT"} and type(actual) is not date:
        raise ModelError("INVALID_DATE_TYPE")
    yes = (actual == expected if relation == "=" else actual >= expected if relation == ">="
           else actual <= expected if relation == "<=" else actual in expected)
    value = T if yes else F
    return Logic(value, (Evidence(op, value.value, expr.key, actual, expected, relation),))


@dataclass(frozen=True)
class Version:
    id: str
    valid_from: date
    valid_to: date | None
    applicability: Expr
    predicate: Expr
    exception: Expr | None = None
    source: str = "SYNTHETIC-DEMO"
    conditions: tuple[str, ...] = ()
    limitations: tuple[tuple[str, str], ...] = ()
    remediation: str = ""


@dataclass(frozen=True)
class Rule:
    id: str
    country: str
    event_type: str
    versions: tuple[Version, ...]
    title: str = ""
    modality: str = "OBLIGATION"
    action: str = ""


@dataclass(frozen=True)
class Catalog:
    id: str
    rules: tuple[Rule, ...]
    approved: frozenset[str]
    # Explicit, synthetic coverage declarations: (country, event_type, action).
    covered_actions: frozenset[tuple[str, str, str]] = frozenset()


@dataclass(frozen=True)
class Scenario:
    id: str
    events: tuple[Event, ...]
    facts: dict[str, Fact]
    complete: bool = True
    event_facts: dict[str, dict[str, Fact]] = field(default_factory=dict)


@dataclass(frozen=True)
class Result:
    scenario_id: str
    rule_id: str | None
    event_id: str | None
    event_date: date | None
    version_id: str | None
    determination: str
    check: str
    reason: str
    snapshot_id: str
    modality: str = ""
    title: str = ""
    action: str = ""
    outcome: str = ""
    source_refs: tuple[str, ...] = ()
    candidate_versions: tuple[str, ...] = ()
    trace: tuple[Evidence, ...] = ()
    missing_facts: tuple[str, ...] = ()
    conditions: tuple[str, ...] = ()
    limitations: tuple[tuple[str, str], ...] = ()
    remediation: str = ""

    def signature(self):
        return self.event_id, self.version_id, self.determination, self.check


def tag(items, stage, version_id):
    return tuple(Evidence(**{**asdict(e), "stage": stage, "version_id": version_id})
                 for e in items)


def make_result(scenario, catalog, rule=None, event=None, version=None, det="UNKNOWN", check="NOT_RUN",
                reason="", candidates=(), trace=(), missing=(), sources=()):
    modality = rule.modality if rule else ""
    if det != "SELECTED":
        outcome = "NOT_APPLICABLE" if det == "NOT_APPLICABLE" else "UNRESOLVED"
    elif check in ("UNKNOWN", "ERROR"):
        outcome = "UNRESOLVED"
    elif modality == "PERMISSION":
        outcome = "PERMISSION_CONDITIONS_MET" if check == "SATISFIED" else "PERMISSION_CONDITIONS_NOT_MET"
    elif modality == "PROHIBITION":
        # A true predicate triggers the prohibition.
        outcome = "PROHIBITION_TRIGGERED" if check == "SATISFIED" else "PROHIBITION_NOT_TRIGGERED"
    else:
        outcome = "OBLIGATION_MET" if check == "SATISFIED" else "OBLIGATION_NOT_MET"
    return Result(scenario.id, rule.id if rule else None, event.id if event else None, event.when if event else None,
                  version.id if version else None, det, check, reason, catalog.id, modality,
                  rule.title if rule else "", rule.action if rule else "", outcome,
                  (version.source,) if version else tuple(sources), tuple(candidates), tuple(trace),
                  tuple(sorted(set(missing))), version.conditions if version else (),
                  version.limitations if version else (),
                  version.remediation if version and outcome in {"OBLIGATION_NOT_MET",
                      "PERMISSION_CONDITIONS_NOT_MET", "PROHIBITION_TRIGGERED"} else "")


def event_match(rule, event):
    vals = [U if a is None else T if a == b else F for a, b in
            ((event.country, rule.country), (event.event_type, rule.event_type))]
    return F if F in vals else U if U in vals else T


def validate(catalog, scenario):
    if len({event.id for event in scenario.events}) != len(scenario.events):
        raise ModelError("DUPLICATE_EVENT_ID")
    if len({rule.id for rule in catalog.rules}) != len(catalog.rules):
        raise ModelError("DUPLICATE_RULE_ID")
    if any(event.when is not None and type(event.when) is not date for event in scenario.events):
        raise ModelError("INVALID_EVENT_DATE")
    if set(scenario.event_facts) - {event.id for event in scenario.events}:
        raise ModelError("UNKNOWN_EVENT_FACT_CONTEXT")
    all_ids = [version.id for rule in catalog.rules for version in rule.versions]
    if len(set(all_ids)) != len(all_ids):
        raise ModelError("DUPLICATE_VERSION_ID")
    if catalog.approved - set(all_ids):
        raise ModelError("INVALID_SNAPSHOT_REFERENCE")
    for rule in catalog.rules:
        if rule.modality not in {"OBLIGATION", "PERMISSION", "PROHIBITION"}:
            raise ModelError("INVALID_MODALITY")
        if rule.modality != "OBLIGATION" and not rule.action:
            raise ModelError("MISSING_ACTION")
        for version in rule.versions:
            if version.id not in catalog.approved:
                continue
            if (type(version.valid_from) is not date or
                (version.valid_to is not None and type(version.valid_to) is not date)):
                raise ModelError("INVALID_VERSION_DATE")
            if version.valid_to is not None and version.valid_from >= version.valid_to:
                raise ModelError("INVALID_VERSION_INTERVAL")
            if not version.source:
                raise ModelError("MISSING_SOURCE")


def check_rule(scenario, catalog, rule, event):
    def out(version=None, **kw):
        return make_result(scenario, catalog, rule, event, version, **kw)
    approved = tuple(version for version in rule.versions if version.id in catalog.approved)
    if not approved:
        return out(det="CATALOG_UNAVAILABLE", reason="NO_APPROVED_VERSIONS")
    if event.when is None:
        return out(reason="EVENT_DATE_UNKNOWN", missing=("event.date",))
    versions = tuple(version for version in approved if version.valid_from <= event.when and
                     (version.valid_to is None or event.when < version.valid_to))
    if not versions:
        return out(det="VERSION_GAP", reason="NO_APPROVED_VERSION_ON_DATE")
    ids = tuple(version.id for version in versions)
    sources = tuple(sorted({version.source for version in versions}))
    # Event-specific facts override general facts.
    facts = {**scenario.facts, **scenario.event_facts.get(event.id, {})}
    candidates = []
    uncertain = []
    trace = ()
    try:
        for version in versions:
            base = logic(version.applicability, facts, event.when)
            trace += tag(base.evidence, "APPLICABILITY", version.id)
            value, missing = base.value, base.missing
            if version.exception is not None:
                ex = logic(version.exception, facts, event.when)
                trace += tag(ex.evidence, "EXCEPTION", version.id)
                value = F if value == F or ex.value == T else U if value == U or ex.value == U else T
                missing = tuple(sorted(set(missing + ex.missing))) if value == U else ()
            if value == T:
                candidates.append(version)
            elif value == U:
                uncertain.append((version, missing))
    except ModelError as ex:
        return out(det="ERROR", reason=ex.code, candidates=ids, trace=trace, sources=sources)
    common = dict(candidates=ids, trace=trace, sources=sources)
    if len(candidates) >= 2:
        return out(det="VERSION_OVERLAP", reason="MANY_APPLICABLE_VERSIONS", **common)
    if uncertain:
        return out(reason="POTENTIAL_OVERLAP" if candidates else "APPLICABILITY_UNKNOWN",
                   missing=tuple(k for _, m in uncertain for k in m), **common)
    if not candidates:
        return out(det="NOT_APPLICABLE", reason="NO_APPLICABLE_VERSION", **common)
    version = candidates[0]
    try:
        q = logic(version.predicate, facts, event.when)
    except ModelError as ex:
        return out(version, det="SELECTED", check="ERROR", reason=ex.code, **common)
    return out(version, det="SELECTED", check={T:"SATISFIED", F:"UNSATISFIED", U:"UNKNOWN"}[q.value],
               reason="PREDICATE_EVALUATED", candidates=ids,
               trace=trace + tag(q.evidence, "PREDICATE", version.id), missing=q.missing)


def assess(scenario: Scenario, catalog: Catalog) -> tuple[Result, ...]:
    try:
        validate(catalog, scenario)
    except ModelError as ex:
        return (make_result(scenario, catalog, det="ERROR", reason=ex.code),)
    results = []
    for rule in sorted(catalog.rules, key=lambda x:x.id):
        relevant = []
        for event in sorted(scenario.events, key=lambda x:(x.when is None, x.when or date.max, x.id)):
            matched = event_match(rule, event)
            if matched == F:
                continue
            if matched == U:
                missing = tuple(k for k, val in (("event.country", event.country),
                              ("event.type", event.event_type)) if val is None)
                relevant.append(make_result(scenario, catalog, rule, event, reason="EVENT_MATCH_UNKNOWN", missing=missing))
            else:
                relevant.append(check_rule(scenario, catalog, rule, event))
        if not relevant and scenario.complete:
            relevant.append(make_result(scenario, catalog, rule, det="NOT_APPLICABLE", reason="NO_MATCHING_EVENT"))
        results.extend(relevant)
    if not scenario.complete:
        results.append(make_result(scenario, catalog, reason="ROUTE_INCOMPLETE"))
    return tuple(sorted(results, key=lambda x:(x.event_id is None, x.event_id or "", x.rule_id or "")))


@dataclass(frozen=True)
class Opportunity:
    scenario_id: str
    event_id: str
    action: str
    status: str
    reason: str
    related_rules: tuple[str, ...]
    source_refs: tuple[str, ...]


def opportunity(scenario, catalog, results, event_id, action):
    event = next((e for e in scenario.events if e.id == event_id), None)
    if event is None:
        raise ValueError("Unknown event")
    # Include all obligations at this event; a different action's permission/prohibition
    # is not silently combined. Scope declaration requires those dependencies be modeled.
    scoped = [result for result in results if result.event_id == event_id and
              (result.action == action or result.modality == "OBLIGATION")]
    rules = tuple(sorted({result.rule_id for result in scoped if result.rule_id}))
    sources = tuple(sorted({x for result in scoped for x in result.source_refs}))
    yes = any(result.outcome == "PERMISSION_CONDITIONS_MET" for result in scoped)
    banned = any(result.outcome == "PROHIBITION_TRIGGERED" for result in scoped)
    unresolved = any(result.outcome == "UNRESOLVED" for result in scoped)
    covered = (event.country, event.event_type, action) in catalog.covered_actions
    if yes and banned:
        status, reason = "CONFLICT", "PERMISSION_AND_PROHIBITION"
    elif banned:
        status, reason = "PROHIBITED_BY_CHECKED_RULE", "PROHIBITION_TRIGGERED"
    elif (any(result.rule_id is None and result.outcome == "UNRESOLVED" for result in results)
          or unresolved or not covered or not scenario.complete or event.when is None):
        status, reason = "UNCONFIRMED", "UNRESOLVED_RULE_OR_COVERAGE"
    elif any(result.outcome == "OBLIGATION_NOT_MET" for result in scoped):
        status, reason = "CONDITIONS_NOT_MET", "OBLIGATION_NOT_MET"
    elif yes:
        status, reason = "AVAILABLE_UNDER_CHECKED_RULES", "CHECKED_CONDITIONS_MET"
    elif any(result.outcome == "PERMISSION_CONDITIONS_NOT_MET" for result in scoped):
        status, reason = "CONDITIONS_NOT_MET", "PERMISSION_CONDITIONS_NOT_MET"
    else:
        status, reason = "NO_PERMISSION_ESTABLISHED", "NO_POSITIVE_PERMISSION"
    return Opportunity(scenario.id, event_id, action, status, reason, rules, sources)


# Snapshot replay compares result semantics; provenance-only revisions stay separate.
@dataclass(frozen=True)
class Change:
    key: tuple[str, str | None, str | None]
    kind: str
    before: Result | None
    after: Result | None


def semantic(r):
    # Compare traces without version identity; keep actual threshold and facts.
    qtrace = tuple((e.op, e.key, e.actual, e.expected, e.relation, e.status, e.reason)
                   for e in r.trace if e.stage == "PREDICATE")
    return (r.determination, r.check, r.outcome, r.reason, r.missing_facts,
            r.conditions, r.limitations, r.remediation, qtrace)


def compare(before, after):
    def index(rows):
        out = {}
        for r in rows:
            key = (r.scenario_id, r.event_id, r.rule_id)
            if key in out:
                raise ValueError("Duplicate comparison key")
            out[key] = r
        return out
    a, b = index(before), index(after)
    changes = []
    for k in sorted(a.keys() | b.keys(), key=repr):
        old, new = a.get(k), b.get(k)
        if old is None:
            kind = "ADDED_RESULT"
        elif new is None:
            kind = "REMOVED_REQUIRES_REVIEW"
        elif semantic(old) != semantic(new):
            kind = "SEMANTIC_CHANGE"
        elif (old.version_id, old.source_refs) != (new.version_id, new.source_refs):
            kind = "PROVENANCE_ONLY"
        else:
            continue
        changes.append(Change(k, kind, old, new))
    return tuple(changes)


def json_default(value):
    if type(value) is date:
        return value.isoformat()
    raise TypeError(type(value).__name__)
