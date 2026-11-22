import importlib.util
from pathlib import Path
import unittest

spec=importlib.util.spec_from_file_location('mapping_review',Path(__file__).parents[2]/'tools/review_external_mappings.py')
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)


class MappingReviewTests(unittest.TestCase):
    def setUp(self):
        self.cell={'lecture_id':'lecture','revision':'rev','language':'en','replicate':'rep1','goal_id':'goal','concept_id':'concept'}
        self.c={**self.cell,'candidate_id':'one','system':'external','content':{'question':'Question?','reference_answer':'Answer','kind':'open'},'provenance':{'acquisition':'external','acquisition_id':'one','archive_hash':'hash'}}
        self.c['content_hash']=m.digest(self.c['content'])
        self.d={'candidate_id':'one','content_hash':self.c['content_hash'],'mapping_status':'matched','goal_id':'goal','rationale':'Same learning objective','mapper':'agent'}

    def test_unmapped_records_keep_null_identity(self):
        self.d.update(mapping_status='unmapped_goal',goal_id=None)
        row=m.map_records([self.c],[self.d],{'strata':[self.cell]})[0]
        self.assertIsNone(row['goal_id'])
        self.assertEqual(row['exclusion_reasons'],['unmapped_goal'])

    def test_missing_reference_never_becomes_eligible(self):
        self.c['content']['reference_answer']=None
        self.c['content_hash']=self.d['content_hash']=m.digest(self.c['content'])
        row=m.map_records([self.c],[self.d],{'strata':[self.cell]})[0]
        self.assertFalse(row['structurally_eligible_and_goal_matched'])
        self.assertIn('missing_reference_answer',row['exclusion_reasons'])

    def test_cross_revision_mapping_rejected(self):
        self.c['revision']='other'
        with self.assertRaisesRegex(ValueError,'exact source revision'):
            m.map_records([self.c],[self.d],{'strata':[self.cell]})

    def test_no_candidate_can_be_silently_dropped(self):
        with self.assertRaisesRegex(ValueError,'every candidate'):
            m.map_records([self.c],[],{'strata':[self.cell]})


if __name__=='__main__':unittest.main()
