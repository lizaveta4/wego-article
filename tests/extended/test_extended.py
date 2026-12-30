"""Author-designed regression/acceptance tests, NOT an independent experiment."""
import unittest
from collections import Counter
from dataclasses import replace
from datetime import date

from wego_engine import *
from demo import (transit_catalog, transit_scenarios, passport_catalog, visa_catalog,
                  visa_scenario, ACTION_LAND, ACTION_AIR, DAY, START, K, D, render)

from scenarios import CASES
import engine as legacy


def row(sc, cat):
    return assess(sc, cat)[0]


def land(**facts):
    return transit_scenarios(**facts)[1]


def op(sc, cat):
    return opportunity(sc, cat, assess(sc, cat), sc.events[0].id, ACTION_LAND)


def obligation(q=TRUE(), p=TRUE(), ex=None):
    v = Version("V", START, None, p, q, ex, source="DEMO-SRC")
    return Catalog("C", (Rule("R", "DEMO_A", "ENTRY", (v,)),), frozenset({"V"}))


def entry(facts=None, when=DAY):
    return Scenario("trip", (Event("entry", "DEMO_A", "ENTRY", when),), facts or {})


class LogicTests(unittest.TestCase):
    def test_full_kleene_tables(self):
        vals = [TRUE(), FALSE(), BOOL("unknown")]
        expect_and = [[T, F, U], [F, F, F], [U, F, U]]
        expect_or = [[T, T, T], [T, F, U], [T, U, U]]
        for i, a in enumerate(vals):
            for j, b in enumerate(vals):
                with self.subTest(a=i, b=j):
                    self.assertEqual(logic(AND(a, b), {}, DAY).value, expect_and[i][j])
                    self.assertEqual(logic(OR(a, b), {}, DAY).value, expect_or[i][j])
        self.assertEqual([logic(NOT(v), {}, DAY).value for v in vals], [F, T, U])

    def test_irrelevant_unknown_does_not_create_question(self):
        self.assertEqual(logic(OR(TRUE(), BOOL("x")), {}, DAY).missing, ())
        self.assertEqual(logic(AND(FALSE(), BOOL("x")), {}, DAY).missing, ())

    def test_known_absence_different_from_unknown(self):
        self.assertEqual(logic(BOOL("x"), {"x":K(False)}, DAY).value, F)
        self.assertEqual(logic(BOOL("x"), {}, DAY).value, U)

    def test_inconsistent_fact_is_diagnosed(self):
        x = logic(BOOL("x"), {"x":Fact.inconsistent()}, DAY)
        self.assertEqual((x.value, x.evidence[0].reason, x.missing), (U, "INCONSISTENT", ("x",)))

    def test_boolean_not_integer(self):
        with self.assertRaises(ModelError):
            logic(LTE("x", 72), {"x":K(True)}, DAY)

    def test_calendar_month_end_leap_year(self):
        self.assertEqual(add_months(D("2028-01-31"), 1), D("2028-02-29"))
        self.assertEqual(add_months(D("2027-01-31"), 1), D("2027-02-28"))

    def test_membership_and_bounds(self):
        self.assertEqual(logic(IN("r", ("A", "B")), {"r":K("B")}, DAY).value, T)
        self.assertEqual(logic(LTE("h", 72), {"h":K(72)}, DAY).value, T)
        self.assertEqual(logic(LTE("h", 72), {"h":K(73)}, DAY).value, F)

    def test_malformed_operator_visible(self):
        self.assertEqual(row(entry(), obligation(Expr("EXEC"))).check, "ERROR")


class LegacyParity(unittest.TestCase):
    def test_all_45_existing_gold_references(self):
        for case in CASES:
            with self.subTest(case=case.id):
                r = case.rule
                vs = tuple(Version(v.id, v.valid_from, v.valid_to, v.applicability, v.predicate)
                         for v in r.versions)
                cat = Catalog(case.snapshot.id, (Rule(r.id, r.country, r.event_type, vs),),
                            case.snapshot.approved_version_ids)
                sc = Scenario(case.id, case.events, case.facts, case.route_complete)
                got = Counter(x.signature() for x in assess(sc, cat))
                self.assertEqual(got, Counter(case.expected))


class ExceptionTests(unittest.TestCase):
    def test_confirmed_exception_excludes_obligation(self):
        r = row(visa_scenario("a", K(True)), visa_catalog())
        self.assertEqual(r.determination, "NOT_APPLICABLE")
        self.assertTrue(any(x.stage == "EXCEPTION" and x.status == "TRUE" for x in r.trace))

    def test_no_exception_runs_check(self):
        r = row(visa_scenario("a", K(False)), visa_catalog())
        self.assertEqual((r.determination, r.check, r.outcome), ("SELECTED", "UNSATISFIED", "OBLIGATION_NOT_MET"))
        self.assertIn("визу", r.remediation)

    def test_unknown_exception_not_assumed_absent(self):
        r = row(visa_scenario("a", Fact.missing()), visa_catalog())
        self.assertEqual((r.determination, r.check, r.missing_facts), ("UNKNOWN", "NOT_RUN", ("exempt_permit",)))

    def test_false_applicability_dominates_unknown_exception(self):
        sc = replace(visa_scenario("a", Fact.missing()), facts={"citizenship":K("OTHER")})
        r = row(sc, visa_catalog())
        self.assertEqual((r.determination, r.missing_facts), ("NOT_APPLICABLE", ()))

    def test_exception_does_not_infer_permission(self):
        sc = visa_scenario("a", K(True))
        cat = replace(visa_catalog(), covered_actions=frozenset({("DEMO_A", "ENTRY", "ENTRY")}))
        p = opportunity(sc, cat, assess(sc, cat), "entry", "ENTRY")
        self.assertEqual(p.status, "NO_PERMISSION_ESTABLISHED")


class OpportunityTests(unittest.TestCase):
    def test_two_alternatives_without_question(self):
        c = transit_catalog()
        a, b = transit_scenarios()
        self.assertEqual(opportunity(a, c, assess(a, c), "transit-air", ACTION_AIR).status, "AVAILABLE_UNDER_CHECKED_RULES")
        self.assertEqual(op(b, c).status, "AVAILABLE_UNDER_CHECKED_RULES")

    def test_visible_source_and_limit(self):
        c = transit_catalog()
        sc = land()
        r = next(r for r in assess(sc, c) if r.rule_id == "TRANSIT-LAND")
        self.assertIn(("Предельное пребывание", "72 часа с момента въезда"), r.limitations)
        self.assertIn("72 часа", render(r))
        self.assertEqual(r.source_refs, ("DEMO-PUBLICATION-B-LAND",))

    def test_duration_boundary(self):
        self.assertEqual(op(land(stay_hours=K(72)), transit_catalog()).status, "AVAILABLE_UNDER_CHECKED_RULES")
        self.assertEqual(op(land(stay_hours=K(73)), transit_catalog()).status, "CONDITIONS_NOT_MET")

    def test_outside_region(self):
        self.assertEqual(op(land(region=K("OUTSIDE")), transit_catalog()).status, "CONDITIONS_NOT_MET")

    def test_missing_ticket(self):
        self.assertEqual(op(land(onward_ticket=Fact.missing()), transit_catalog()).status, "UNCONFIRMED")

    def test_unknown_prohibition_blocks_positive(self):
        self.assertEqual(op(land(entry_ban=Fact.missing()), transit_catalog()).status, "UNCONFIRMED")

    def test_permission_and_prohibition_conflict(self):
        self.assertEqual(op(land(entry_ban=K(True)), transit_catalog()).status, "CONFLICT")

    def test_true_prohibition_no_positive_permission(self):
        self.assertEqual(op(land(entry_ban=K(True), stay_hours=K(73)), transit_catalog()).status, "PROHIBITED_BY_CHECKED_RULE")

    def test_missing_coverage_not_permission(self):
        c = replace(transit_catalog(), covered_actions=frozenset())
        self.assertEqual(op(land(), c).status, "UNCONFIRMED")

    def test_no_rule_not_permission(self):
        c = replace(transit_catalog(), rules=(), approved=frozenset())
        self.assertEqual(op(land(), c).status, "NO_PERMISSION_ESTABLISHED")

    def test_partial_route_not_positive(self):
        self.assertEqual(op(replace(land(), complete=False), transit_catalog()).status, "UNCONFIRMED")

    def test_existing_unmet_obligation_blocks_opportunity(self):
        c = transit_catalog()
        r = Rule("EXTRA", "DEMO_B", "TRANSIT_LANDSIDE",
               (Version("EXTRA-V", START, None, TRUE(), FALSE()),))
        c = replace(c, rules=c.rules+(r,), approved=c.approved|{"EXTRA-V"})
        self.assertEqual(op(land(), c).status, "CONDITIONS_NOT_MET")

    def test_invalid_catalog_not_positive(self):
        c = replace(transit_catalog(), approved=frozenset({"bad"}))
        self.assertEqual(op(land(), c).status, "UNCONFIRMED")


class ReplayTests(unittest.TestCase):
    def test_before_and_after_date(self):
        early = entry({"passport_expiry":K(D("2027-07-15"))}, D("2027-01-15"))
        late = entry({"passport_expiry":K(D("2027-07-15"))}, DAY)
        a, b = passport_catalog(False), passport_catalog(True)
        self.assertEqual(row(early, b).check, "SATISFIED")
        self.assertEqual(row(late, a).check, "SATISFIED")
        self.assertEqual(row(late, b).check, "UNSATISFIED")
        self.assertEqual(compare(assess(early, a), assess(early, b))[0].kind, "PROVENANCE_ONLY")
        self.assertEqual(compare(assess(late, a), assess(late, b))[0].kind, "SEMANTIC_CHANGE")

    def test_boundary_date_and_required_date(self):
        r = row(entry({"passport_expiry":K(D("2027-08-01"))}, D("2027-02-01")), passport_catalog(True))
        self.assertEqual((r.version_id, r.check), ("PASSPORT-NEW", "SATISFIED"))
        self.assertTrue(any(t.expected == D("2027-08-01") for t in r.trace if t.stage == "PREDICATE"))

    def test_change_with_unknown_not_false(self):
        r = row(entry(), passport_catalog(True))
        self.assertEqual((r.check, r.missing_facts), ("UNKNOWN", ("passport_expiry",)))
        self.assertEqual(r.remediation, "")

    def test_added_requirement_cannot_be_ignored(self):
        c = obligation(FALSE())
        old = replace(c, id="old", rules=(), approved=frozenset())
        changes = compare(assess(entry(), old), assess(entry(), c))
        self.assertEqual(changes[0].kind, "ADDED_RESULT")
        self.assertEqual(changes[0].after.check, "UNSATISFIED")

    def test_disappearance_not_legal_cancel(self):
        c = obligation()
        old = replace(c, id="old", rules=(), approved=frozenset())
        self.assertEqual(compare(assess(entry(), c), assess(entry(), old))[0].kind, "REMOVED_REQUIRES_REVIEW")

    def test_replay_determinism(self):
        c = passport_catalog(True)
        s = entry({"passport_expiry":K(D("2027-07-15"))})
        self.assertEqual(assess(s, c), assess(s, c))
        self.assertEqual(compare(assess(s, c), assess(s, c)), ())

    def test_event_facts_do_not_mix(self):
        s = Scenario("two", (Event("a", "DEMO_A", "ENTRY", DAY), Event("b", "DEMO_A", "ENTRY", DAY)),
                   {}, event_facts={"a":{"passport_expiry":K(D("2027-12-01"))}})
        rows = assess(s, passport_catalog(True))
        self.assertEqual([(r.event_id, r.check) for r in rows], [("a", "SATISFIED"), ("b", "UNKNOWN")])

    def test_new_threshold_while_still_valid_is_semantic_change(self):
        s = entry({"passport_expiry":K(D("2027-11-15"))})
        a, b = passport_catalog(False), passport_catalog(True)
        d = compare(assess(s, a), assess(s, b))[0]
        self.assertEqual(d.kind, "SEMANTIC_CHANGE")
        self.assertEqual((d.before.check, d.after.check), ("SATISFIED", "SATISFIED"))

if __name__ == "__main__":
    unittest.main()
