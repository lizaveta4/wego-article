"""Secondary, hand-specified synthetic checks outside the 45 main cases.

Not an independent legal-expert evaluation. Does not modify the main 45-case
benchmark sample, and does not use the main scenarios module or its references.
"""
from __future__ import annotations
import unittest
from datetime import date
from dataclasses import replace

from engine import (AND, EQ, GTE, TRUE, Case, Event, Fact, Rule, Snapshot, Version,
                    evaluate)
from metrics import exact_match

D = date.fromisoformat


def case(versions, *, events=None, facts=None, approved=None, complete=True,
         start='2028-02-01'):
    rule = Rule('HOLD', 'Q', 'ENTRY', tuple(versions))
    return Case('HOLDOUT', 'Контроль вне 45', 'Ручной эталон', rule,
                tuple(events if events is not None else [Event('entryA', 'Q', 'ENTRY', D('2028-02-05'))]),
                facts or {'value': Fact.known(7), 'citizenship': Fact.known('AAA')},
                Snapshot('HOLD-SNAPSHOT', frozenset(approved if approved is not None else [v.id for v in versions])),
                complete, D(start), ())


def version(id, start, end=None, applicability=None, predicate=None):
    return Version(id, D(start), D(end) if end else None,
                   applicability if applicability is not None else TRUE(),
                   predicate if predicate is not None else GTE('value', 5))


def sig(c):
    return [x.signature() for x in evaluate(c, 'C')]


class IndependentFixtureTests(unittest.TestCase):
    def test_boundary_transition_with_other_dates(self):
        c = case([version('old', '2027-05-01', '2028-02-05'), version('new', '2028-02-05')])
        self.assertEqual(sig(c), [('entryA', 'new', 'SELECTED', 'SATISFIED')])

    def test_one_certain_one_unknown_is_not_a_selection(self):
        c = case([version('v1', '2027-01-01'), version('v2', '2027-01-01', applicability=EQ('citizenship', 'BBB'))],
                 facts={'value':Fact.known(7), 'citizenship': Fact.missing()})
        self.assertEqual(sig(c), [('entryA', None, 'UNKNOWN', 'NOT_RUN')])

    def test_two_certain_and_one_unknown_is_overlap(self):
        c = case([version('v1', '2027-01-01'), version('v2', '2027-01-01'),
                  version('v3', '2027-01-01', applicability=EQ('citizenship', 'BBB'))],
                 facts={'value':Fact.known(7), 'citizenship':Fact.missing()})
        self.assertEqual(sig(c), [('entryA', None, 'VERSION_OVERLAP', 'NOT_RUN')])

    def test_missing_country_remains_unknown(self):
        c = case([version('v1', '2027-01-01')], events=[Event('entryA', None, 'ENTRY', D('2028-02-05'))])
        self.assertEqual(sig(c), [('entryA', None, 'UNKNOWN', 'NOT_RUN')])

    def test_non_matching_type_dominates_missing_country(self):
        c = case([version('v1', '2027-01-01')], events=[Event('entryA', None, 'EXIT', D('2028-02-05'))])
        self.assertEqual(sig(c), [(None, None, 'NOT_APPLICABLE', 'NOT_RUN')])

    def test_partial_route_preserves_local_answer_and_marker(self):
        c = case([version('v1', '2027-01-01')], complete=False)
        self.assertEqual(sig(c), [('entryA', 'v1', 'SELECTED', 'SATISFIED'), (None, None, 'UNKNOWN', 'NOT_RUN')])

    def test_catalog_snapshot_prevents_future_version(self):
        old, new = version('old', '2027-01-01', '2028-01-01'), version('new', '2028-01-01')
        c = case([old, new], approved=['old'])
        self.assertEqual(sig(c), [('entryA', None, 'VERSION_GAP', 'NOT_RUN')])
        self.assertEqual(sig(replace(c, snapshot=Snapshot('HOLD-NEW', frozenset({'old', 'new'})))),
                         [('entryA', 'new', 'SELECTED', 'SATISFIED')])

    def test_event_mapping_cannot_be_swapped(self):
        c = case([version('old', '2027-01-01', '2028-01-01'), version('new', '2028-01-01')],
                 events=[Event('early', 'Q', 'ENTRY', D('2027-12-29')),
                         Event('late', 'Q', 'ENTRY', D('2028-02-05'))])
        wanted = (('early', 'old', 'SELECTED', 'SATISFIED'), ('late', 'new', 'SELECTED', 'SATISFIED'))
        self.assertTrue(exact_match(evaluate(c, 'C'), wanted))
        swapped = (('early', 'new', 'SELECTED', 'SATISFIED'), ('late', 'old', 'SELECTED', 'SATISFIED'))
        self.assertFalse(exact_match(evaluate(c, 'C'), swapped))

    def test_known_malformed_numeric_fact_reports_technical_error(self):
        c = case([version('v1', '2027-01-01')], facts={'value':Fact.known('7')})
        self.assertEqual(sig(c), [('entryA', 'v1', 'SELECTED', 'ERROR')])

    def test_unapproved_catalog_cannot_say_legal_requirement_absent(self):
        c = case([version('v1', '2027-01-01')], approved=[])
        self.assertEqual(sig(c), [('entryA', None, 'CATALOG_UNAVAILABLE', 'NOT_RUN')])

if __name__ == '__main__':
    unittest.main()
