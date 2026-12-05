"""ReliefDesk CLI. Run python3 main.py --input data/phase2_test.json --reset.
With no --input, accept individual messages, demo, report, and quit interactively.
"""
import argparse
import json
import math
import re
from pathlib import Path
import sys

from llm.details import extract_details
from llm.duplicates import find_duplicate
from llm.fact_check import check_report
from llm.language import process_post
from llm.privacy import redact
from llm.report_writer import write_section
from llm.sorter import sort_post
from llm.triage import assess_message
from llm.utils import load_data, save_data, split_sentences, DATA_FOLDER

UNKNOWN_AREA = 'PLACE NOT GIVEN'
DRAFT = 'DRAFT situation report, for coordinator review. Not sent to anyone.'


def validate_records(records):
    if not isinstance(records,list):
        raise ValueError('Input must be a JSON list of messages.')
    for index, row in enumerate(records,1):
        if not isinstance(row,dict) or not {'time','sender','location','message'} <= row.keys():
            raise ValueError(f'Message {index} must contain time, sender, location, message.')
        if not all(isinstance(row[key],str) for key in ('time','sender','message')):
            raise ValueError(f'Message {index}: time, sender and message must be strings.')
        loc=row['location']
        if loc is not None:
            keys=('latitude','longitude','accuracy_m')
            if not isinstance(loc,dict) or not all(type(loc.get(k)) in (int,float) and math.isfinite(loc[k]) for k in keys):
                raise ValueError(f'Message {index}: invalid location.')
            if not (-90<=loc['latitude']<=90 and -180<=loc['longitude']<=180 and loc['accuracy_m']>=0):
                raise ValueError(f'Message {index}: location out of range.')
    return records


def area_name(post):
    return post['places'][0] if post.get('places') else UNKNOWN_AREA


def handle_post(message):
    row=message if isinstance(message,dict) else {'time':'','sender':'','location':None,'message':message}
    validate_records([row])
    posts=load_data('posts.json')
    post={'id':max((p['id'] for p in posts),default=0)+1,
          'time':row['time'],'sender':row['sender'],'location':row['location'],
          'text':'','language':'unknown','need_type':'other','urgency':'low',
          'kind':'report','places':[],'needs':[],'amounts':[],'times':[],
          'duplicate_of':None,'status':'review','reason':''}
    try:
        # Hide source personal details before translation and before subsequent tools.
        source=redact(row['message'])['redacted_text'] if any(c.isalnum() for c in row['message']) else row['message']
        post['source_text']=source
        if not source.strip() or not any(c.isalnum() for c in source):
            post.update(text=source,status='unusual',reason='Empty or non-text message.')
        else:
            language=process_post(source)
            post['language']=language['language']
            post['text']=redact(language['english'])['redacted_text']
            routing=assess_message(post['text'])
            post.update(status=routing['status'])
            # Fixed reason avoids echoing model-supplied names or invented details.
            post['reason']={'regular':'','unusual':'No relevant disaster need or damage.',
                            'unbelievable':'Unverified extraordinary claim; human review required.'}[post['status']]
            if post['status']=='regular':
                post.update(sort_post(post['text']))
                post.update(extract_details(post['text']))
                earlier=[p for p in posts if p.get('status','regular')=='regular']
                post.update(find_duplicate(post['text'],post['need_type'],post['kind'],post['places'],earlier))
    except Exception as error:
        # Save every input, even when a model fails. Never publish unredacted source text.
        post.update(status='review',reason=f'Processing failed ({type(error).__name__}); coordinator review required.')
    posts.append(post)
    save_data('posts.json',posts)
    return f"logged #{post['id']}: {post['status']}" + (f", same as #{post['duplicate_of']}" if post['duplicate_of'] else '')


def incident_groups(posts):
    regular={p['id']:p for p in posts if p.get('status','regular')=='regular'}
    groups={}
    for post in regular.values():
        root=post; visited=set()
        while root.get('duplicate_of') in regular and root['id'] not in visited:
            visited.add(root['id']); root=regular[root['duplicate_of']]
        groups.setdefault(root['id'],[]).append(post)
    return list(groups.values())


def group_by_area(posts):
    areas={}
    for group in incident_groups(posts):
        areas.setdefault(area_name(group[0]).upper(),[]).append(group)
    return areas


def build_report():
    posts=load_data('posts.json')
    lines=[DRAFT]
    for area, groups in group_by_area(posts).items():
        lines.extend(['',area])
        for group in groups:
            # Each incident is summarized independently; every repeat remains evidence.
            # Only the first message is summarized, so one incident gives one line, not one per repeat.
            # Every message in the group is still used as evidence by Fact Checking below.
            section=write_section(area,[group[0]['text']])
            # A fluent summary must not drop a source quantity/location number.
            # Use the first source as an extractive fallback instead of guessing it.
            source_numbers = set(re.findall(r'\b\d+\b', group[0]['text']))
            section_numbers = set(re.findall(r'\b\d+\b', section))
            if not source_numbers <= section_numbers:
                section = ''
            evidence=[{'id':p['id'],'text':p['text']} for p in group]
            published = set()
            for raw in re.split(r'\n|(?=\b(?:Needs|Damage):)', section):
                raw=raw.strip().lstrip('- ').strip()
                category,sep,body=raw.partition(':')
                if not sep or category.lower() not in ('needs','damage'):
                    continue
                checked=check_report(body.strip(),evidence)
                for claim in checked['claims']:
                    if claim['status']!='supported':
                        continue
                    # Defense in depth: public outputs are re-redacted.
                    safe=redact(claim['claim'])['redacted_text']
                    ids=', '.join('#'+str(p['id']) for p in group)
                    published.add(category.lower())
                    noun = 'message' if len(group) == 1 else 'messages'
                    lines.append(f"{category.title()}: {safe} ({len(group)} {noun}: {ids})")
            # Quote source evidence for a category the summary/checker omitted.
            # This is a source claim, not an independently verified fact.
            for category, pattern in (
                ('damage', r'\b(?:collapsed|flooded|damaged|destroyed|broke|broken|down|lost power|no power|'
                           r'blocked|closed|buried|fell|fallen|landslides?|leak|out of power)\b'),
                ('needs', r'\b(?:need|needs|needed|without|lack|trapped|missing|no clean|no safe|send|help)\b'),
            ):
                if category in published:
                    continue
                for source in group:
                    quotes = [sentence for sentence in split_sentences(source['text'])
                              if re.search(pattern, sentence, re.I)
                              and not re.search(r'\b(?:call me|contact me|my name|email me)\b', sentence, re.I)]
                    if quotes:
                        quote = quotes[0]
                        if category == 'damage' and ' because ' in quote:
                            cause = quote.split(' because ', 1)[1]
                            if re.search(pattern, cause, re.I):
                                quote = cause[0].upper() + cause[1:]
                        safe = redact(quote)['redacted_text']
                        ids = ', '.join('#'+str(p['id']) for p in group)
                        noun = 'message' if len(group) == 1 else 'messages'
                        lines.append(f"{category.title()}: {safe} ({len(group)} {noun}: {ids})")
                        published.add(category)
                        break
            # Never drop an incident: if nothing above was written for it, quote its first message.
            # Personal details are already hidden in the text.
            if not published:
                safe = redact(group[0]['text'])['redacted_text']
                ids = ', '.join('#'+str(p['id']) for p in group)
                noun = 'message' if len(group) == 1 else 'messages'
                lines.append(f"Report: {safe} ({len(group)} {noun}: {ids})")
    return '\n'.join(lines)+'\n'


def write_outputs():
    report=build_report()
    posts=load_data('posts.json')
    notes=['DRAFT side note for coordinator/authority review. Claims below are unverified. Not sent to anyone.']
    for post in posts:
        if post.get('status') in ('unbelievable','review','unusual'):
            # Do not expose metadata (sender/location/time) in public outputs.
            text=redact(post['text'])['redacted_text'] if post['text'] else '[Text unavailable for safe publication.]'
            notes.append(f"#{post['id']} [{post['status']}]: {text}\n{post['reason']}")
    DATA_FOLDER.mkdir(parents=True,exist_ok=True)
    (DATA_FOLDER/'report.txt').write_text(report,encoding='utf-8')
    (DATA_FOLDER/'side_note.txt').write_text('\n\n'.join(notes)+'\n',encoding='utf-8')
    return report


def run(command):
    if command.lower()=='report':
        print(write_outputs())
    else:
        print(handle_post(command))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input',type=Path,help='JSON input list in the README Goals format')
    parser.add_argument('--reset',action='store_true',help='Start with empty posts; back up existing data first')
    args=parser.parse_args()
    records=validate_records(json.loads(args.input.read_text(encoding='utf-8'))) if args.input else None
    if args.reset:
        if (DATA_FOLDER/'posts.json').exists():
            previous=load_data('posts.json')
            if previous:
                from datetime import datetime
                name='posts.backup.'+datetime.now().strftime('%Y%m%d-%H%M%S-%f')+'.json'
                save_data(name,previous)
        save_data('posts.json',[])
    elif not (DATA_FOLDER/'posts.json').exists():
        save_data('posts.json',[])
    if records is not None:
        for i,row in enumerate(records,1):
            print(f'[{i}/{len(records)}] '+handle_post(row),flush=True)
        write_outputs()
        posts=load_data('posts.json')
        review=sum(p.get('status')=='review' for p in posts)
        print(f'Saved data/report.txt and data/side_note.txt; {review} processing failures need review.')
        return 1 if review else 0
    print('ReliefDesk: enter a message, demo, report, or quit.')
    while True:
        try:
            message=input('> ').strip()
            if message.lower() in ('quit','exit'): return 0
            if message.lower()=='demo':
                for case in load_data('cases.json')['cases']: run(case['post'])
            elif message: run(message)
        except EOFError:
            return 0
        except (ValueError,ConnectionError) as error:
            print('Could not complete command:',error)


if __name__=='__main__':
    sys.exit(main())