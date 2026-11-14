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
        bundle = json.loads((p/'bundle.json').read_text())
        records = [json.loads(x) for x in (p/'orders.jsonl').read_text().splitlines()]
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
        bundle=json.loads(p.read_text())
        assignment=dict(assignment_id='h',manifest_hash=bundle['manifest_hash'],pair_id=bundle['pairs'][0]['pair_id'],role='primary',rater_id='r',order='ba')
        fixed={'manifest_hash':bundle['manifest_hash']}
        r=human_preference(bundle,[assignment],[{'assignment_id':'h','raw_choice':'a'}],fixed)
        self.assertEqual(r[0]['canonical_vote'],'b')
        self.assertEqual(human_preference(bundle,[assignment],[],fixed)[0]['status'],'missing')
        with self.assertRaises(ValueError):
            human_preference(bundle,[assignment,{**assignment,'assignment_id':'h2'}],[],fixed)
