import copy, unittest
from ingestion import *
from pathlib import Path


class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.b = read(ROOT/'demo/pilot_bundle.json')
        cls.r = read(ROOT/'demo/author_candidates.json')
        cls.receipts = read(ROOT/'results/author_demo_receipts.json')
    def item(self, tid='E01'):
        return copy.deepcopy(next(i for i in self.r['items'] if i['task_id'] == tid))
    def approve_item(self, item, **kw):
        r = copy.deepcopy(self.r)
        r['items'] = [item if x['task_id'] == item['task_id'] else x for x in r['items']]
        return approve(self.b, r, item['task_id'], kw.get('reviewer', 'demo'), kw.get('start', '2026-12-24'), kw.get('end', '2026-12-25'), 'test only', kw.get('hash', digest(item)), 'AUTHOR_DEMO')
    def test_pilot_reproducible(self):
        self.assertEqual(pilot(), self.b)
    def test_all_author_items_structurally_valid(self):
        self.assertTrue(all(x['valid'] for x in validate_response(self.r, self.b)['items']))
    def test_draft_cannot_be_compiled_without_receipt(self):
        with self.assertRaises(ValueError):
            to_catalog(self.b, self.r, {})
    def test_unresolved_cannot_be_approved(self):
        with self.assertRaises(ValueError):
            self.approve_item(self.item('E05'))
    def test_fake_quote_rejected(self):
        i = self.item()
        i['evidence'][0]['quote'] = 'invented statement'
        with self.assertRaises(ValueError):
            validate_item(i, self.b)
    def test_wrong_paragraph_rejected(self):
        i = self.item()
        i['evidence'][0]['paragraph_id'] = 'TR_VISA-P9999'
        with self.assertRaises(ValueError):
            validate_item(i, self.b)
    def test_wrong_snapshot_rejected(self):
        i = self.item()
        i['evidence'][0]['snapshot_id'] = '0'*64
        with self.assertRaises(ValueError):
            validate_item(i, self.b)
    def test_unrelated_source_rejected(self):
        i = self.item()
        i['evidence'][0]['source_id'] = 'SG_ENTRY'
        with self.assertRaises(ValueError):
            validate_item(i, self.b)
    def test_missing_role_rejected(self):
        i = self.item()
        i['evidence'][0]['supports'] = ['applicability']
        with self.assertRaises(ValueError):
            validate_item(i, self.b)
    def test_unknown_fact_rejected(self):
        i = self.item()
        i['rule']['predicate']['key'] = 'invented_fact'
        with self.assertRaises(ValueError):
            validate_item(i, self.b)
    def test_bool_is_not_integer(self):
        i = self.item()
        i['rule']['predicate']['value'] = True
        with self.assertRaises(ValueError):
            validate_item(i, self.b)
    def test_unknown_operation_rejected(self):
        i = self.item()
        i['rule']['predicate']['op'] = 'EXECUTE'
        with self.assertRaises(ValueError):
            validate_item(i, self.b)
    def test_wrong_candidate_hash(self):
        with self.assertRaises(ValueError):
            self.approve_item(self.item(), hash='f'*64)
    def test_unknown_effective_date_cannot_be_projected_to_future(self):
        with self.assertRaises(ValueError):
            self.approve_item(self.item(), start='2027-01-01', end='2027-01-02')
    def test_cannot_approve_before_explicit_start(self):
        with self.assertRaises(ValueError):
            self.approve_item(self.item('E04'), start='2025-01-07', end='2025-01-08')
    def test_tampered_receipt(self):
        a = copy.deepcopy(self.receipts['E01'])
        a['reviewed_interval'][1] = '2030-01-01'
        with self.assertRaises(ValueError):
            to_catalog(self.b, self.r, a)
    def test_source_bundle_change_blocks_previous_receipt(self):
        docs = validate_bundle(self.b)
        d = docs['TR_VISA']
        docs['TR_VISA'] = snapshot('TR_VISA', d['paragraphs'][0]['text']+' TEST FIXTURE ONLY', '2026-12-24', 'SYNTHETIC_TEST')
        changed = bundle(list(docs.values()))
        with self.assertRaises(ValueError):
            to_catalog(changed, self.r, self.receipts['E01'])
    def test_no_full_action_coverage_from_excerpts(self):
        self.assertEqual(to_catalog(self.b, self.r, self.receipts['E01']).covered_actions, frozenset())
    def test_identical_snapshot(self):
        self.assertFalse(compare_bundles(self.b, self.b)['review_required'])
    def test_text_change_detected(self):
        docs = validate_bundle(self.b)
        d = docs['TR_VISA']
        docs['TR_VISA'] = snapshot('TR_VISA', d['paragraphs'][0]['text']+' TEST FIXTURE ONLY', '2026-12-24', 'SYNTHETIC_TEST')
        v = compare_bundles(self.b, bundle(list(docs.values())))
        self.assertTrue(v['review_required'])
        self.assertEqual(sum(x['status'] == 'TEXT_CHANGED_REVIEW' for x in v['changes']), 1)
    def test_removed_source_requires_review(self):
        v = compare_bundles(self.b, bundle([d for d in self.b['documents'] if d['source_id'] != 'TR_VISA']))
        self.assertTrue(v['review_required'])
    def test_html_capture_strips_script(self):
        s = from_raw('TR_VISA', b'<html><nav>ignore</nav><main><p>First paragraph</p><script>hidden test</script><p>Second paragraph</p></main></html>', '2026-12-24', 'html', 'SYNTHETIC_TEST')
        text = ' '.join(x['text'] for x in s['paragraphs'])
        self.assertIn('First paragraph', text)
        self.assertNotIn('hidden test', text)
        self.assertNotIn('ignore', text)
    def test_subset_prompt_and_validation(self):
        b = bundle([v for v in self.b['documents'] if v['source_id'] in {'TR_VISA', 'TR_GENERAL', 'SG_ENTRY'}])
        self.assertEqual({t['id'] for t in active_tasks(b)}, {'E01', 'E02', 'E03'})
        self.assertIn('TR_VISA-P0001', make_prompt(b))
        r = {'bundle_sha256':digest(b), 'items':[i for i in self.r['items'] if i['task_id'] in {'E01', 'E02', 'E03'}]}
        self.assertTrue(all(x['valid'] for x in validate_response(r, b)['items']))
    def test_exact_quote_does_not_prove_semantics(self):
        # A wrong but type-valid threshold with the original real quote is NOT caught by structural validation.
        i = self.item()
        i['rule']['predicate']['value'] = 600
        validate_item(i, self.b)
        r = copy.deepcopy(self.r)
        r['items'] = [i if x['task_id'] == 'E01' else x for x in r['items']]
        with self.assertRaises(ValueError):
            to_catalog(self.b, r, self.receipts['E01'])
    def test_case_outputs(self):
        cases = read(ROOT/'demo/demo_cases.json')
        expected = ['PERMISSION_CONDITIONS_MET', 'PERMISSION_CONDITIONS_NOT_MET', 'OBLIGATION_NOT_MET', 'OBLIGATION_NOT_MET', 'OBLIGATION_NOT_MET', 'NOT_APPLICABLE', 'UNRESOLVED']
        actual = [check(self.b, self.r, self.receipts[c['task_id']], c)['results'][0]['outcome'] for c in cases]
        self.assertEqual(expected, actual)
    def e02_prohibition(self):
        i = self.item('E02')
        i['rule']['modality'] = 'PROHIBITION'
        i['rule']['predicate']['op'] = 'INTEGER_GTE'
        i['rule']['predicate']['value'] = 91
        r = copy.deepcopy(self.r)
        r['items'] = [i if x['task_id'] == 'E02' else x for x in r['items']]
        return i, r
    def test_e02_alternative_prohibition_valid(self):
        i, r = self.e02_prohibition()
        validate_item(i, self.b)
        a = self.approve_item(i)
        cat = to_catalog(self.b, r, a)
        self.assertEqual(cat.rules[0].action, TASKS['E02']['action'])
        self.assertEqual(cat.covered_actions, frozenset())
    def test_e02_permission_rejected(self):
        i = self.item('E02')
        i['rule']['modality'] = 'PERMISSION'
        with self.assertRaisesRegex(ValueError, 'modality not allowed'):
            validate_item(i, self.b)
    def test_unscoped_prohibition_still_rejected(self):
        i = self.item('E03')
        i['rule']['modality'] = 'PROHIBITION'
        with self.assertRaisesRegex(ValueError, 'task lacks action scope'):
            validate_item(i, self.b)
    def test_e02_boundary_and_missing_equivalence(self):
        i, r = self.e02_prohibition()
        a = self.approve_item(i)
        K = lambda v: {'state':'KNOWN', 'value':v}
        M = {'state':'MISSING', 'value':None}
        I = {'state':'INCONSISTENT', 'value':None}
        cases = [(K(True), K(0), 'OBLIGATION_MET', 'PROHIBITION_NOT_TRIGGERED'),
               (K(True), K(89), 'OBLIGATION_MET', 'PROHIBITION_NOT_TRIGGERED'),
               (K(True), K(90), 'OBLIGATION_MET', 'PROHIBITION_NOT_TRIGGERED'),
               (K(True), K(91), 'OBLIGATION_NOT_MET', 'PROHIBITION_TRIGGERED'),
               (K(True), K(180), 'OBLIGATION_NOT_MET', 'PROHIBITION_TRIGGERED'),
               (K(False), K(91), 'NOT_APPLICABLE', 'NOT_APPLICABLE'),
               (M, K(90), 'UNRESOLVED', 'UNRESOLVED'),
               (K(True), M, 'UNRESOLVED', 'UNRESOLVED'),
               (K(True), I, 'UNRESOLVED', 'UNRESOLVED')]
        for n, (basis, days, expected_o, expected_p) in enumerate(cases):
            with self.subTest(n=n):
                c = {'id':str(n), 'date':'2026-12-24', 'facts':{'visa_or_exemption':basis, 'max_days_in_180':days}}
                self.assertEqual(check(self.b, self.r, self.receipts['E02'], c)['results'][0]['outcome'], expected_o)
                self.assertEqual(check(self.b, r, a, c)['results'][0]['outcome'], expected_p)
    def test_e02_prohibition_cannot_inherit_obligation_receipt(self):
        i, r = self.e02_prohibition()
        with self.assertRaises(ValueError):
            to_catalog(self.b, r, self.receipts['E02'])
    def test_receipt_from_old_contract_requires_new_review(self):
        a = copy.deepcopy(self.receipts['E02'])
        del a['contract_version']
        del a['contract_sha256']
        a['receipt_sha256'] = digest({k:v for k, v in a.items() if k != 'receipt_sha256'})
        with self.assertRaisesRegex(ValueError, 'contract changed'):
            to_catalog(self.b, self.r, a)
    def test_receipt_changed_contract_hash_requires_new_review(self):
        a = copy.deepcopy(self.receipts['E02'])
        a['contract_sha256'] = '0'*64
        a['receipt_sha256'] = digest({k:v for k, v in a.items() if k != 'receipt_sha256'})
        with self.assertRaisesRegex(ValueError, 'contract changed'):
            to_catalog(self.b, self.r, a)
if __name__ == '__main__':
    unittest.main(verbosity=2)
