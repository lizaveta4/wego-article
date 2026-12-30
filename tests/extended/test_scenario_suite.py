"""Author-designed acceptance checks; no independent evaluation."""
import unittest
from scenario_suite import CASES, REPLAYS, checks, run_case, run_replay
from wego_engine import logic, DATE_BEFORE_OR_ON_EVENT, Fact, Tri, ModelError
from datetime import date

class ExpandedTests(unittest.TestCase):
    def test_calendar_start_boundary(self):
        day = date(2027, 3, 15)
        expr = DATE_BEFORE_OR_ON_EVENT("start")
        self.assertEqual(logic(expr, {"start":Fact.known(day)}, day).value, Tri.TRUE)
        self.assertEqual(logic(expr, {"start":Fact.known(date(2027, 3, 16))}, day).value, Tri.FALSE)
        self.assertEqual(logic(expr, {}, day).value, Tri.UNKNOWN)
        with self.assertRaises(ModelError):
            logic(expr, {"start":Fact.known("2027-03-15")}, day)

def case_test(c):
    def test(self):
        rows, ops, route = run_case(c)
        self.assertEqual(checks(rows), c.expected)
        self.assertEqual(tuple((o.event_id, o.action, o.status) for o in ops), c.expected_op)
        self.assertEqual(route, c.expected_route)
    return test

def replay_test(c):
    def test(self):
        b, a, d, ops = run_replay(c)
        self.assertEqual(checks(b), c.expected_before)
        self.assertEqual(checks(a), c.expected_after)
        self.assertEqual(tuple((x.key[1], x.key[2], x.kind) for x in d), c.expected_diff)
        self.assertEqual(tuple((bo.event_id, bo.action, bo.status, ao.status) for bo, ao in ops), c.expected_ops)
    return test

for c in CASES:
    setattr(ExpandedTests, "test_"+c.id, case_test(c))
for c in REPLAYS:
    setattr(ExpandedTests, "test_"+c.id, replay_test(c))

if __name__ == "__main__":
    unittest.main()
