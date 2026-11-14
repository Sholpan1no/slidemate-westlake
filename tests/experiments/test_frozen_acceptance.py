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

    def test_documented_frozen_cli_and_human_path(self):
        import subprocess
        import sys
        root = Path(__file__).resolve().parents[2]
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp)
            subprocess.run([sys.executable, str(root/'tools/build_frozen_acceptance.py'), str(target)], check=True)
            subprocess.run([sys.executable, str(root/'tools/frozen_preference.py'), 'freeze', str(target/'inputs.json'), str(target/'copied-bundle.json')], check=True)
            self.assertEqual(json.loads((target/'copied-bundle.json').read_text()),json.loads((target/'bundle.json').read_text()))
            for action, name, extra in [('analyze','report.json',[]), ('human','human-report.json',['--assignments',str(target/'human-assignments.json'),'--labels',str(target/'human-labels.json')])]:
                output = target/('cli-'+name)
                subprocess.run([sys.executable,str(root/'tools/frozen_preference.py'),action,str(target/'copied-bundle.json'),str(output),'--records',str(target/'orders.jsonl'),*extra],check=True)
                self.assertEqual(json.loads(output.read_text()),json.loads((target/name).read_text()))
            h=json.loads((target/'human-report.json').read_text())['reports']['baseline']['primary']
            self.assertEqual((h['sampled_n'],h['human_valid_n'],h['human_missing_n'],h['judge_valid_n'],h['shared_n']),(7,6,1,6,6))
            self.assertEqual(h['agreement'],1)

    def test_copied_bundle_blocks_original_data_reads(self):
        import builtins
        import io
        import socket
        source=Path(__file__).parents[1]/'fixtures/frozen_preference'
        expected=json.loads((source/'report.json').read_text())
        with tempfile.TemporaryDirectory() as tmp:
            for name in ('bundle.json','orders.jsonl'):
                shutil.copy(source/name,Path(tmp)/name)
            real_open=io.open
            def guarded(file,*args,**kwargs):
                if isinstance(file,(str,Path)) and str(source.resolve()) in str(Path(file).resolve()):
                    raise AssertionError('original data unavailable')
                return real_open(file,*args,**kwargs)
            with patch.object(Path,'open',guarded),patch.object(builtins,'open',guarded),patch.object(io,'open',guarded),patch.object(socket,'socket',side_effect=AssertionError('network disabled')),patch('slidemate.experiments.frozen_judging.execute',side_effect=AssertionError('providers disabled')):
                with self.assertRaises(AssertionError):(source/'inputs.json').read_text()
                b=json.loads((Path(tmp)/'bundle.json').read_text())
                r=[json.loads(line) for line in (Path(tmp)/'orders.jsonl').read_text().splitlines()]
                self.assertEqual(analyze(b,r),expected)
