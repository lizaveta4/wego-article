import copy, unittest
from monitoring import *

class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.b = read(ROOT/'local_capture/source_bundle.json')
        cls.r = author_candidates(cls.b)
        reasons = read(ROOT/'historical_windows.json')
        cls.receipts = {i['task_id']:historical_receipt(cls.b, cls.r, i['task_id'], reasons[i['task_id']], digest(i)) for i in cls.r['items']}
    def test_four_structurally_valid(self):
        self.assertTrue(all(i['valid'] for i in validate_response(self.r, self.b)['items']))
    def test_two_real_documents_changed(self):
        rows = read(ROOT/'local_capture/historical_detection.json')
        self.assertEqual(len(rows), 2)
        self.assertTrue(all(i['status'] == 'TEXT_CHANGED_REVIEW' and not i['catalog_change_automatic'] for i in rows))
    def test_all_replay_cases(self):
        res = evaluate(self.b, self.r, self.receipts, read(ROOT/'cases.json'))
        self.assertEqual(len(res), 23)
        self.assertTrue(all(x['match'] for x in res))
    def test_missing_receipt(self):
        rec = copy.deepcopy(self.receipts)
        del rec['H01_AFTER']
        with self.assertRaises(ValueError):
            catalog(self.b, self.r, rec)
    def test_candidate_changed_receipt_invalid(self):
        r = copy.deepcopy(self.r)
        r['items'][1]['rule']['predicate']['value'] = 241
        with self.assertRaises(ValueError):
            catalog(self.b, r, self.receipts)
    def test_wrong_hash_and_wrong_scope(self):
        r = copy.deepcopy(self.r)
        r['items'][0]['evidence'][0]['snapshot_id'] = '0'*64
        self.assertFalse(validate_response(r, self.b)['items'][0]['valid'])
    def test_same_url_no_difference(self):
        self.assertFalse(compare_bundles(self.b, self.b)['review_required'])
    def test_same_url_changed_text_detected_not_published(self):
        docs = validate_bundle(self.b)
        s = docs['CN_BEFORE']
        docs['CN_BEFORE'] = snapshot('CN_BEFORE', '\n'.join(p['text'] for p in s['paragraphs'])+'\nTEST ONLY', '2026-12-24', 'SYNTHETIC_SOFTWARE_TEST')
        changed = bundle(list(docs.values()))
        self.assertTrue(compare_bundles(self.b, changed)['review_required'])
        with self.assertRaises(ValueError):
            catalog(changed, self.r, self.receipts)
    def test_transition_booking_boundary_exclusive(self):
        self.assertTrue(transition_eligible('2024-11-26T14:59:59Z', '2024-12-24T15:00:00Z', True, True))
        self.assertFalse(transition_eligible('2024-11-26T15:00:00Z', '2024-12-24T15:00:00Z', True, True))
    def test_transition_arrival_boundary_inclusive(self):
        self.assertTrue(transition_eligible('2024-11-25T10:00:00Z', '2024-12-24T15:00:00Z', True, True))
        self.assertFalse(transition_eligible('2024-11-25T10:00:00Z', '2024-12-24T15:00:01Z', True, True))
    def test_missing_with_known_disqualifier(self):
        self.assertIsNone(transition_eligible(None, '2024-11-27T00:00:00Z', True, True))
        self.assertFalse(transition_eligible(None, '2024-12-25T00:00:00Z', None, None))
        self.assertFalse(transition_eligible(None, None, False, None))
    def test_naive_timestamp_refused(self):
        with self.assertRaises(ValueError):
            transition_eligible('2024-11-25T10:00:00', '2024-12-24T10:00:00Z', True, True)
    def test_old_versions_preserved_no_full_coverage(self):
        a = catalog(self.b, self.r, self.receipts, False)
        z = catalog(self.b, self.r, self.receipts)
        self.assertEqual([x.versions[0] for x in a.rules], [x.versions[0] for x in z.rules])
        self.assertEqual(z.covered_actions, frozenset())
        self.assertEqual([len(x.versions) for x in z.rules], [2, 2])
if __name__ == '__main__':
    unittest.main(verbosity=2)
