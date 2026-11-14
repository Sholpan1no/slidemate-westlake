import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch
from slidemate.experiments.frozen_analysis import analyze


class FrozenAcceptanceTests(unittest.TestCase):
    def test_copied_bundle_reconstructs_without_provider_or_sources(self):
        source=Path(__file__).parents[1]/'fixtures/frozen_preference'
        with tempfile.TemporaryDirectory() as tmp:
            for name in ('bundle.json','orders.jsonl'):
                shutil.copy(source/name,Path(tmp)/name)
            bundle=json.loads((Path(tmp)/'bundle.json').read_text())
            records=[json.loads(x) for x in (Path(tmp)/'orders.jsonl').read_text().splitlines()]
            with patch('slidemate.experiments.frozen_judging.execute',side_effect=AssertionError('providers disabled')):
                result=analyze(bundle,records)
            self.assertEqual(result,json.loads((source/'report.json').read_text()))
            p=result['reports']['baseline']['primary']
            self.assertEqual((p['frozen_n'],p['valid_n'],p['W'],p['L'],p['T']),(7,6,3,1,2))
            self.assertEqual((p['explicit_ties'],p['disagreement_ties']),(1,1))
            self.assertAlmostEqual(p['score'],2/3)
            self.assertEqual(p['decisive_rate'],.75)
            self.assertEqual(result['agreement']['shared_n'],5)
            self.assertEqual(result['agreement']['agreement'],.6)
            self.assertAlmostEqual(result['agreement']['kappa']['kappa'],7/17)

    def test_instructor_objective_evidence_preserved(self):
        from slidemate.experiments.evalset import parse_instructor
        data=parse_instructor({'concepts':[{'id':'c','title':'Title','definition':'Definition','objective':'Explain why','evidence':[{'page':2,'quote':'Checked text'}]}]})
        self.assertEqual(data.concepts[0].objective,'Explain why')
        self.assertEqual(data.concepts[0].evidence[0].quote,'Checked text')
