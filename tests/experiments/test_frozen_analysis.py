import hashlib
import json
import tempfile
from pathlib import Path
from slidemate.experiments.pairing import digest, freeze
from slidemate.experiments.frozen_judging import execute, PROMPT


def saved_fixture(extra=False):
    strata=[]; candidates=[]; mappings=[]
    for n in range(1,8):
        st=dict(lecture_id='A' if n<5 else 'B',revision='r',language='en',replicate='1',concept_id='c'+str(n),goal_id='g'+str(n),concept='Concept',goal='Goal',context='Checked evidence')
        strata.append(st)
        for system in ('slidemate','baseline'):
            cid=system+str(n); content=dict(kind='diagnose',question='Find error',reference_answer='Step two',stimulus='Worked example')
            candidates.append({**{k:st[k] for k in ('lecture_id','revision','language','replicate')},'candidate_id':cid,'system':system,'run_id':system,'item_id':cid,'generation_id':system+st['lecture_id'],'content':content,'content_hash':digest(content),'provenance':{'acquisition':'synthetic','acquisition_id':system+st['lecture_id']}})
            mappings.append(dict(candidate_id=cid,concept_id=st['concept_id'],goal_id=st['goal_id'],mapper='m',reviewer='r',eligible=True,reasons=[]))
    protocol=dict(version=1,judges={'primary':'primary','secondary':'secondary'},prompt_hash=hashlib.sha256(PROMPT.read_bytes()).hexdigest(),retry_attempts=2,retention_cap=1,selection_seed=7,systems=['slidemate','baseline']+(['empty'] if extra else []),bootstrap_seed=20261114,bootstrap_replicates=10000)
    bundle=freeze(dict(version=1,strata=strata),candidates,mappings,protocol)
    calls={}
    def call(model,prompt,payload):
        n=int(payload['concept_id'][1:]); key=(model,n); count=calls.get(key,0); calls[key]=count+1
        if model=='primary' and n==7 or model=='secondary' and n==3: raise RuntimeError('offline')
        order='ab' if count==0 else 'ba'
        canonical={1:'a',2:'a',3:'a',4:'tie',5:'b',6:('a' if order=='ab' else 'b')}[n] if model=='primary' else {1:'a',2:'b',4:'tie',5:'b',6:'a',7:'a'}[n]
        raw=canonical if order=='ab' or canonical=='tie' else {'a':'b','b':'a'}[canonical]
        return dict(preferred=raw,rationale='Synthetic')
    with tempfile.TemporaryDirectory() as directory:
        records=execute(bundle,protocol['judges'],Path(directory)/'orders.jsonl',call)
    return bundle,records

import unittest
from slidemate.experiments.frozen_analysis import summarize_pairs, judge_agreement

class FrozenAnalysisTests(unittest.TestCase):
    def test_manual_fixture_and_pooled_weighting(self):
        votes = ['a','a','a','tie','b','tie',None]
        pairs = [{'pair_id':str(i),'lecture_id':'A' if i<4 else 'B'} for i in range(7)]
        labels = {str(i):{'preferred':v,'tie_source':'explicit' if i==3 else 'order_disagreement' if i==5 else None,'status':'invalid' if i==6 else 'ok'} for i,v in enumerate(votes)}
        r = summarize_pairs(pairs,labels,{'bootstrap_replicates':10000})
        self.assertEqual((r['frozen_n'],r['valid_n'],r['W'],r['L'],r['T']),(7,6,3,1,2))
        self.assertEqual(r['score'],2/3)
        self.assertEqual(r['decisive_rate'],3/4)
        self.assertEqual((r['explicit_ties'],r['disagreement_ties']),(1,1))
        self.assertEqual(r, summarize_pairs(list(reversed(pairs)),labels,{'bootstrap_replicates':10000}))
        self.assertEqual(r['ci95'],[.25,.875])

    def test_empty_and_single_cluster(self):
        r = summarize_pairs([],{}, {})
        self.assertIsNone(r['score'])
        self.assertIsNone(r['decisive_rate'])
        self.assertIsNone(r['ci95'])
        r = summarize_pairs([{'pair_id':'p','lecture_id':'A'}],{'p':{'preferred':'tie','tie_source':'explicit'}},{})
        self.assertEqual(r['score'],.5)
        self.assertIsNone(r['decisive_rate'])
        self.assertIsNone(r['ci95'])

    def test_shared_denominators(self):
        a=['a','a','a','tie','b','tie',None]
        b=['a','b',None,'tie','b','a','a']
        result = judge_agreement({'labels':{'primary':{str(i):{'preferred':v} for i,v in enumerate(a)},'secondary':{str(i):{'preferred':v} for i,v in enumerate(b)}}},'primary','secondary')
        self.assertEqual(result['shared_n'],5)
        self.assertEqual(result['agreement'],.6)
        self.assertEqual(result['primary_n'],6)
        self.assertEqual(result['secondary_n'],6)
        self.assertAlmostEqual(result['kappa']['kappa'],7/17)

    def test_reconstruction_and_tampering(self):
        import json
        import copy
        from pathlib import Path
        from slidemate.experiments.frozen_analysis import analyze
        p = Path(__file__).parents[1]/'fixtures'/'frozen_preference'
        bundle, records = saved_fixture()
        r = analyze(bundle,records)
        self.assertEqual(r['reports']['baseline']['primary']['score'],2/3)
        self.assertAlmostEqual(r['agreement']['kappa']['kappa'],7/17)
        changed = copy.deepcopy(records)
        changed[0]['context_hash'] = 'tamper'
        with self.assertRaises(ValueError):
            analyze(bundle,changed)

    def test_human_order_and_independence(self):
        import json
        from pathlib import Path
        from slidemate.experiments.frozen_analysis import human_preference
        p = Path(__file__).parents[1]/'fixtures'/'frozen_preference'/'bundle.json'
        bundle, records = saved_fixture()
        assignment=dict(assignment_id='h',manifest_hash=bundle['manifest_hash'],pair_id=bundle['pairs'][0]['pair_id'],role='primary',rater_id='r',order='ba')
        from slidemate.experiments.frozen_analysis import analyze
        fixed=analyze(bundle,records)
        r=human_preference(bundle,[assignment],[{'assignment_id':'h','raw_choice':'a'}],fixed)
        self.assertEqual(r[0]['canonical_vote'],'b')
        self.assertEqual(human_preference(bundle,[assignment],[],fixed)[0]['status'],'missing')
        with self.assertRaises(ValueError):
            human_preference(bundle,[assignment,{**assignment,'assignment_id':'h2'}],[],fixed)

    def test_missing_populations_and_orders(self):
        from slidemate.experiments.frozen_analysis import analyze
        b,rs=saved_fixture(extra=True)
        r=analyze(b,[])
        self.assertEqual(set(r['reports']),{'baseline','empty'})
        self.assertEqual(set(r['reports']['empty']),{'primary','secondary'})
        self.assertEqual(r['reports']['empty']['primary']['valid_n'],0)
        self.assertIsNone(r['reports']['empty']['primary']['score'])
        self.assertEqual(r['reports']['baseline']['secondary']['failures'],{'missing':7})
        pid=next(x['pair_id'] for x in rs if x['judge']=='primary' and x['status']=='ok')
        rs=[x for x in rs if not(x['pair_id']==pid and x['judge']=='primary' and x['order']=='ba')]
        self.assertEqual(analyze(b,rs)['labels']['primary'][pid]['status'],'missing')

    def test_frozen_execution_tamper(self):
        from slidemate.experiments.frozen_analysis import analyze
        import copy
        b,rs=saved_fixture()
        keys=('manifest_hash','pair_id','judge','model','order','context_hash','a_hash','b_hash','prompt_hash','request_hash','retry_attempts')
        for field,value in [('model','unapproved'),('prompt_hash','not-a-hash'),('retry_attempts',99)]:
            altered=copy.deepcopy(rs)
            for row in altered:
                row[field]=value;row['fingerprint']=digest({k:row[k] for k in keys})
            with self.assertRaises(ValueError):analyze(b,altered)

    def test_fixed_human_agreement_and_no_substitution(self):
        from slidemate.experiments.frozen_analysis import analyze,human_agreement,human_preference
        import copy
        b,rs=saved_fixture();fixed=analyze(b,rs)
        pid=next(p for p,r in fixed['labels']['primary'].items() if r['preferred']=='a')
        assignment=dict(assignment_id='h',pair_id=pid,manifest_hash=b['manifest_hash'],role='primary',rater_id='r',order='ba')
        overlap={**assignment,'assignment_id':'o','role':'overlap','rater_id':'other'}
        labels=[dict(assignment_id='o',raw_choice='b')]
        r=human_agreement(b,[assignment,overlap],labels,fixed)['reports']['baseline']['primary']
        self.assertEqual((r['sampled_n'],r['human_missing_n'],r['shared_n']),(1,1,0))
        labels.append(dict(assignment_id='h',raw_choice='b'))
        r=human_agreement(b,[assignment,overlap],labels,fixed)['reports']['baseline']['primary']
        self.assertEqual((r['shared_n'],r['agreement']),(1,1))
        with self.assertRaises(ValueError):human_preference(b,[assignment],[],{'manifest_hash':b['manifest_hash']})
        bad=copy.deepcopy(fixed);bad['labels']['primary'][pid]['preferred']='b'
        with self.assertRaises(ValueError):human_preference(b,[assignment],[],bad)
        with self.assertRaises(ValueError):human_preference(b,[assignment],[dict(assignment_id='h',raw_choice='b',canonical_vote='b')],fixed)

    def test_per_opponent_agreement(self):
        from slidemate.experiments.frozen_analysis import analyze
        b,rs=saved_fixture(extra=True);r=analyze(b,rs)
        self.assertEqual(r['agreement_by_opponent']['baseline']['shared_n'],5)
        self.assertEqual(r['agreement_by_opponent']['empty']['shared_n'],0)
        self.assertIsNone(r['agreement_by_opponent']['empty']['agreement'])

    def test_zero_pair_population_and_entirely_missing_secondary(self):
        from slidemate.experiments.frozen_analysis import analyze
        b,rs=saved_fixture(extra=True)
        zero=freeze(b['inventory'],[],[],b['protocol'])
        r=analyze(zero,[])
        self.assertEqual(r['reports']['baseline']['primary']['frozen_n'],0)
        self.assertIsNone(r['reports']['baseline']['secondary']['score'])
        self.assertIsNone(r['agreement_by_opponent']['empty']['kappa'])
        r=analyze(b,[x for x in rs if x['judge']=='primary'])
        self.assertEqual(r['reports']['baseline']['secondary']['failures'],{'missing':7})
        self.assertEqual(r['agreement_by_opponent']['baseline']['shared_n'],0)

    def test_human_secondary_failure_does_not_drop_primary(self):
        from slidemate.experiments.frozen_analysis import analyze,human_agreement
        b,rs=saved_fixture(); fixed=analyze(b,rs)
        pid=next(pid for pid,out in fixed['labels']['primary'].items()
                 if out['preferred']=='a' and fixed['labels']['secondary'][pid]['preferred'] is None)
        a=dict(assignment_id='h',pair_id=pid,manifest_hash=b['manifest_hash'],role='primary',rater_id='r',order='ab')
        report=human_agreement(b,[a],[dict(assignment_id='h',raw_choice='a')],fixed)['reports']['baseline']
        self.assertEqual(report['primary']['shared_n'],1)
        self.assertEqual(report['secondary']['shared_n'],0)
        self.assertEqual(report['primary']['agreement'],1)

    def test_systems_inferred_and_unknown_controls_visible(self):
        from slidemate.experiments.frozen_analysis import analyze
        b,_=saved_fixture();protocol=dict(b['protocol']);protocol.pop('systems')
        b=freeze(b['inventory'],b['candidates'],b['mappings'],protocol)
        result=analyze(b,[])
        self.assertIn('baseline',result['reports'])
        self.assertEqual(result['generation_comparability']['status'],'unknown')
        self.assertEqual(result['generation_comparability'],b['generation_comparability'])
