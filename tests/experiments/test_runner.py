import json
import tempfile
import unittest
from pathlib import Path

try:
    from core.support import CRITIC_PASS, CURATOR_OK, ScriptedProvider, assessment, questioner_script, request_data
except ImportError:  # unittest discovery from the repository root
    from tests.core.support import CRITIC_PASS, CURATOR_OK, ScriptedProvider, assessment, questioner_script, request_data
from slidemate.core.ingest import read_jsonl
from slidemate.experiments.config import ExperimentConfig
from slidemate.experiments.runner import Run, merge, plan_units, shard_units, synthetic_agreement_records

try:
    from experiments.test_judge_sanity import good_judge
except ImportError:
    from tests.experiments.test_judge_sanity import good_judge

FIXTURES = Path(__file__).resolve().parents[1] / 'fixtures' / 'decks'


def config(**overrides):
    base = {'name': 'unit', 'pipeline': 'authoring', 'decks': [str(FIXTURES / 'demo')], 'repeats': 2, 'seed': 5,
            'provider': {'kind': 'mock'}, 'params': {'temperature': 0.0, 'json_mode': True},
            'conditions': {'full': {}, 'no_critic': 'no_critic'}, 'cache': {'enabled': False}}
    base.update(overrides)
    return ExperimentConfig.from_dict(base, env={}, base_dir=str(FIXTURES))


def authoring_script():
    return {'curator': CURATOR_OK, 'questioner': questioner_script, 'critic': CRITIC_PASS}


def student_script(request):
    data = request_data(request)
    if data['mode'] == 'test':
        learned = any(t.get('kind') in ('explanation', 'reference', 'hint') for t in data['session'])
        return {'answer': 'The perpendicular part goes to zero.' if learned else 'Both eigenvalues are -1.'}
    attempts = sum(1 for t in data['session'] if t.get('role') == 'student')
    return {'answer': f'The perpendicular direction flips, so -1 (attempt {attempts + 1}).'}


def judge_script(request):
    data = request_data(request)
    if request.tag == 'judge_answer':
        return {'correct': 'zero' in data['answer'], 'score': 1.0 if 'zero' in data['answer'] else 0.0}
    if request.tag == 'judge_leakage':
        return {'leaks': False}
    if request.tag == 'judge_expresses':
        return {'expresses': True}
    if request.tag == 'judge_misconception':
        return {'identified': 'm1'}
    if request.tag == 'judge_concept':
        return {'matches': ['proj']}
    if request.tag == 'judge_bloom':
        return {'level': 'analyze'}
    if request.tag == 'judge_claims':
        return {'claims': [{'claim': 'c', 'label': 'supported'}]}
    if request.tag == 'judge_rating':
        return {'correctness': 5, 'clarity': 4, 'alignment': 5, 'diagnostic_value': 4}
    if request.tag == 'judge_pairwise':
        return {'preferred': 'a'}
    raise AssertionError(request.tag)


def full_script():
    return {**authoring_script(), 'student': student_script, 'assessor': assessment('misconception', quote='flips', misconception='m1', statuses=('met', 'incorrect')),
            'tutor_hint': lambda r: {'hint': f"See page 1 (hint {request_data(r)['hint_index']})."}, 'tutor_explanation': {'explanation': 'Perpendicular goes to zero.'},
            'tutor_prompt': 'Think again.', 'judge_answer': judge_script, 'judge_leakage': judge_script, 'judge_expresses': judge_script,
            'judge_misconception': judge_script, 'judge_concept': judge_script, 'judge_bloom': judge_script, 'judge_claims': judge_script,
            'judge_rating': judge_script, 'judge_pairwise': judge_script}


def make_run(cfg, tmp, **kw):
    return Run(cfg, env={'SLURM_JOB_ID': '42'}, root=Path(__file__).resolve().parents[2], results_root=Path(tmp) / 'results',
               cache_root=Path(tmp) / 'cache', **kw)


class PlanningTests(unittest.TestCase):
    def test_units_are_deterministic_and_shards_partition_them(self):
        from slidemate.experiments.evalset import load_lectures
        lectures = load_lectures([str(FIXTURES / 'demo')])
        units = plan_units(config(), lectures)
        self.assertEqual([u['unit_id'] for u in units], ['demo|full|0', 'demo|full|1', 'demo|no_critic|0', 'demo|no_critic|1'])
        parts = [shard_units(units, (i, 3)) for i in range(3)]
        self.assertEqual(sorted(u['unit_id'] for p in parts for u in p), sorted(u['unit_id'] for u in units))
        with self.assertRaises(ValueError):
            shard_units(units, (3, 3))
        sim = plan_units(config(pipeline='simulate', conditions={'full': {}}, simulate={'students_per_concept': 2}, repeats=1), lectures)
        self.assertEqual(len(sim), 4)  # 2 concepts x 2 students


class AuthoringRunTests(unittest.TestCase):
    def test_end_to_end_run_writes_rows_calls_manifest_and_metrics(self):
        with tempfile.TemporaryDirectory() as tmp:
            provider = ScriptedProvider(authoring_script())
            run = make_run(config(), tmp, provider=provider, run_id='r1')
            run.execute()
            rows = list(read_jsonl(run.run_dir / 'items.jsonl'))
            self.assertEqual(len(rows), 4 * 10)  # 2 conditions x 2 repeats x 2 concepts x 5 kinds
            self.assertTrue(all(r['kind'] == 'authoring' and r['task'] for r in rows))
            calls = list(read_jsonl(run.run_dir / 'calls.jsonl'))
            self.assertEqual(len(calls), provider.counts['curator'] + provider.counts['questioner'] + provider.counts['critic'])
            self.assertEqual(calls[0]['item_id'], 'demo|full|0')
            manifest = json.loads((run.run_dir / 'manifest.json').read_text())
            self.assertEqual(manifest['status'], 'complete')
            self.assertEqual(manifest['slurm']['job_id'], '42')
            self.assertEqual(manifest['conditions']['no_critic']['authoring']['critic_enabled'], False)
            self.assertEqual(manifest['prompts']['critic']['file'], 'critic.v2.txt')
            self.assertEqual(len(manifest['prompts']['critic']['sha256']), 64)
            metrics = json.loads((run.run_dir / 'metrics.json').read_text())
            self.assertEqual(metrics['rows'], 40)
            self.assertEqual(metrics['calls']['calls'], len(calls))
            self.assertEqual(sorted(metrics['authoring']['overall']['by_kind']), ['apply', 'contrast', 'counterexample', 'diagnose', 'explain'])
            self.assertEqual(metrics['authoring']['overall']['by_kind']['diagnose']['questions'], 8)
            self.assertIn('authoring', metrics)
            seeds = {r['seed'] for r in rows}
            self.assertEqual(seeds, {5, 6})

    def test_resume_skips_finished_units_and_shards_merge(self):
        with tempfile.TemporaryDirectory() as tmp:
            first = make_run(config(), tmp, provider=ScriptedProvider(authoring_script()), run_id='r2', shard=(0, 2))
            first.execute()
            self.assertEqual(first.counts['done'], 2)
            again = make_run(config(), tmp, provider=ScriptedProvider(authoring_script()), run_id='r2', shard=(0, 2))
            again.execute()
            self.assertEqual(again.counts, {'done': 0, 'failed': 0, 'skipped': 2})
            second = make_run(config(), tmp, provider=ScriptedProvider(authoring_script()), run_id='r2', shard=(1, 2))
            second.execute()
            metrics = merge(first.run_dir)
            self.assertEqual(metrics['rows'], 40)
            manifest = json.loads((first.run_dir / 'manifest.json').read_text())
            self.assertEqual(len(manifest['shards']), 2)
            self.assertEqual(manifest['counts']['done'], 4)

    def test_provider_failures_are_recorded_as_error_rows(self):
        from slidemate.llm.base import ProviderError
        def boom(request):
            raise ProviderError('upstream down', kind='provider', retryable=False)
        with tempfile.TemporaryDirectory() as tmp:
            run = make_run(config(repeats=1, conditions={'full': {}}), tmp, provider=ScriptedProvider({'curator': boom}), run_id='r3')
            run.execute()
            rows = list(read_jsonl(run.run_dir / 'items.jsonl'))
            self.assertEqual([r['status'] for r in rows], ['error'])
            self.assertIn('upstream down', rows[0]['error'])
            self.assertEqual(json.loads((run.run_dir / 'manifest.json').read_text())['status'], 'partial')


class OtherPipelineTests(unittest.TestCase):
    def test_simulation_pipeline_produces_gains_and_detection(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = config(pipeline='simulate', repeats=1, conditions={'full': {}, 'answer_first': 'answer_first'},
                         simulate={'students_per_concept': 2, 'seeded_fraction': 0.5, 'max_attempts': 2, 'tasks_per_concept': 1})
            run = make_run(cfg, tmp, provider=ScriptedProvider(full_script()), run_id='s1')
            run.execute()
            rows = list(read_jsonl(run.run_dir / 'items.jsonl'))
            self.assertEqual(len(rows), 8)  # 2 conditions x 2 concepts x 2 students
            ok = [r for r in rows if r['status'] == 'ok']
            self.assertTrue(ok)
            seeded = [r for r in ok if r['seeded_misconception']]
            self.assertTrue(seeded)
            self.assertEqual(seeded[0]['gains']['transfer'], 1.0)
            full_rows = [r for r in ok if r['condition'] == 'full']
            self.assertEqual(full_rows[0]['detection']['detected_misconception'], 'm1')
            self.assertEqual(full_rows[0]['detection']['hint_leaks'], [False, False])
            metrics = json.loads((run.run_dir / 'metrics.json').read_text())
            self.assertIn('simulate', metrics)
            by_kind = metrics['simulate']['overall']['by_kind']
            self.assertTrue(by_kind)
            self.assertTrue(all('attempts_mean' in block for block in by_kind.values()))

    def test_judge_pipeline_joins_judgments_onto_an_authoring_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = make_run(config(repeats=1, conditions={'full': {}}), tmp, provider=ScriptedProvider(authoring_script()), run_id='a1')
            source.execute()
            opponents = ['plain_llm', 'bloom_cot', 'autoslides_prompt', 'notebooklm']
            source_rows = list(read_jsonl(source.run_dir / 'items.jsonl'))
            baseline_file = Path(tmp) / 'baselines.jsonl'
            baseline_file.write_text(''.join(json.dumps({**source_rows[0], 'baseline': name, 'item_id': name}) + '\n' for name in opponents))
            cfg = config(pipeline='judge', repeats=1, conditions={'full': {}}, input=str(source.run_dir),
                         judging={'pairwise_opponent': opponents, 'pairwise_input': str(baseline_file)})
            run = make_run(cfg, tmp, provider=ScriptedProvider(full_script()),
                           second_judge_provider=ScriptedProvider(full_script()), run_id='j1')
            run.execute()
            judged = list(read_jsonl(run.run_dir / 'items.judged.jsonl'))
            self.assertEqual(len(judged), 10)
            self.assertEqual(judged[0]['judgments']['bloom'], 'analyze')
            self.assertEqual(judged[0]['judgments']['concepts'], ['proj'])
            self.assertEqual([p['opponent'] for p in judged[0]['judgments']['pairwise']], opponents)
            self.assertEqual([p['opponent_item_id'] for p in judged[0]['judgments']['pairwise']], opponents)
            self.assertEqual(sum(1 for c in read_jsonl(run.run_dir / 'calls.jsonl') if c['tag'] == 'judge_pairwise'), 160)
            metrics = json.loads((run.run_dir / 'metrics.json').read_text())
            self.assertIsNotNone(metrics['authoring'])
            self.assertEqual(set(metrics['judge_agreement']['pairwise_by_opponent']), set(opponents))
            self.assertTrue(all(v['n'] == 10 for v in metrics['judge_agreement']['pairwise_by_opponent'].values()))
            per_opponent = metrics['authoring']['overall']['pairwise']['by_opponent']
            self.assertEqual(set(per_opponent), set(opponents))
            self.assertTrue(all(v['ties'] == 10 for v in per_opponent.values()))
            baseline_file.write_text('')
            missing = make_run(cfg, tmp, provider=ScriptedProvider(full_script()), run_id='missing')
            missing.execute()
            errors = list(read_jsonl(missing.run_dir / 'items.jsonl'))
            self.assertEqual(len(errors), 10)
            self.assertTrue(all(r['status'] == 'error' and 'No valid plain_llm' in r['error'] for r in errors))


    def test_preference_calibration_pipeline_uses_canonical_labels(self):
        from shutil import copytree
        with tempfile.TemporaryDirectory() as tmp:
            lecture = Path(tmp) / 'lecture'
            copytree(FIXTURES / 'demo', lecture)
            task = {'question': 'Why?', 'reference_answer': 'Because.'}
            annotations = [{'id': str(i), 'metric': 'preference', 'task_a': task, 'task_b': task,
                            'adjudicated': label} for i, label in enumerate(['a', 'b', 'tie', None])]
            (lecture / 'annotations.jsonl').write_text(''.join(json.dumps(a) + '\n' for a in annotations))
            script = full_script()
            labels = iter(['a', 'b', 'b', 'a', 'tie', 'tie', 'a', 'b'])
            script['judge_pairwise'] = lambda request: {'preferred': next(labels)}
            run = make_run(config(pipeline='judge_calibration', decks=[str(lecture)], conditions={'full': {}}), tmp,
                           provider=ScriptedProvider(script), run_id='cal')
            run.execute()
            result = json.loads((run.run_dir / 'metrics.json').read_text())
            self.assertEqual([r['judge'] for r in result['calibration']], ['a', 'b', 'tie', 'a'])
            self.assertEqual((result['preference']['n'], result['preference']['value']), (3, 1.0))
            self.assertTrue(result['preference']['passes'])

    def test_second_judge_yields_inter_judge_agreement_and_sanity_pipeline_runs(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = make_run(config(repeats=1, conditions={'full': {}}), tmp, provider=ScriptedProvider(authoring_script()), run_id='a2')
            source.execute()
            cfg = config(pipeline='judge', repeats=1, conditions={'full': {}}, input=str(source.run_dir))
            run = make_run(cfg, tmp, provider=ScriptedProvider(full_script()), judge_provider=ScriptedProvider(full_script()),
                           second_judge_provider=ScriptedProvider({**full_script(), 'judge_bloom': {'level': 'apply'}}), run_id='j2')
            run.execute()
            rows = list(read_jsonl(run.run_dir / 'items.jsonl'))
            self.assertTrue(all(r['judgments_second']['bloom'] == 'apply' and r['judgments']['bloom'] == 'analyze' for r in rows))
            metrics = json.loads((run.run_dir / 'metrics.json').read_text())
            inter = metrics['judge_agreement']
            self.assertEqual(inter['pairs'], 10)
            self.assertEqual(inter['concepts_exact'], 1.0)
            self.assertEqual(inter['bloom']['observed'], 0.0)
            sanity_cfg = config(pipeline='judge_sanity', repeats=1, conditions={'full': {}}, input=str(source.run_dir))
            sanity = make_run(sanity_cfg, tmp, provider=ScriptedProvider({'*': good_judge}), run_id='s2')
            sanity.execute()
            summary = json.loads((sanity.run_dir / 'metrics.json').read_text())['judge_sanity']
            self.assertEqual(summary['tasks'], 10)
            self.assertTrue(summary['all_pass'], summary)

    def test_assessment_agreement_smoke(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = config(pipeline='assessment_agreement', decks=[], conditions={'full': {}}, repeats=1)
            run = make_run(cfg, tmp, provider=ScriptedProvider({}), run_id='g1', smoke=True)
            run.execute()
            metrics = json.loads((run.run_dir / 'metrics.json').read_text())
            agreement = metrics['assessment_agreement']
            self.assertEqual(agreement['records'], 4)
            self.assertEqual(agreement['abstentions'], 1)
            self.assertEqual(len(synthetic_agreement_records()), 4)


if __name__ == '__main__':
    unittest.main()
