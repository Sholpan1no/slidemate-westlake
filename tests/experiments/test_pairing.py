import copy
import unittest
from slidemate.experiments.pairing import digest, freeze, validate_bundle


class FrozenMatchingTests(unittest.TestCase):
    def inputs(self):
        s = dict(lecture_id='L',revision='r',language='en',replicate='1',concept_id='c',goal_id='g',concept='Concept',goal='Goal',context='Checked evidence')
        candidates, mappings = [], []
        for system, count in [('slidemate',3),('baseline',1)]:
            for n in range(count):
                cid = system+str(n)
                content = dict(kind='diagnosis',question='Locate error',reference_answer='Incorrect but complete',stimulus='Worked example')
                candidates.append({**{k:s[k] for k in ('lecture_id','revision','language','replicate')},'candidate_id':cid,'system':system,'run_id':system,'item_id':cid,'generation_id':system,'content':content,'content_hash':digest(content),'provenance':{}})
                mappings.append(dict(candidate_id=cid,concept_id='c',goal_id='g',mapper='m',reviewer='r',eligible=True,reasons=[]))
        return dict(version=1,strata=[s]),candidates,mappings,dict(retention_cap=2,selection_seed=7,systems=['slidemate','baseline','absent'])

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
        c[0]['provenance']={'archive_hash':'same'}
        c[1]['provenance']={'archive_hash':'same'}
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
