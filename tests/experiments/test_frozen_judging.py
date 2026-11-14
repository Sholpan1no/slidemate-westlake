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
            cs.append({**{k:st[k] for k in ('lecture_id','revision','language','replicate')},'candidate_id':system,'system':system,'run_id':system,'item_id':system,'generation_id':system,'content':content,'content_hash':digest(content),'provenance':{'acquisition':'synthetic','acquisition_id':system}})
            ms.append(dict(candidate_id=system,concept_id='c',goal_id='g',mapper='m',reviewer='r',eligible=True,reasons=[]))
        bundle=freeze(dict(version=1,strata=[st]),cs,ms,dict(version=1,retention_cap=1,selection_seed=7,systems=['slidemate','baseline'],judges={'primary':'primary','secondary':'secondary'},prompt_hash=__import__('hashlib').sha256(__import__('slidemate.experiments.frozen_judging',fromlist=['PROMPT']).PROMPT.read_bytes()).hexdigest(),retry_attempts=2))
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
            original = path.read_text()
            altered[0]['display_to_canonical'] = {'a':'b', 'b':'a'}
            path.write_text(''.join(json.dumps(r)+'\n' for r in altered))
            with self.assertRaises(ValueError):
                execute(bundle,{'primary':'primary','secondary':'secondary'},path,lambda *args:self.fail('mapping-tampered resume called provider'))
            path.write_text(original)
            altered=[json.loads(line) for line in path.read_text().splitlines()]
            altered[0]['raw_response']['preferred']='a'
            path.write_text(''.join(json.dumps(r)+'\n' for r in altered))
            with self.assertRaises(ValueError):
                execute(bundle,{'primary':'primary','secondary':'secondary'},path,lambda *args:self.fail('tampered resume called provider'))

    def test_frozen_record_contract_and_missingness(self):
        import copy
        import hashlib
        import tempfile
        from pathlib import Path
        from tests.experiments.test_pairing import FrozenMatchingTests
        from slidemate.experiments.pairing import freeze, digest
        from slidemate.experiments.frozen_judging import execute, validate_record, PROMPT
        i,c,m,p=FrozenMatchingTests().inputs()
        p.update(version=1,judges={'primary':'mock'},prompt_hash=hashlib.sha256(PROMPT.read_bytes()).hexdigest(),retry_attempts=2)
        for candidate in c:
            candidate['provenance']={'acquisition':'synthetic','acquisition_id':candidate['system']}
        bundle=freeze(i,c,m,p)
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'orders.jsonl'
            records=execute(bundle,p['judges'],path,lambda *a:{'preferred':'a','rationale':'ok'})
            self.assertEqual(reduce_orders(records[:1])['status'],'missing')
            keys=('manifest_hash','pair_id','judge','model','order','context_hash','a_hash','b_hash','prompt_hash','request_hash','retry_attempts')
            for field,value in [('model','other'),('prompt_hash','other'),('retry_attempts',3)]:
                r=copy.deepcopy(records[0]);r[field]=value;r['fingerprint']=digest({k:r[k] for k in keys})
                with self.assertRaises(ValueError):validate_record(bundle,r)
            r=copy.deepcopy(records[0]);r['display_to_canonical']={'a':'b','b':'a'}
            with self.assertRaises(ValueError):validate_record(bundle,r)
            with self.assertRaises(ValueError):execute(bundle,{'primary':'changed'},path,lambda *a:self.fail('called'))
            invalid_path=Path(tmp)/'invalid.jsonl'
            bad=execute(bundle,p['judges'],invalid_path,lambda *a:{'rationale':set(['bad'])})
            self.assertEqual(len(bad),4)
            self.assertEqual(reduce_orders(bad)['status'],'invalid')
            for r in bad:self.assertTrue(validate_record(bundle,r))
            failed_path=Path(tmp)/'failed.jsonl'
            def provider_error(*a):raise ValueError('provider transport failure')
            failed=execute(bundle,p['judges'],failed_path,provider_error)
            self.assertEqual(reduce_orders(failed)['status'],'failed')
