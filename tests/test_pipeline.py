import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
import main
from llm import utils
from llm.fact_check import check_report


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
        with patch.object(main,'write_section',return_value='Needs: People need water.'), patch.object(main,'redact',side_effect=lambda t:{'redacted_text':t}):
            report=main.write_outputs()
        self.assertIn('40 people need water',report)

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
    def test_duplicate_maps_candidate_position_to_id_despite_kind_difference(self):
        from llm.duplicates import find_duplicate
        with patch('llm.duplicates.ollama.generate',return_value={'response':'{"post":1,"reason":"same bridge"}'}):
            result=find_duplicate('The bridge on Route 2 collapsed.','infrastructure','request',['Route 2'],[{'id':42,'duplicate_of':None,'need_type':'infrastructure','kind':'report','places':['Route 2'],'text':'The bridge on Route 2 is down.'}])
        self.assertEqual(result,{'duplicate_of':42})
    def test_existing_placeholders_and_quantities_are_not_names(self):
        from llm.privacy import should_hide
        for name in ('NAME','forty people','Forty people'):
            self.assertFalse(should_hide(name,'names','[NAME] Forty people need water.',[]))

if __name__ == '__main__':
    unittest.main()
