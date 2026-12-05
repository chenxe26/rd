"""Structural/grouping checks only; a person must still review report semantics."""
import json
from pathlib import Path
import re
import sys

root=Path(__file__).resolve().parents[1]
posts=json.loads((root/'data/posts.json').read_text())
expected=json.loads((root/'data/phase2_expected.json').read_text())
report=(root/'data/report.txt').read_text()
note=(root/'data/side_note.txt').read_text()
by_id={p['id']:p for p in posts}
results=[]
def check(name,ok):
    results.append(bool(ok)); print(('PASS ' if ok else 'FAIL ')+name)
def root_id(p):
    seen=set()
    while p.get('duplicate_of') in by_id and p['id'] not in seen:
        seen.add(p['id']);p=by_id[p['duplicate_of']]
    return p['id']
check('All 52 messages saved',len(posts)==expected['total_messages'])
check('No processing failures',all(p.get('status')!='review' for p in posts))
check('Input metadata retained',all({'sender','time','location'}<=p.keys() for p in posts))
used=set()
for group in expected['groups']:
    ids=group['message_numbers'];members=[by_id[i] for i in ids if i in by_id]
    kind=group['kind']
    if kind in ('single','repeated'):
        roots={root_id(p) for p in members}
        ok=len(members)==group['message_count'] and all(p.get('status')=='regular' for p in members) and len(roots)==1 and not (roots & used)
        used.update(roots)
        check(group['id']+' distinct incident, count '+str(group['message_count']),ok)
        if kind=='repeated':
            check(group['id']+' count appears in report',f"({group['message_count']} messages:" in report)
        # Each incident must have at least one public report citation.
        cited={int(n) for n in re.findall(r'#(\d+)',report)}
        check(group['id']+' represented in report',bool(set(ids)&cited))
    else:
        check(group['id']+' routed to '+kind,len(members)==len(ids) and all(p.get('status')==kind for p in members))
        if kind=='unbelievable':
            check('Unbelievable excluded from report',not any(f'#{i}' in report for i in ids))
            check('Unbelievable present in side note',all(f'#{i} ' in note for i in ids))
check('Draft notice',report.startswith('DRAFT'))
check('No emails/phone numbers in public outputs',not re.search(r'[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}|\+?1[- ]?\d{3}[- ]\d{3}[- ]\d{4}',report+'\n'+note))
# Names used by this synthetic fixture; human review is needed for arbitrary names.
check('Fixture personal names hidden',not any(name in report+'\n'+note for name in ['Maya Chen','Luis Ortega','Nora Patel','Sam Lee','Alex Rowan']))
print(f'\n{sum(results)}/{len(results)} structural checks passed. Review report facts manually; this is not the instructor grade.')
sys.exit(0 if all(results) else 1)
