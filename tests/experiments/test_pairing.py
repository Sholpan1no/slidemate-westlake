import copy
import unittest
import hashlib
from pathlib import Path
from slidemate.experiments.pairing import digest, freeze, validate_bundle


class FrozenMatchingTests(unittest.TestCase):
    def inputs(self):
        s = dict(lecture_id='L',revision='r',language='en',replicate='1',concept_id='c',goal_id='g',concept='Concept',goal='Goal',context='Checked evidence')
        candidates, mappings = [], []
        for system, count in [('slidemate',3),('baseline',1)]:
            for n in range(count):
                cid = system+str(n)
                content = dict(kind='diagnosis',question='Locate error',reference_answer='Incorrect but complete',stimulus='Worked example')
                candidates.append({**{k:s[k] for k in ('lecture_id','revision','language','replicate')},'candidate_id':cid,'system':system,'run_id':system,'item_id':cid,'generation_id':system,'content':content,'content_hash':digest(content),'provenance':{'acquisition':'synthetic','acquisition_id':system}})
                mappings.append(dict(candidate_id=cid,concept_id='c',goal_id='g',mapper='m',reviewer='r',eligible=True,reasons=[]))
        return dict(version=1,strata=[s]),candidates,mappings,dict(version=1,judges={'primary':'mock'},prompt_hash=hashlib.sha256((Path(__file__).parents[2]/'src/slidemate/core/prompts/judge-pairwise.v3.txt').read_bytes()).hexdigest(),retry_attempts=2,retention_cap=2,selection_seed=7,systems=['slidemate','baseline','absent'])

    def test_unequal_and_reordered(self):
        i,c,m,p=self.inputs()
        b=freeze(i,c,m,p)
        self.assertEqual(len(b['pairs']),1)
        self.assertEqual(b,freeze(i,list(reversed(c)),list(reversed(m)),p))
        self.assertTrue(validate_bundle(b))
        self.assertTrue(any(r.get('system')=='absent' and r.get('returned')==0 for r in b['coverage']))

    def test_wrong_identity(self):
        for field in ('concept_id','goal_id'):
            i,c,m,p=self.inputs();m[0][field]='wrong'
            with self.assertRaises(ValueError):freeze(i,c,m,p)
        i,c,m,p=self.inputs();c[0]['revision']='wrong'
        with self.assertRaises(ValueError):freeze(i,c,m,p)

    def test_tampering(self):
        for field in ('context','pair_id'):
            b=freeze(*self.inputs());b['pairs'][0][field]='tampered'
            with self.assertRaises(ValueError):validate_bundle(b)
        b=freeze(*self.inputs());b['pairs'][0]['a']['content']['question']='changed'
        with self.assertRaises(ValueError):validate_bundle(b)

    def test_missing_stimulus_and_candidates(self):
        i,c,m,p=self.inputs();c[0]['content'].pop('stimulus');c[0]['content_hash']=digest(c[0]['content'])
        with self.assertRaises(ValueError):freeze(i,c,m,p)
        i,c,m,p=self.inputs();c.pop()
        with self.assertRaises(ValueError):freeze(i,c,m,p)

    def test_no_correctness_filter(self):
        self.assertEqual(len(freeze(*self.inputs())['pairs']),1)

    def test_ledger(self):
        i,c,m,p=self.inputs()
        p['generation_ledger']=[{**{k:i['strata'][0][k] for k in ('lecture_id','revision','language','replicate','concept_id','goal_id')},'system':'baseline','requested_slots':4,'generation_calls':2,'generation_failures':1}]
        b=freeze(i,c,m,p)
        row=next(r for r in b['coverage'] if r['system']=='baseline' and 'returned' in r)
        self.assertEqual((row['requested_slots'],row['generation_calls'],row['generation_failures']),(4,2,1))

    def test_copied_archive_and_identity(self):
        i,c,m,p=self.inputs()
        c[0]['provenance']={'acquisition':'external','acquisition_id':'archive','archive_hash':'same'}
        c[1]['provenance']={'acquisition':'external','acquisition_id':'archive','archive_hash':'same'}
        c[1]['generation_id']='another'
        with self.assertRaises(ValueError):freeze(i,c,m,p)
        i,c,m,p=self.inputs();c[1]['item_id']=c[0]['item_id']
        with self.assertRaises(ValueError):freeze(i,c,m,p)

    def test_mapping_cannot_override_revision(self):
        i,c,m,p=self.inputs();c[0]['revision']='wrong';m[0]['revision']='r'
        with self.assertRaises(ValueError):freeze(i,c,m,p)

    def test_whitespace_not_complete(self):
        i,c,m,p=self.inputs();c[0]['content']['question']='   ';c[0]['content_hash']=digest(c[0]['content'])
        with self.assertRaises(ValueError):freeze(i,c,m,p)

    def test_quality_exclusion_rejected(self):
        i,c,m,p=self.inputs();m[-1].update(eligible=False,reasons=['critic_incorrect'])
        with self.assertRaises(ValueError):freeze(i,c,m,p)

    def test_canonical_diagnose_and_blank_material(self):
        for change in ({'kind':'diagnose','stimulus':''}, {'stimulus':' '}, {'reference_answer':{'answer':' '}}, {'kind':'mcq','options':['yes',' ']}, {'question':123}):
            i,c,m,p=self.inputs();c[-1]['content'].update(change);c[-1]['content_hash']=digest(c[-1]['content'])
            with self.assertRaises(ValueError):freeze(i,c,m,p)

    def test_exclusion_codes_and_unknown_acquisition(self):
        i,c,m,p=self.inputs();c[-1]['provenance']={'acquisition':'unknown'}
        with self.assertRaises(ValueError):freeze(i,c,m,p)
        m[-1].update(eligible=False,reasons=['unknown_acquisition'])
        b=freeze(i,c,m,p)
        self.assertEqual(len(b['pairs']),0)
        self.assertEqual(len(b['candidates']),4)
        i,c,m,p=self.inputs();m[-1].update(eligible=False,reasons=['ambiguous_goal'])
        self.assertEqual(len(freeze(i,c,m,p)['pairs']),0)
        i,c,m,p=self.inputs();m[-1]['reasons']=['ambiguous_goal']
        with self.assertRaises(ValueError):freeze(i,c,m,p)

    def test_frozen_execution_contract(self):
        for key,value in [('version',99),('judges',['primary']),('prompt_hash','wrong'),('retry_attempts',0)]:
            i,c,m,p=self.inputs();p[key]=value
            with self.assertRaises(ValueError):freeze(i,c,m,p)

    def test_ledger_only_failed_system_preserved(self):
        i,c,m,p=self.inputs()
        p['generation_ledger']=[{**{k:i['strata'][0][k] for k in ('lecture_id','revision','language','replicate','concept_id','goal_id')},'system':'failed-system','requested_slots':5,'generation_calls':1,'generation_failures':1}]
        b=freeze(i,c,m,p)
        row=next(r for r in b['coverage'] if r['system']=='failed-system' and 'returned' in r)
        self.assertEqual((row['returned'],row['requested_slots'],row['generation_failures']),(0,5,1))

    def test_generation_controls_declared_not_inferred(self):
        i,c,m,p=self.inputs()
        p['generation_controls']={'slidemate':{'input_hash':'h','requested_slots':5,'repair_attempts':2,'goal_treatment':'mapping_only'}}
        self.assertEqual(freeze(i,c,m,p)['protocol']['generation_controls'],p['generation_controls'])
        p['generation_controls']['slidemate']['requested_slots']=-1
        with self.assertRaises(ValueError):freeze(i,c,m,p)

    def test_native_options_and_inconsistent_controls(self):
        i,c,m,p=self.inputs();c[-1]['content'].update(kind='mcq',options=[{'id':'a','text':'one','correct':False},{'id':'b','text':'two','correct':False}]);c[-1]['content_hash']=digest(c[-1]['content'])
        self.assertEqual(len(freeze(i,c,m,p)['pairs']),1)
        c[-1]['content']['options'][0]['text']=' ';c[-1]['content_hash']=digest(c[-1]['content'])
        with self.assertRaises(ValueError):freeze(i,c,m,p)
        i,c,m,p=self.inputs()
        p['generation_controls']={'slidemate':{'input_hash':'declared','requested_slots':5,'repair_attempts':2,'goal_treatment':'mapping_only'}}
        c[0]['provenance']['input_hash']='different'
        with self.assertRaises(ValueError):freeze(i,c,m,p)
        c[0]['provenance'].pop('input_hash')
        p['generation_ledger']=[{**{k:i['strata'][0][k] for k in ('lecture_id','revision','language','replicate','concept_id','goal_id')},'system':'slidemate','requested_slots':4}]
        with self.assertRaises(ValueError):freeze(i,c,m,p)

    def test_unknown_comparability_and_reused_acquisition(self):
        i,c,m,p=self.inputs();b=freeze(i,c,m,p)
        self.assertEqual(b['generation_comparability']['status'],'unknown')
        self.assertIn('baseline',b['generation_comparability']['missing_controls'])
        self.assertTrue(all(r['requested_slots'] is None for r in b['coverage'] if 'returned' in r))
        c[1]['generation_id']='renamed'
        with self.assertRaises(ValueError):freeze(i,c,m,p)

    def test_prompt_integrity_not_self_certified(self):
        from unittest.mock import patch
        from slidemate.core.errors import PromptIntegrityError
        i,c,m,p=self.inputs();p['prompt_hash']='modified-resource-hash'
        with patch('slidemate.core.prompts.prompt_sha',return_value='modified-resource-hash'):
            with self.assertRaises(PromptIntegrityError):freeze(i,c,m,p)
