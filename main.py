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
from llm.triage import OFFER_WORDS, assess_message
from llm.utils import load_data, save_data, split_sentences, DATA_FOLDER

UNKNOWN_AREA = 'PLACE NOT GIVEN'
DRAFT = 'DRAFT situation report, for coordinator review. Not sent to anyone.'
REPORT_PATTERNS = {
    'needs': re.compile(r'\b(?:need|needs|needed|without|lack|trapped|missing|no clean|no safe|send|help)\b', re.I),
    'damage': re.compile(r'\b(?:collapsed|flooded|damaged|destroyed|broke|broken|down|lost power|no power|'
                         r'blocked|closed|buried|fell|fallen|landslides?|leak|out of power)\b', re.I),
    'offers': OFFER_WORDS,
}
RESOURCE_WORDS = re.compile(r'\b(?:water|food|blankets?|shelter|insulin|medicine|oxygen|fuel|beds?|meals?|rides?)\b', re.I)
DRINKING_WATER = re.compile(r'\b(?:(?:clean|safe|drinking|potable) +)+water\b', re.I)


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


def resource_phrase(text):
    words = re.findall(r'[^\W_]+', DRINKING_WATER.sub('water', text.casefold()))
    return ' '.join(word.removesuffix('s') if len(word) > 3 else word for word in words)


def states_offer(text, kind=None):
    return bool(OFFER_WORDS.search(text)) or (kind == 'offer' and not REPORT_PATTERNS['needs'].search(text))


def supplement_report(statements, group):
    """Preserve source wording for missing quantities, supplies, and unreported offers."""
    for post in group:
        sentences = [sentence for sentence in split_sentences(post['text'])
                     if not re.search(r'\b(?:call me|contact me|my name|email me)\b', sentence, re.I)]
        for category, pattern in REPORT_PATTERNS.items():
            for sentence in sentences:
                is_offer = states_offer(sentence, post.get('kind') if len(sentences) == 1 else None)
                if category == 'offers':
                    if not is_offer:
                        continue
                elif not pattern.search(sentence) or (category == 'needs' and is_offer and post.get('kind') != 'request'):
                    continue

                quote = sentence
                if category == 'damage':
                    _, _, cause = sentence.partition(' because ')
                    if pattern.search(cause):
                        quote = cause[0].upper() + cause[1:]
                published = ' '.join(statements[category])
                missing_numbers = set(re.findall(r'\b\d+\b', quote)) - set(re.findall(r'\b\d+\b', published))
                resources = []
                if category != 'damage':
                    resources = RESOURCE_WORDS.findall(quote)
                    resources.extend(need for need in post.get('needs', [])
                                     if isinstance(need, str) and need.casefold() in quote.casefold())
                normalized_published = f' {resource_phrase(published)} '
                missing_resources = any(
                    f' {resource_phrase(term)} ' not in normalized_published
                    for term in resources if resource_phrase(term)
                )
                if not published or missing_numbers or missing_resources:
                    statements[category].append(quote)

    if not any(statements.values()):
        statements['report'] = [group[0]['text']]


def build_report():
    posts=load_data('posts.json')
    lines=[DRAFT]
    for area, groups in group_by_area(posts).items():
        lines.extend(['',area])
        for group in groups:
            evidence = [{'id': post['id'], 'text': post['text']} for post in group]
            try:
                section = write_section(area, [post['text'] for post in evidence])
            except ValueError:
                section = ''
            statements = {category: [] for category in REPORT_PATTERNS}
            offer_sources = {post['id'] for post in group if states_offer(post['text'], post.get('kind'))}
            for raw in re.split(r'\n|(?=\b(?:Needs|Damage|Offers):)', section, flags=re.I):
                category, sep, body = raw.strip().lstrip('- ').partition(':')
                category = category.strip().lower()
                if not sep or category not in statements or not body.strip():
                    continue
                try:
                    checked = check_report(body.strip(), evidence)
                except ValueError:
                    continue
                for claim in checked['claims']:
                    if claim['status'] != 'supported':
                        continue
                    if category == 'offers' and not (states_offer(claim['claim']) or offer_sources.intersection(claim['post_ids'])):
                        continue
                    statements[category].append(claim['claim'])

            supplement_report(statements, group)
            ids = ', '.join(f"#{post['id']}" for post in group)
            noun = 'message' if len(group) == 1 else 'messages'
            for category, claims in statements.items():
                if claims:
                    safe = redact(' '.join(dict.fromkeys(claims)))['redacted_text']
                    lines.append(f"{category.title()}: {safe} ({len(group)} {noun}: {ids})")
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
