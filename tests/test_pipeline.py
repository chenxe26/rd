import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
import main
from llm import utils
from llm.duplicates import find_duplicate
from llm.fact_check import check_report
from llm.report_writer import write_section


class PipelineTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.folder=Path(self.temp.name)
        self.patches=[patch.object(main,'DATA_FOLDER',self.folder),patch.object(utils,'DATA_FOLDER',self.folder)]
        for p in self.patches:p.start()
        utils.save_data('posts.json',[])
    def tearDown(self):
        for p in self.patches:p.stop()
        self.temp.cleanup()
    def test_invalid_input_rejected_before_processing(self):
        with self.assertRaises(ValueError): main.validate_records([{'message':'hello'}])
        with self.assertRaises(ValueError): main.validate_records([{'time':'','sender':'','message':'hi','location':{'latitude':999,'longitude':0,'accuracy_m':1}}])
    def test_failed_message_still_preserves_metadata_without_raw_text(self):
        row={'time':'2027-01-12 08:00','sender':'private-sender','location':None,'message':'Private person needs water.'}
        with patch.object(main,'redact',side_effect=ValueError('bad model')):
            main.handle_post(row)
        post=utils.load_data('posts.json')[0]
        self.assertEqual(post['sender'],row['sender'])
        self.assertEqual(post['status'],'review')
        self.assertNotIn('Private person',json.dumps(post))
    def test_empty_and_noise_not_lost(self):
        for message in ('','🎉'):
            main.handle_post(message)
        self.assertEqual([p['status'] for p in utils.load_data('posts.json')],['unusual','unusual'])
    def test_report_counts_all_repeats_and_keeps_singleton(self):
        posts=[{'id':i,'text':'People need water.','places':['Walmart'],'status':'regular','duplicate_of':None if i==1 else 1} for i in range(1,21)]
        posts.append({'id':21,'text':'One adult needs insulin.','places':['Walmart'],'status':'regular','duplicate_of':None})
        utils.save_data('posts.json',posts)
        def writer(area,texts):return 'Needs: '+texts[0]
        def checker(body,evidence):return {'claims':[{'claim':body,'status':'supported','post_ids':[evidence[0]['id']]}]}
        with patch.object(main,'write_section',side_effect=writer),patch.object(main,'check_report',side_effect=checker),patch.object(main,'redact',side_effect=lambda t:{'redacted_text':t}):
            report=main.write_outputs()
        self.assertIn('(20 messages:',report)
        self.assertIn('(1 message: #21)',report)
        self.assertEqual(report.count('People need water.'),1)
        self.assertEqual((self.folder/'report.txt').read_text(),report)
    def test_missing_summary_keeps_singleton_source_damage(self):
        utils.save_data('posts.json',[{'id':1,'status':'regular','text':'The storm broke the roof of Pine Clinic.','places':['Pine Clinic'],'duplicate_of':None}])
        with patch.object(main,'write_section',return_value=''), patch.object(main,'redact',side_effect=lambda t:{'redacted_text':t}):
            report=main.write_outputs()
        self.assertIn('Damage: The storm broke the roof of Pine Clinic.',report)
        self.assertIn('(1 message: #1)',report)

    def test_summary_cannot_drop_source_headcount(self):
        utils.save_data('posts.json',[{'id':1,'status':'regular','text':'40 people need water at Walmart.','places':['Walmart'],'duplicate_of':None}])
        checked = {'claims': [{'claim': 'People need water.', 'status': 'supported', 'post_ids': [1]}]}
        with patch.object(main,'write_section',return_value='Needs: People need water.'), patch.object(main,'check_report',return_value=checked), patch.object(main,'redact',side_effect=lambda t:{'redacted_text':t}):
            report=main.write_outputs()
        self.assertIn('40 people need water',report)

    def test_report_uses_every_message_and_preserves_omitted_resources(self):
        texts = ['12 families at Pine School need water.', 'The same families need food.',
                 'Please send 20 blankets for those families.']
        offer = 'Free rides for evacuees at Birch Library.'
        posts = [{'id': i, 'text': message, 'places': ['Pine School'], 'duplicate_of': 1 if i > 1 else None}
                 for i, message in enumerate(texts, 1)]
        posts[1]['kind'] = 'offer'  # A wrong extraction label must not turn a request into an offer.
        posts.append({'id': 4, 'text': offer, 'places': ['Birch Library'], 'kind': 'offer'})
        utils.save_data('posts.json', posts)
        section = f'Needs: {texts[0]}\nOffers: {texts[1]}'
        checked = [{'claims': [{'claim': text, 'status': 'supported', 'post_ids': [i]}]}
                   for i, text in enumerate(texts[:2], 1)]
        with patch.object(main, 'write_section', side_effect=[section, '']) as writer, \
             patch.object(main, 'check_report', side_effect=checked), \
             patch.object(main, 'redact', side_effect=lambda text: {'redacted_text': text}):
            report = main.build_report()
        writer.assert_any_call('PINE SCHOOL', texts)
        self.assertEqual(report.count('Needs:'), 1)
        self.assertIn('12 families', report)
        self.assertIn('food', report)
        self.assertIn('20 blankets', report)
        self.assertIn('(3 messages: #1, #2, #3)', report)
        self.assertEqual(report.count('Offers:'), 1)
        self.assertIn(f'Offers: {offer} (1 message: #4)', report)

    def test_unbelievable_only_in_side_note(self):
        utils.save_data('posts.json',[{'id':1,'status':'unbelievable','text':'A fantastical claim.','reason':'Needs review.','sender':'SECRET'}])
        with patch.object(main,'redact',side_effect=lambda t:{'redacted_text':t}):
            report=main.write_outputs()
        self.assertNotIn('fantastical',report)
        note=(self.folder/'side_note.txt').read_text()
        self.assertIn('fantastical',note)
        self.assertNotIn('SECRET',note)
    def test_partial_exact_match_does_not_skip_other_evidence(self):
        with patch('llm.fact_check.ollama.generate',return_value=SimpleNamespace(response='{"post_ids":[2]}')):
            result=check_report('Water is needed.',[{'id':1,'text':'Water is needed.'},{'id':2,'text':'We need drinking water.'}])
        self.assertEqual(result['claims'][0]['post_ids'],[1,2])


class RoutingTests(unittest.TestCase):
    def test_normal_need_not_discarded_on_bad_triage_label(self):
        from llm.triage import assess_message
        with patch('llm.triage.ollama.generate',return_value=SimpleNamespace(response='{"status":"unusual"}')):
            self.assertEqual(assess_message('People need water.')['status'],'regular')
    def test_duplicate_uses_real_id_despite_different_labels(self):
        earlier = {'id': 42, 'duplicate_of': None, 'need_type': 'infrastructure', 'kind': 'report',
                   'places': ['Elm Pass'], 'text': 'The bridge at Elm Pass is down.'}
        with patch('llm.duplicates.ollama.generate',return_value=SimpleNamespace(response='{"duplicate_of":42,"reason":"same bridge"}')) as model:
            result=find_duplicate('[NAME] reports the bridge at Elm Pass collapsed.','other','request',[],[earlier])
        self.assertEqual(result,{'duplicate_of':42})
        self.assertNotIn('[NAME]', model.call_args.kwargs['prompt'].split('<query>', 1)[1])
        choices = model.call_args.kwargs['format']['properties']['duplicate_of']['anyOf']
        self.assertEqual(choices, [{'type': 'integer', 'enum': [42]}, {'type': 'null'}])

    def test_shared_lake_word_cannot_create_candidate(self):
        earlier = {'id': 42, 'places': ['Willow Lake'], 'text': 'A patient at Willow Lake needs oxygen.'}
        cases = [('A patient at Juniper Lake needs oxygen.', ['Juniper Lake']),
                 ('A patient at Juniper Lake needs oxygen.', []),
                 ('A patient at Little Willow Lake needs oxygen.', ['Little Willow Lake']),
                 ('A patient by the lake needs oxygen.', ['the lake'])]
        with patch('llm.duplicates.ollama.generate') as model:
            for message, places in cases:
                with self.subTest(message=message, places=places):
                    self.assertEqual(find_duplicate(message, 'medical', 'request', places, [earlier]),
                                     {'duplicate_of': None})
            model.assert_not_called()

    def test_translated_place_types_match_without_merging_different_names(self):
        cases = [
            ('The Route 2 bridge collapsed.', ['Route 2'],
             'The Ruta 2 bridge collapsed.', ['Ruta 2'], 'ruta', 'route 2'),
            ('Families at Pine School need shelter.', ['Pine School'],
             'Families at Pine Escuela need shelter.', ['Pine Escuela'], 'escuela', 'pine school'),
        ]
        decision = SimpleNamespace(response='{"duplicate_of":42,"reason":"same place and incident"}')
        for old_text, old_places, new_text, new_places, alias, canonical in cases:
            earlier = {'id': 42, 'places': old_places, 'text': old_text}
            with self.subTest(new_places=new_places), \
                 patch('llm.duplicates.ollama.generate', return_value=decision) as model:
                self.assertEqual(find_duplicate(new_text, 'other', 'report', new_places, [earlier]),
                                 {'duplicate_of': 42})
                model.assert_called_once()
                prompt = model.call_args.kwargs['prompt'].casefold()
                self.assertNotIn(alias, prompt.split('<query>', 1)[1])
                self.assertIn(canonical, prompt.split('<query>', 1)[1])

        cedar = {'id': 43, 'places': ['Cedar School'],
                 'text': 'Families at Cedar School need shelter.'}
        with patch('llm.duplicates.ollama.generate') as model:
            self.assertEqual(
                find_duplicate('Families at Pine Escuela need shelter.',
                               'shelter', 'request', ['Pine Escuela'], [cedar]),
                {'duplicate_of': None},
            )
            model.assert_not_called()

    def test_duplicate_prompt_accounts_for_translation_drift(self):
        earlier = {'id': 42, 'places': ['Route 2 at Riverside'],
                   'text': 'The Route 2 bridge at Riverside collapsed after the storm.'}
        translated = 'The bridge over River on Route 2 collapsed after the typhoon.'
        decision = SimpleNamespace(response='{"duplicate_of":42,"reason":"translation drift"}')
        with patch('llm.duplicates.ollama.generate', return_value=decision) as model:
            self.assertEqual(
                find_duplicate(translated, 'infrastructure', 'report', ['River', 'Route 2'], [earlier]),
                {'duplicate_of': 42},
            )
        prompt = model.call_args.kwargs['prompt']
        self.assertIn('generic weather or place words', prompt)
        self.assertIn('same uniquely numbered infrastructure', prompt)

    def test_same_affected_group_can_add_a_different_supply_quantity(self):
        posts = [{'id': 1, 'places': ['Pine School'], 'text': '12 displaced families at Pine School need water.'},
                 {'id': 2, 'places': ['Pine School'], 'text': '12 students at Pine School need a ride.'}]
        update = 'The same twelve displaced families at Pine School also need 20 blankets.'
        with patch('llm.duplicates.ollama.generate') as model:
            result = find_duplicate(update, 'shelter', 'request', ['Pine School'], posts)
        self.assertEqual(result, {'duplicate_of': 1})
        model.assert_not_called()

    def test_same_group_offer_still_gets_semantic_check(self):
        earlier = {'id': 1, 'places': ['Pine School'], 'text': '12 displaced families at Pine School need water.'}
        offer = 'I can bring water for the same 12 displaced families at Pine School.'
        decision = SimpleNamespace(response='{"duplicate_of":null}')
        with patch('llm.duplicates.ollama.generate', return_value=decision) as model:
            result = find_duplicate(offer, 'water', 'offer', ['Pine School'], [earlier])
        self.assertEqual(result, {'duplicate_of': None})
        model.assert_called_once()

    def test_offer_survives_unusual_classification(self):
        from llm.triage import assess_message
        with patch('llm.triage.ollama.generate', return_value=SimpleNamespace(response='{"status":"unusual"}')) as model:
            self.assertEqual(assess_message('Free rides for evacuees at Birch Library.')['status'], 'regular')
        self.assertIn('Free hot meals', model.call_args.kwargs['prompt'])

    def test_ordinary_aid_requires_confirmation_before_extraordinary_routing(self):
        from llm.triage import assess_message
        for confirmed in (False, True):
            responses = [SimpleNamespace(response='{"status":"unbelievable"}'),
                         SimpleNamespace(response=json.dumps({'extraordinary': confirmed}))]
            with self.subTest(confirmed=confirmed), patch('llm.triage.ollama.generate', side_effect=responses):
                status = assess_message('Please send drinking water.')['status']
            self.assertEqual(status, 'unbelievable' if confirmed else 'regular')

    def test_report_writer_uses_chat_for_all_messages(self):
        messages = ['We need food here.', 'The same families also need blankets.']
        response = {'message': {'content': json.dumps({'section': 'Needs: The families need food.'})}}
        with patch('llm.report_writer.ollama.chat', return_value=response) as chat:
            self.assertEqual(write_section('PINE SCHOOL', messages), 'Needs: The families need food.')
        query = chat.call_args.kwargs['messages'][0]['content'].split('<query>', 1)[1]
        for message in messages:
            self.assertIn(message, query)

    def test_existing_placeholders_and_quantities_are_not_names(self):
        from llm.privacy import should_hide
        for name in ('NAME','forty people','Forty people'):
            self.assertFalse(should_hide(name,'names','[NAME] Forty people need water.',[]))

    def test_facility_name_survives_false_person_name_detection(self):
        from llm.privacy import redact
        response = SimpleNamespace(response='{"names":["Lincoln"],"phones":[],"emails":[],"places":[]}')
        with patch('llm.privacy.ollama.generate', return_value=response):
            result = redact('À Lincoln School, 12 familles ont besoin d’un abri. Contact: Lincoln.')
        self.assertEqual(result['redacted_text'],
                         'À Lincoln School, 12 familles ont besoin d’un abri. Contact: [NAME].')

    def test_unfinished_translation_is_retried(self):
        from llm.language import process_post
        complete = 'We are 12 families at Pine School and need drinking water.'
        responses = [SimpleNamespace(response=json.dumps({'language': 'Spanish', 'english': text}))
                     for text in ('We are 12 families at Pine School and', complete)]
        with patch('llm.language.ollama.generate', side_effect=responses) as model:
            result = process_post('En Pine School somos 12 familias y necesitamos agua potable.')
        self.assertEqual(result['english'], complete)
        self.assertEqual(model.call_count, 2)

if __name__ == '__main__':
    unittest.main()
