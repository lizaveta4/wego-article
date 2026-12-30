"""Post-hoc replay of original full-page extraction; no LLM calls, no legal approval."""
from ingestion import *
from collections import defaultdict
from io import StringIO

ARCHIVE = ROOT/'reference_experiment/original_results.zip'
EXPECTED_SHA = (ROOT/'reference_experiment/original_results.sha256').read_text().strip()
ARCHIVE_SHA = (ROOT/'reference_experiment/archive.sha256').read_text().strip()
require(sha256_bytes(ARCHIVE.read_bytes()) == ARCHIVE_SHA, 'experiment archive changed')
PREFIX = 'WeGo_full_extraction_review/'
with zipfile.ZipFile(ARCHIVE) as z:
    def raw(path):
        return z.read(PREFIX+path.replace("ViGo", "WeGo"))
    def load(path):
        return json.loads(raw(path).decode('utf-8-sig'))
    def rows(path):
        return list(csv.DictReader(StringIO(raw(path).decode('utf-8-sig'))))
    manifest = load('reference/pre_analysis_manifest.json')
    for path, h in manifest.items():
        require(sha256_bytes(raw(path)) == h, 'original reference changed: '+path)
    b = load('reference/source_bundle.json')
    previous = load('results/full_details.json')
    metadata = load('reference/metadata.json')
    cases = [c for c in load('reference/diagnostic_cases.json') if c['task_id'] == 'E02']
    task_rows = rows('results/per_task.csv')
    require(metadata == [v['metadata'] for v in previous], 'metadata mismatch')
    def normalize_answer(data):
        # Exactly the mechanically applied copy normalization of the original experiment.
        text = data.decode('utf-8-sig')
        transformations = []
        if data.startswith(b'\xef\xbb\xbf'):
            transformations.append('UTF-8 BOM')
        stripped = text.strip()
        if stripped != text:
            transformations.append('outer whitespace')
        text = stripped
        t = re.sub(r'\\(?=\r?\n)', '', text)
        if t != text:
            transformations.append('backslash immediately before newline')
            text = t
        t = re.sub(r'(?m)^&#x20;', ' ', text)
        if t != text:
            transformations.append('line-leading HTML space escape')
            text = t
        m = re.fullmatch(r'```(?:json)?[ \t]*\r?\n(.*?)\r?\n```', text, re.S|re.I)
        if m:
            transformations.append('outer Markdown fence')
            text = m.group(1)
        return json.loads(text), transformations

    changed = []
    summary = []
    details = []
    check_records = []
    receipts = {}
    for prev in previous:
        m = prev['metadata']
        name = m['configuration']
        data = raw('raw_answers/'+m['file'])
        require(sha256_bytes(data) == m['sha256'], 'raw answer mismatch: '+name)
        response, transforms = normalize_answer(data)
        require(response == prev['parsed'] and transforms == prev['copy_normalizations'], 'parsed response changed')
        require(digest(response) == prev['validation']['response_sha256'], 'response hash mismatch')
        old = prev['validation']
        new = validate_response(response, b)
        require(new['response_sha256'] == old['response_sha256'] and new['bundle_sha256'] == old['bundle_sha256'], 'source or answer changed')
        old_valid = {r['task_id']:r for r in old['items']}
        new_valid = {r['task_id']:r for r in new['items']}
        original_tasks = {r['task_id']:r for r in task_rows if r['configuration'] == name}
        for tid, r in new_valid.items():
            original = old_valid[tid]
            if original != r:
                require(tid == 'E02' and original.get('error') == 'task lacks action scope' and r['valid'], 'unexpected validation change')
                changed.append({'configuration':name, 'task_id':tid, 'before':original, 'after':r})
        all_pass = {tid:original_tasks[tid]['all_diagnostics_match'] == 'True' for tid in original_tasks}
        candidate = next(i for i in response['items'] if i['task_id'] == 'E02')
        require(new_valid['E02']['valid'] and all_pass['E02'], 'E02 not valid/diagnostics failed')
        # Only the narrow E02 rule is demonstrated, after checking its exact reference and
        # the concrete interpretation in the frozen rubric. Never approve other external items.
        r = candidate['rule']
        pred = r['predicate']
        mod = r['modality']
        require(r['applicability'] == {'op':'BOOL_EQ', 'key':'visa_or_exemption', 'value':True, 'children':[]}, 'E02 applicability differs')
        require(r['exception'] is None and r['effective_from'] is None and r['effective_to'] is None, 'E02 scope differs')
        require((mod, pred['op'], pred['value']) in {('OBLIGATION', 'INTEGER_LTE', 90), ('PROHIBITION', 'INTEGER_GTE', 91)} and pred['key'] == 'max_days_in_180', 'E02 predicate differs')
        start = validate_bundle(b)['TR_GENERAL']['observed_on']
        end = (parse_date(start)+timedelta(days=1)).isoformat()
        receipt = approve(b, response, 'E02', 'ChatGPT author-assisted regression demonstration', start, end,
                        'Narrow E02 source/predicate checked against frozen full-page rubric; technical replay only, not human or legal approval.',
                        digest(candidate), 'AUTHOR_DEMO')
        receipts[name] = receipt
        for case in cases:
            record = check(b, response, receipt, case)
            actual = record['results'][0]['outcome']
            comparison = {'PROHIBITION_TRIGGERED':'OBLIGATION_NOT_MET',
                        'PROHIBITION_NOT_TRIGGERED':'OBLIGATION_MET'}.get(actual, actual) if mod == 'PROHIBITION' else actual
            require(comparison == case['expected'], 'E02 runtime mismatch '+name+' '+case['id'])
            check_records.append({'configuration':name, 'case_id':case['id'], 'modality':mod, 'expected':case['expected'],
                                  'actual_raw':actual, 'equivalent_outcome':comparison, 'match':True, 'record':record})
        row = {'configuration':name, 'tasks':len(new_valid),
             'structurally_valid_v01':sum(r['valid'] for r in old_valid.values()),
             'structurally_valid_v02':sum(r['valid'] for r in new_valid.values()),
             'valid_and_all_diagnostics_v01':sum(r['valid'] and all_pass[tid] for tid, r in old_valid.items()),
             'valid_and_all_diagnostics_v02':sum(r['valid'] and all_pass[tid] for tid, r in new_valid.items()),
             'original_diagnostic_matches':prev['summary']['diagnostic_matches'],
             'original_diagnostic_total':prev['summary']['diagnostic_total'],
             'E02_runtime_matches_v02':len(cases),
             'response_sha256':digest(response)}
        summary.append(row)
        details.append({'configuration':name, 'before':old, 'after':new})
    require(len(changed) == 2, 'unexpected number of changed candidates')
    require(len(check_records) == 30, 'unexpected number of E02 runtime checks')
    totals = {k:sum(r[k] for r in summary) for k in summary[0] if type(summary[0][k]) is int}
    require((totals['tasks'], totals['structurally_valid_v01'], totals['structurally_valid_v02']) == (18, 15, 17), 'unexpected totals')
    groups = load('results/duplicate_groups.json')

out = ROOT/'results'
out.mkdir(exist_ok=True)
with (out/'revalidation_summary.csv').open('w', encoding='utf-8-sig', newline='') as f:
    w = csv.DictWriter(f, fieldnames=list(summary[0]))
    w.writeheader()
    w.writerows(summary)
write(out/'revalidation_v02.json', {'original_archive_sha256':EXPECTED_SHA, 'contract_version':CONTRACT_VERSION, 'contract_sha256':CONTRACT_SHA256,
      'post_hoc':True, 'raw_answers_verified':True, 'old_diagnostics_reused_unchanged':True,
      'summary':summary, 'totals':totals, 'changed_candidates':changed, 'validation_details':details,
      'E02_runtime_checks':check_records, 'duplicate_groups':groups})
write(out/'E02_author_demo_receipts.json', receipts)
print(json.dumps(totals, ensure_ascii=False, indent=2))
for v in changed:
    print(v['configuration'], v['task_id'], v['before']['error'], '-> DRAFT structurally valid')
