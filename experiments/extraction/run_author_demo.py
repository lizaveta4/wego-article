"""One author-assisted candidate set, not an independent LLM experiment."""
from pathlib import Path
import json
from ingestion import *
from dataclasses import asdict
b = read(ROOT/'demo/pilot_bundle.json')
docs = validate_bundle(b)


def leaf(op, key='', value=None, *children):
    return dict(op=op, key=key, value=value, children=list(children))


def eq(key, value):
    return leaf('STRING_EQ', key, value)


def bool_(key, value=True):
    return leaf('BOOL_EQ', key, value)


def and_(*children):
    return leaf('AND', '', None, *children)


def ev(sid, roles):
    d = docs[sid]
    p = d['paragraphs'][0]
    return dict(source_id=sid, snapshot_id=d['snapshot_id'], paragraph_id=p['id'], quote=p['text'], supports=roles)


def rule(title, modality, p, q, scope, exception=None, start=None, end=None):
    return dict(title=title, modality=modality, applicability=p, predicate=q, exception=exception,
                effective_from=start, effective_to=end, scope_note=scope)


def item(tid, r, evidence):
    return dict(task_id=tid, status='DRAFT', rule=r, evidence=evidence, issues=[])
items = [
 item('E01', rule('Безвизовое пребывание по лимиту одной поездки', 'PERMISSION',
         and_(eq('passport_country', 'RUS'), eq('passport_type', 'ordinary'), leaf('STRING_IN', 'purpose', ['tourism', 'business'])),
         leaf('INTEGER_LTE', 'stay_days', 60), 'Только указанная категория паспорта, целей и длительность одной поездки; не весь допуск к въезду.'),
      [ev('TR_VISA', ['applicability', 'predicate'])]),
 item('E02', rule('Общее ограничение срока пребывания', 'OBLIGATION', bool_('visa_or_exemption'),
         leaf('INTEGER_LTE', 'max_days_in_180', 90), 'Общий лимит при применимости режимов визы или освобождения; максимум дней вычислен отдельно.'),
      [ev('TR_GENERAL', ['applicability', 'predicate'])]),
 item('E03', rule('Остаточный срок действия паспорта посетителя', 'OBLIGATION',
         eq('traveller_type', 'visitor'), leaf('DATE_GTE_EVENT_PLUS_MONTHS', 'passport_expiry', 6), 'Только срок паспорта для посетителя; не визовая готовность.'),
      [ev('SG_ENTRY', ['applicability', 'predicate'])]),
 item('E04', rule('ETA для применимой категории неевропейских посетителей', 'OBLIGATION',
         bool_('eligible_non_european_visitor'), bool_('eta_valid'),
         'Категория посетителя установлена отдельно; проверены только указанное введение ETA и известное исключение, не все освобождения.',
         exception=bool_('uk_permission_valid'), start='2025-01-08'),
      [ev('UK_NEWS', ['applicability', 'predicate', 'effective_from']), ev('UK_AMEND', ['exception'])]),
 dict(task_id='E05', status='NEEDS_REVIEW', rule=None, evidence=[ev('CN_FAQ', [])],
      issues=['Фрагмент указывает начало отсчёта времени, но не полный перечень условий получения разрешения, правомочные категории, предел срока или решение пограничного органа.']),
]
r = {'bundle_sha256':digest(b), 'items':items}
write(ROOT/'demo/author_candidates.json', r)
validated = validate_response(r, b)
write(ROOT/'results/author_validation.json', validated)
assert all(x['valid'] for x in validated['items'])


def K(x):
    return {'state':'KNOWN', 'value':x}


def M():
    return {'state':'MISSING', 'value':None}
cases = [
 ('E01', 'A01', '2026-12-24', {'passport_country':K('RUS'), 'passport_type':K('ordinary'), 'purpose':K('tourism'), 'stay_days':K(10)}),
 ('E01', 'A02', '2026-12-24', {'passport_country':K('RUS'), 'passport_type':K('ordinary'), 'purpose':K('business'), 'stay_days':K(61)}),
 ('E02', 'A03', '2026-12-24', {'visa_or_exemption':K(True), 'max_days_in_180':K(91)}),
 ('E03', 'A04', '2026-12-24', {'traveller_type':K('visitor'), 'passport_expiry':K('2027-05-24')}),
 ('E04', 'A05', '2025-01-08', {'eligible_non_european_visitor':K(True), 'eta_valid':K(False), 'uk_permission_valid':K(False)}),
 ('E04', 'A06', '2025-01-08', {'eligible_non_european_visitor':K(True), 'eta_valid':K(False), 'uk_permission_valid':K(True)}),
 ('E04', 'A07', '2025-01-08', {'eligible_non_european_visitor':K(True), 'eta_valid':K(False), 'uk_permission_valid':M()}),
]
receipts = {}
for it in items:
    tid = it['task_id']
    if it['status'] != 'DRAFT':
        continue
    start = '2025-01-08' if tid == 'E04' else '2026-12-24'
    end = (parse_date(start)+timedelta(days=1)).isoformat()
    receipts[tid] = approve(b, r, tid, 'ChatGPT author-assisted demonstration', start, end,
        'Демонстрационное подтверждение автором прототипа: проверены цитаты и узкая интерпретация; не независимая или юридическая экспертиза.',
        digest(it), 'AUTHOR_DEMO')
write(ROOT/'results/author_demo_receipts.json', receipts)
records = []
for tid, id, when, facts in cases:
    record = check(b, r, receipts[tid], {'id':id, 'date':when, 'facts':facts})
    records.append(record)
write(ROOT/'demo/demo_cases.json', [{'task_id':t, 'id':i, 'date':d, 'facts':f} for t, i, d, f in cases])
write(ROOT/'results/author_demo_checks.json', records)
print('Author-assisted sample:', len(items), 'items,', len(receipts), 'demo approvals')
for record in records:
    row = record['results'][0]
    print(record['case_id'], row['determination'], row['check'], row['outcome'])
