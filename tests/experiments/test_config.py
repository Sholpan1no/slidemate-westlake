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
            self.assertEqual(a.resolve_path('decks/x'), Path(tmp) / 'decks/x')
            relative = ExperimentConfig.from_dict({'name': 'x', 'pipeline': 'authoring', 'output': {'dir': '../out'}, 'cache': {'dir': 'c'}},
                                                  base_dir=str(Path(tmp) / 'configs'))
            self.assertEqual(relative.output_dir('/default'), (Path(tmp) / 'out').resolve())
            self.assertEqual(relative.cache_dir('/default'), (Path(tmp) / 'configs' / 'c').resolve())
            self.assertEqual(a.output_dir('/default'), Path('/default'))
            self.assertEqual(a.generation_params().seed, 4)
            self.assertEqual(a.generation_params().temperature, 0)
            self.assertEqual(a.condition_policies('full')[0].critic_enabled, True)

    def test_shipped_configs_parse(self):
        folder = Path(__file__).resolve().parents[2] / 'experiments' / 'configs'
        env = {'SLIDEMATE_JUDGE_INPUT': 'results/x'}
        names = []
        for path in sorted(folder.glob('*.json')):
            if path.name.startswith('_'):
                continue
            data = json.loads(path.read_text())
            schema = data.get('schema_version', '')
            if schema.startswith('slidemate.pilot.ten.'):
                from slidemate.core.policy import AuthoringPolicy
                from slidemate.core.prompts import DEFAULT_PROMPTS
                self.assertEqual(data['budget'], 10)
                self.assertEqual(AuthoringPolicy(**data['policy']).max_concepts, 10)
                DEFAULT_PROMPTS.with_overrides(data['prompt_files']).verify(('curator', 'questioner', 'critic'))
                continue
            if schema == 'slidemate.lecture-inventory.v1':
                from slidemate.core.coverage import validate_inventory
                from slidemate.core.ingest import read_deck
                deck = read_deck(folder.parents[1] / 'data/lectures' / data['deck_id'] / 'deck.json')
                validate_inventory(deck, data)
                continue
            config = ExperimentConfig.from_file(path, env=env)
            names.append(config.name)
            self.assertEqual(config.name, path.stem)
        for expected in ('assessment_agreement', 'ci_mock', 'authoring_full', 'authoring_ablation', 'simulate_tutoring'):
            self.assertIn(expected, names)


if __name__ == '__main__':
    unittest.main()
