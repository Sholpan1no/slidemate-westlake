import importlib.util
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[2]
spec=importlib.util.spec_from_file_location('repeat_comparison',ROOT/'tools/compare_pilot_repeats.py')
module=importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class RepeatComparisonTests(unittest.TestCase):
    def test_all_slots_including_failures_are_described_without_quality_scores(self):
        with tempfile.TemporaryDirectory() as directory:
            paths=[]
            for index in range(3):
                path=Path(directory)/str(index)
                path.mkdir()
                paths.append(path)
                data={'manifest.json':{key:'fixed' for key in ('config_sha256','deck_sha256','prompt_hashes','code_hashes','inventory_sha256')},
                      'allocation.json':{'units':[{'slots':['q01','q02']}]},
                      'items.json':[{'status':'ok','rounds':index,'task':{'question':f'Variation {index}'}},{'status':'error','rounds':0,'task':None}]}
                data['catalog.json'] = {'concepts': []}
                data['manifest.json']['catalog_sha256'] = hashlib.sha256(json.dumps(data['catalog.json']).encode()).hexdigest()
                for name,value in data.items():
                    (path/name).write_text(json.dumps(value))
            report=module.compare(paths)
            self.assertEqual(len(report['slots']),2)
            self.assertEqual(report['slots'][0]['distinct_content']['question'],3)
            self.assertEqual(report['slots'][1]['statuses'],['error']*3)
            manifest=json.loads((paths[1]/'manifest.json').read_text())
            manifest['deck_sha256']='changed'
            (paths[1]/'manifest.json').write_text(json.dumps(manifest))
            with self.assertRaisesRegex(ValueError,'deck_sha256'):
                module.compare(paths)
