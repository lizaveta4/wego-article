"""Synthetic unit/property tests, including metric regression and event identity."""
import dataclasses
import unittest
from collections import Counter
from datetime import date

from engine import (ALGORITHMS, AND, EQ, GTE, TRUE, Case, Event, Fact, ModelError,
                    Rule, Snapshot, Tri, Version, evaluate, truth)
from metrics import (compute, exact_match, is_abstention, is_confident, is_technical,
                     overconfident, reference_group)
from scenarios import CASES, RULES, e, exp

BY_ID = {case.id: case for case in CASES}


class TruthTests(unittest.TestCase):
    def test_true_and_true(self):
        self.assertEqual(truth(AND(TRUE(), TRUE()), {}), Tri.TRUE)

    def test_false_dominates_unknown(self):
        self.assertEqual(truth(AND(EQ("x", "NO"), GTE("y", 1)),
                               {"x": Fact.known("YES")}), Tri.FALSE)

    def test_true_with_unknown_is_unknown(self):
        self.assertEqual(truth(AND(TRUE(), EQ("missing", "x")), {}), Tri.UNKNOWN)

    def test_inconsistent_not_satisfied(self):
        self.assertEqual(truth(GTE("x", 4), {"x": Fact.inconsistent()}), Tri.UNKNOWN)

    def test_wrong_known_type_is_error(self):
        with self.assertRaises(ModelError):
            truth(GTE("x", 4), {"x": Fact.known("wrong")})

    def test_bool_is_not_integer(self):
        with self.assertRaises(ModelError):
            truth(GTE("x", 1), {"x": Fact.known(True)})


class DecisionTests(unittest.TestCase):
    def assert_case(self, name):
        self.assertTrue(exact_match(evaluate(BY_ID[name], "C"), BY_ID[name].expected), name)

    def test_all_45_manual_gold_references(self):
        for case in CASES:
            with self.subTest(case=case.id):
                self.assert_case(case.id)

    def test_boundary_is_half_open(self):
        self.assert_case("S07")
        self.assert_case("S08")

    def test_event_date_not_trip_start(self):
        self.assert_case("S15")
        self.assertFalse(exact_match(evaluate(BY_ID["S15"], "B"), BY_ID["S15"].expected))

    def test_repeat_entry_distinct_event_ids(self):
        self.assert_case("S16")
        self.assertEqual([r.event_id for r in evaluate(BY_ID["S16"])], ["y1", "y2"])

    def test_snapshot_freezes_historical_selection(self):
        self.assertEqual(evaluate(BY_ID["S29"])[0].determination, "VERSION_GAP")
        self.assertEqual(evaluate(BY_ID["S30"])[0].version_id, "R06-V2")

    def test_overlap_priority_over_unknown(self):
        self.assert_case("S25")
        self.assert_case("S26")
        self.assertEqual(evaluate(BY_ID["S26"])[0].determination, "VERSION_OVERLAP")

    def test_route_partial_adds_separate_marker(self):
        self.assertEqual(len(evaluate(BY_ID["S28"])), 2)
        self.assertTrue(any(r.event_id is None and r.reason == "ROUTE_INCOMPLETE"
                            for r in evaluate(BY_ID["S28"])))

    def test_unknown_match_is_retained(self):
        self.assert_case("S38")
        self.assertEqual(evaluate(BY_ID["S38"])[0].reason, "EVENT_MATCH_UNKNOWN")

    def test_false_match_dominates_unknown(self):
        self.assert_case("S39")

    def test_technical_errors_are_not_unknown(self):
        for name in ("S31", "S32", "S41", "S42", "S45"):
            self.assert_case(name)
            self.assertTrue(any(r.check == "ERROR" or r.determination == "ERROR"
                                for r in evaluate(BY_ID[name])))

    def test_non_selected_never_checks(self):
        for case in CASES:
            for row in evaluate(case):
                if row.determination != "SELECTED":
                    self.assertEqual(row.check, "NOT_RUN")

    def test_determinism(self):
        for algorithm in ALGORITHMS:
            for case in CASES:
                self.assertEqual(evaluate(case, algorithm), evaluate(case, algorithm))

    def test_all_result_rows_link_to_one_snapshot(self):
        for case in CASES:
            self.assertTrue(all(r.snapshot_id == case.snapshot.id for r in evaluate(case)))


class MetricsTests(unittest.TestCase):
    def test_swap_versions_between_events_fails_even_if_multiset_equal(self):
        case = BY_ID["S16"]
        actual = list(evaluate(case))
        swapped = (dataclasses.replace(actual[0], event_id="y2"),
                   dataclasses.replace(actual[1], event_id="y1"))
        self.assertFalse(exact_match(swapped, case.expected))
        self.assertTrue(overconfident(swapped, case.expected))

    def test_incorrect_event_id_fails(self):
        case = BY_ID["S01"]
        wrong = (dataclasses.replace(evaluate(case)[0], event_id="other"),)
        self.assertFalse(exact_match(wrong, case.expected))

    def test_error_is_not_confident(self):
        self.assertFalse(is_confident(exp("e1", "R10-V1", "SELECTED", "ERROR")))
        self.assertTrue(is_technical(exp("e1", "R10-V1", "SELECTED", "ERROR")))
        self.assertEqual(reference_group(BY_ID["S31"].expected), "technical")

    def test_unknown_is_abstention(self):
        self.assertTrue(is_abstention(exp("e1", None, "UNKNOWN")))
        self.assertTrue(is_abstention(exp("e1", "R01-V2", "SELECTED", "UNKNOWN")))

    def test_performance_groups_are_exhaustive(self):
        outputs = {c.id: evaluate(c) for c in CASES}
        summary = compute(CASES, outputs, "C")
        self.assertEqual(summary.total, 45)
        self.assertEqual(summary.expected_abstentions + summary.expected_decisive + summary.expected_technical, 45)
        self.assertEqual(summary.exact, 45)
        self.assertEqual(summary.overconfident_count, 0)

    def test_audit_gold_without_method_oracle(self):
        self.assertTrue(all(isinstance(c.expected, tuple) and c.expected for c in CASES))
        self.assertEqual(len(set(c.id for c in CASES)), len(CASES))


if __name__ == "__main__":
    unittest.main(verbosity=2)
