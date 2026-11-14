import unittest
from slidemate.experiments.frozen_judging import reduce_orders


def row(order, raw, status='ok', attempt=1):
    vote = raw if order=='ab' or raw=='tie' else {'a':'b','b':'a'}.get(raw)
    return dict(order=order, raw_choice=raw, canonical_vote=vote, status=status, attempt=attempt)


class FrozenReductionTest(unittest.TestCase):
    def test_canonical_agreement(self):
        self.assertEqual(reduce_orders([row('ab','a'),row('ba','b')])['preferred'],'a')

    def test_two_tie_sources(self):
        self.assertEqual(reduce_orders([row('ab','tie'),row('ba','tie')])['tie_source'],'explicit')
        self.assertEqual(reduce_orders([row('ab','a'),row('ba','a')])['tie_source'],'order_disagreement')

    def test_failure_not_tie(self):
        self.assertIsNone(reduce_orders([row('ab','a'),row('ba',None,'failed')])['preferred'])
        self.assertIsNone(reduce_orders([row('ab','a')])['preferred'])

    def test_conflict_and_tampering(self):
        with self.assertRaises(ValueError):
            reduce_orders([row('ab','a'),row('ab','b')])
        r=row('ba','a'); r['canonical_vote']='a'
        with self.assertRaises(ValueError):
            reduce_orders([r])

    def test_selective_retry_rejected(self):
        with self.assertRaises(ValueError):
            reduce_orders([row('ab','a'),row('ab','b',attempt=2)])
        with self.assertRaises(ValueError):
            reduce_orders([row('ab','a',attempt=2)])

    def test_retry_resolution(self):
        self.assertEqual(reduce_orders([row('ab',None,'failed'),row('ab','a',attempt=2),row('ba','b')])['preferred'],'a')

class FrozenExecutionTest(unittest.TestCase):
    def test_independent_failure_resume_and_stimuli(self):
        import tempfile
        from pathlib import Path

        from slidemate.experiments.pairing import freeze
        from slidemate.experiments.frozen_judging import execute
        from slidemate.experiments.pairing import digest
        st=dict(lecture_id='L',revision='r',language='en',replicate='1',concept_id='c',goal_id='g',concept='Concept',goal='Goal',context='Checked evidence')
        cs=[]; ms=[]
        for system in ('slidemate','baseline'):
            content=dict(question='Locate error',reference_answer='Step two',kind='diagnosis',stimulus='Worked example')
            cs.append({**{k:st[k] for k in ('lecture_id','revision','language','replicate')},'candidate_id':system,'system':system,'run_id':system,'item_id':system,'generation_id':system,'content':content,'content_hash':digest(content),'provenance':{}})
            ms.append(dict(candidate_id=system,concept_id='c',goal_id='g',mapper='m',reviewer='r',eligible=True,reasons=[]))
        bundle=freeze(dict(version=1,strata=[st]),cs,ms,dict(retention_cap=1,selection_seed=7,systems=['slidemate','baseline']))
        seen=[]
        def call(model,prompt,payload):
            seen.append((model,payload))
            self.assertEqual(payload['a']['stimulus'],'Worked example')
            self.assertEqual(payload['goal'],'Goal')
            if model=='secondary': raise RuntimeError('offline')
            return {'preferred':'tie','rationale':'Equal'}
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'orders.jsonl'
            records=execute(bundle,{'primary':'primary','secondary':'secondary'},path,call)
            self.assertEqual(len(records),6)
            self.assertEqual(reduce_orders([r for r in records if r['judge']=='primary'])['preferred'],'tie')
            self.assertIsNone(reduce_orders([r for r in records if r['judge']=='secondary'])['preferred'])
            execute(bundle,{'primary':'primary','secondary':'secondary'},path,lambda *args:self.fail('resume called provider'))
            with self.assertRaises(ValueError):
                execute(bundle,{'primary':'changed','secondary':'secondary'},path,call)
            import json
            altered=[json.loads(line) for line in path.read_text().splitlines()]
            altered[0]['raw_response']['preferred']='a'
            path.write_text(''.join(json.dumps(r)+'\n' for r in altered))
            with self.assertRaises(ValueError):
                execute(bundle,{'primary':'primary','secondary':'secondary'},path,lambda *args:self.fail('tampered resume called provider'))
