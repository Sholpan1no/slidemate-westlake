import json
import tempfile
import unittest
from pathlib import Path

from slidemate.experiments.config import ExperimentConfig, expand


class ConfigTests(unittest.TestCase):
    def test_env_expansion_with_defaults(self):
        self.assertEqual(expand('${A:-x}/${B}', {'B': 'b'}), 'x/b')
        with self.assertRaises(ValueError):
            expand('${MISSING}', {})

    def test_unknown_keys_and_pipelines_are_rejected(self):
        with self.assertRaises(ValueError):
            ExperimentConfig.from_dict({'name': 'x', 'pipeline': 'authoring', 'deks': []})
        with self.assertRaises(ValueError):
            ExperimentConfig.from_dict({'name': 'x', 'pipeline': 'teleport'})
        with self.assertRaises(ValueError):
            ExperimentConfig.from_dict({'name': 'x', 'pipeline': 'authoring', 'conditions': {'c': 'nope'}})
        with self.assertRaises(ValueError):
            ExperimentConfig.from_dict({'name': 'x', 'pipeline': 'authoring', 'params': {'temp': 0}})

    def test_hash_is_stable_and_paths_resolve_relative_to_the_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'exp.json'
            path.write_text(json.dumps({'name': 'x', 'pipeline': 'authoring', 'decks': ['decks/*'], 'seed': 4, 'params': {'temperature': 0}}))
            a = ExperimentConfig.from_file(path, env={})
            b = ExperimentConfig.from_file(path, env={'UNRELATED': '1'})
            self.assertEqual(a.sha(), b.sha())
            self.assertEqual(a.resolve_path('decks/x').resolve(), (Path(tmp) / 'decks/x').resolve())
            relative = ExperimentConfig.from_dict({'name': 'x', 'pipeline': 'authoring', 'output': {'dir': '../out'}, 'cache': {'dir': 'c'}},
                                                  base_dir=str(Path(tmp) / 'configs'))
            self.assertEqual(relative.output_dir('/default'), (Path(tmp) / 'out').resolve())
            self.assertEqual(relative.cache_dir('/default'), (Path(tmp) / 'configs' / 'c').resolve())
            self.assertEqual(a.output_dir('/default'), Path('/default'))
            self.assertEqual(a.generation_params().seed, 4)
            self.assertEqual(a.generation_params().temperature, 0)
            self.assertEqual(a.condition_policies('full')[0].critic_enabled, True)

    def test_pairwise_opponents_reject_legacy_empty_duplicate_and_unknown(self):
        for value in ('notebooklm', [], ['notebooklm', 'notebooklm'], ['typo'], [None]):
            with self.subTest(value=value), self.assertRaises(ValueError):
                ExperimentConfig.from_dict({'name': 'x', 'pipeline': 'judge',
                                            'judging': {'pairwise_opponent': value, 'pairwise_input': 'baseline.jsonl'}})
        config = ExperimentConfig.from_dict({'name': 'x', 'pipeline': 'judge',
                                            'judging': {'pairwise_opponent': ['plain_llm', 'notebooklm'],
                                                        'pairwise_input': 'baseline.jsonl'}})
        self.assertEqual(config.judging['pairwise_opponent'], ['plain_llm', 'notebooklm'])
        with self.assertRaisesRegex(ValueError, 'pairwise_input'):
            ExperimentConfig.from_dict({'name': 'x', 'pipeline': 'judge', 'judging': {'pairwise_opponent': ['notebooklm']}})

    def test_shipped_configs_parse(self):
        folder = Path(__file__).resolve().parents[2] / 'experiments' / 'configs'
        env = {'SLIDEMATE_JUDGE_INPUT': 'results/x', 'SLIDEMATE_PAIRWISE_INPUT': 'results/b'}
        names = []
        for path in sorted(folder.glob('*.json')):
            if path.name.startswith('_'):
                continue
            data = json.loads(path.read_text())
            if path.name == 'bloom_cot_plain_match.json':
                # This is a batching provenance map, not an ExperimentConfig.
                self.assertTrue(data)
                for deck_id, match in data.items():
                    self.assertTrue(deck_id)
                    self.assertTrue(match['source_run'])
                    self.assertGreater(match['batch_size'], 0)
                    self.assertGreaterEqual(match['neutral_batch_retries'], 0)
                    self.assertGreaterEqual(match['parse_retries'], 0)
                    self.assertGreater(match['observed_calls'], 0)
                    self.assertEqual(len(match['observed_seeds']), match['observed_calls'])
                continue
            if data.get('schema') == 'slidemate.authoring-launch.v1':
                from tools.run_authoring_pilot import load_config
                load_config(path)
                continue
            schema = data.get('schema_version', '')
            if schema.startswith('slidemate.pilot.ten.') or schema == 'slidemate.single-lecture.v1':
                from slidemate.core.policy import AuthoringPolicy
                from slidemate.core.prompts import DEFAULT_PROMPTS
                smoke = path.name == 'westlake_smoke_one_lecture.json'
                self.assertEqual(data['budget'], 2 if smoke else (104 if schema == 'slidemate.single-lecture.v1' else 10))
                self.assertEqual(AuthoringPolicy(**data['policy']).max_concepts, 2 if smoke else 10)
                DEFAULT_PROMPTS.with_overrides(data['prompt_files']).verify(('curator', 'questioner', 'critic'))
                continue
            if schema == 'slidemate.lecture-inventory.v1':
                # Shipped configs must validate without private lecture files.
                # Source matching is checked by preflight and synthetic coverage tests.
                self.assertTrue(data['deck_id'])
                self.assertRegex(data['lecture_sha256'], r'^[0-9a-f]{64}$')
                sections = data['sections']
                self.assertTrue(sections)
                self.assertEqual(len({s['id'] for s in sections}), len(sections))
                pages = []
                for section in sections:
                    self.assertTrue(section['pages'])
                    self.assertTrue(section['rationale'])
                    self.assertTrue(section['source_limitations'])
                    for page in section['pages']:
                        self.assertIs(type(page), int)
                        self.assertGreater(page, 0)
                        pages.append(page)
                    for anchor in section.get('anchors', []):
                        self.assertIn(anchor['page'], section['pages'])
                        self.assertTrue(anchor['quote'].strip())
                self.assertEqual(len(pages), len(set(pages)))
                continue
            config = ExperimentConfig.from_file(path, env=env)
            names.append(config.name)
            self.assertEqual(config.name, path.stem)
        for expected in ('assessment_agreement', 'ci_mock', 'authoring_full', 'authoring_ablation', 'judge_calibration'):
            self.assertIn(expected, names)


if __name__ == '__main__':
    unittest.main()
