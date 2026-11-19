"""Production frozen-judge integration using fake HTTP only; no live services."""
import copy
import hashlib
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from slidemate.experiments.config import ExperimentConfig
from slidemate.experiments.frozen_analysis import analyze
from slidemate.experiments.frozen_judging import PROMPT, execute, validate_record
from slidemate.experiments.frozen_provider import ProductionJudgeAdapter
from slidemate.experiments.pairing import digest, freeze
from slidemate.llm.base import ProviderError
from slidemate.llm.factory import build_provider
from tests.llm.fakes import FakeOpener, chat_reply, http_error


def bundle(judges=None, *, context='Checked source evidence', candidate_extra=None):
    """One distinct pair, with no acquisition identity in its blind content."""
    stratum = dict(lecture_id='lecture', revision='revision', language='en', replicate='1',
                   concept_id='concept', goal_id='goal', concept='Concept title',
                   goal='Diagnose the worked error', context=context)
    candidates, mappings = [], []
    for system in ('slidemate', 'baseline'):
        content = dict(kind='diagnosis', question=f'Find the error in example {len(candidates) + 1}',
                       reference_answer='The second step reverses the implication.',
                       stimulus='First step. Second step. Conclusion.')
        content.update(candidate_extra or {})
        candidates.append({**{k: stratum[k] for k in ('lecture_id', 'revision', 'language', 'replicate')},
                           'candidate_id': system + '-private-key', 'system': system,
                           'run_id': system, 'item_id': system, 'generation_id': system,
                           'content': content, 'content_hash': digest(content),
                           'provenance': {'acquisition': 'synthetic', 'acquisition_id': system}})
        mappings.append(dict(candidate_id=system + '-private-key', concept_id='concept', goal_id='goal',
                             mapper='mapper', reviewer='reviewer', eligible=True, reasons=[]))
    protocol = dict(version=1, judges=judges or {'primary': 'glm-flash'},
                    prompt_hash=hashlib.sha256(PROMPT.read_bytes()).hexdigest(), retry_attempts=2,
                    retention_cap=2, selection_seed=7, systems=['slidemate', 'baseline'])
    return freeze(dict(version=1, strata=[stratum]), candidates, mappings, protocol)


def reply(choice='a', *, model='reported-model', usage=None, **extra):
    raw = chat_reply(json.dumps({'preferred': choice, 'rationale': 'Saved evidence supports this choice.'}),
                     model=model, usage=usage)
    raw.update(extra)
    return raw


def rows(path):
    return [json.loads(line) for line in Path(path).read_text().splitlines() if line.strip()]


class ProductionFrozenProviderTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.orders = self.root / 'orders.jsonl'
        self.calls = self.root / 'calls.jsonl'
        # Deliberately fictional values, never read from the real process environment.
        self.env = {'FROZEN_TEST_KEY': 'offline-only-fake-token',
                    'FROZEN_TEST_SECOND_KEY': 'offline-only-secondary-token'}
        self.addCleanup(patch.stopall)
        patch('socket.create_connection', side_effect=AssertionError('network disabled')).start()
        patch('urllib.request.urlopen', side_effect=AssertionError('network disabled')).start()
        self.built_specs = []

    def config(self, *, secondary=False, **changes):
        primary = dict(kind='openai_compat', base_url='https://judge.invalid/v1', model='glm-flash',
                       api_key_env='FROZEN_TEST_KEY', retry={'max_attempts': 1}, text_only=True)
        data = dict(name='frozen-judging', pipeline='judge', judge_provider=primary,
                    params={'temperature': 0, 'max_tokens': 4096, 'json_mode': True},
                    cache={'enabled': True, 'dir': str(self.root / 'shared-cache')})
        if secondary:
            data['second_judge_provider'] = dict(kind='openai_compat', base_url='https://second.invalid/v1',
                                                 model='explicit-secondary', api_key_env='FROZEN_TEST_SECOND_KEY',
                                                 retry={'max_attempts': 1})
        data.update(changes)
        return ExperimentConfig.from_dict(data)

    def adapter(self, cfg, judges, openers):
        def factory(spec, *, env):
            self.built_specs.append(copy.deepcopy(spec))
            provider = build_provider(spec, env=env)
            provider._opener = openers[spec['model']]
            return provider
        with patch('slidemate.experiments.frozen_provider.build_provider', side_effect=factory):
            return ProductionJudgeAdapter(cfg, judges, self.calls, env=self.env)

    def run_adapter(self, frozen, adapter, *, selected=None):
        return execute(frozen, frozen['protocol']['judges'], self.orders, adapter,
                       selected_judges=selected)

    def test_fresh_blind_requests_canonical_mapping_and_full_provenance(self):
        frozen = bundle()
        usage = {'prompt_tokens': 20, 'completion_tokens': 8, 'total_tokens': 28}
        opener = FakeOpener(reply('a', usage=usage), reply('b', usage=usage))
        adapter = self.adapter(self.config(), frozen['protocol']['judges'], {'glm-flash': opener})
        records = self.run_adapter(frozen, adapter)
        self.assertEqual(opener.calls, 2)
        ab, ba = opener.body(0), opener.body(1)
        self.assertEqual([m['role'] for m in ab['messages']], ['system', 'user'])
        self.assertEqual([m['role'] for m in ba['messages']], ['system', 'user'])
        self.assertEqual(ab['messages'][0]['content'], PROMPT.read_text())
        first, second = (json.loads(body['messages'][1]['content']) for body in (ab, ba))
        self.assertEqual(set(first), {'concept_id', 'goal_id', 'concept', 'goal', 'context', 'a', 'b'})
        self.assertEqual(first['a'], second['b'])
        self.assertEqual(first['b'], second['a'])
        self.assertEqual(first['context'], 'Checked source evidence')
        self.assertEqual(first['a']['stimulus'], 'First step. Second step. Conclusion.')
        self.assertEqual(first['a'], frozen['pairs'][0]['a']['content'])
        self.assertNotIn('-private-key', json.dumps(ab['messages']))
        self.assertNotIn('slidemate', json.dumps(ab['messages']))
        self.assertEqual([r['canonical_vote'] for r in records], ['a', 'a'])
        for record in records:
            self.assertTrue(validate_record(frozen, record))
            metadata = record['provider_metadata']
            self.assertEqual(metadata['requested_model'], 'glm-flash')
            self.assertEqual(metadata['returned_model'], 'reported-model')
            self.assertIsNone(metadata['verified_backend_identity'])
            self.assertEqual(metadata['usage']['total_tokens'], 28)
            self.assertGreaterEqual(metadata['duration_ms'], 0)
            self.assertEqual(metadata['raw_provider_response']['model'], 'reported-model')
            self.assertFalse(metadata['cached'])
            self.assertEqual(metadata['transport_attempts'], 1)
            self.assertEqual(record['raw_response_hash'], digest(record['raw_response']))
            self.assertEqual(record['provider_metadata_hash'], digest(metadata))
        ledger = rows(self.calls)
        self.assertEqual(len(ledger), 2)
        self.assertEqual([r['status'] for r in ledger], ['ok', 'ok'])
        self.assertEqual([r['usage']['total_tokens'] for r in ledger], [28, 28])
        call_ids = [r['provider_metadata']['call_id'] for r in records]
        self.assertEqual(call_ids, [entry['item_id'] for entry in ledger])
        self.assertEqual(len(set(call_ids)), 2)
        for record in records:
            self.assertEqual(record['provider_metadata']['call_id'],
                             ':'.join(str(record[key]) for key in ('pair_id', 'judge', 'order', 'attempt')))
            source = record['provider_metadata']['source']
            self.assertEqual(set(source), {'commit', 'branch', 'dirty'})
            self.assertTrue(source['commit'] is None or isinstance(source['commit'], str))
            self.assertTrue(source['dirty'] is None or type(source['dirty']) is bool)
        self.assertFalse((self.root / 'shared-cache').exists())
        with patch('slidemate.experiments.frozen_provider.build_provider', side_effect=AssertionError('offline')):
            result = analyze(copy.deepcopy(frozen), rows(self.orders))
        self.assertEqual(result['reports']['baseline']['primary']['W'], 1)

    def test_absent_returned_identity_and_usage_remain_unknown(self):
        frozen = bundle()
        opener = FakeOpener(reply('tie', model=None))
        adapter = self.adapter(self.config(), frozen['protocol']['judges'], {'glm-flash': opener})
        records = self.run_adapter(frozen, adapter)
        for record in records:
            metadata = record['provider_metadata']
            self.assertEqual(metadata['requested_model'], 'glm-flash')
            self.assertIsNone(metadata['returned_model'])
            self.assertIsNone(metadata['verified_backend_identity'])
            self.assertTrue(all(v is None for v in metadata['usage'].values()))

    def test_responses_provider_uses_the_same_frozen_path_and_effective_parameters(self):
        frozen = bundle({'primary': 'responses-test-alias'})
        outcomes = [dict(model='reported-responses-model', status='completed',
                         output_text=json.dumps({'preferred': choice, 'rationale': 'Checked evidence'}),
                         usage={'input_tokens': 11, 'output_tokens': 3, 'total_tokens': 14})
                    for choice in ('a', 'b')]
        opener = FakeOpener(*outcomes)
        spec = dict(kind='responses', api_base='https://responses.invalid/v1', model='responses-test-alias',
                    api_key_env='FROZEN_TEST_KEY', retry={'max_attempts': 1})
        adapter = self.adapter(self.config(judge_provider=spec), frozen['protocol']['judges'],
                               {'responses-test-alias': opener})
        records = self.run_adapter(frozen, adapter)
        self.assertEqual(opener.calls, 2)
        body = opener.body(0)
        self.assertEqual(body['instructions'], PROMPT.read_text())
        self.assertEqual([item['role'] for item in body['input']], ['user'])
        self.assertFalse(body['store'])
        self.assertNotIn('previous_response_id', body)
        self.assertIsNone(records[0]['execution_settings']['params']['seed'])
        self.assertEqual(records[0]['provider_metadata']['usage']['prompt_tokens'], 11)
        self.assertEqual(records[0]['provider_metadata']['returned_model'], 'reported-responses-model')
        self.assertEqual(analyze(frozen, records)['reports']['baseline']['primary']['W'], 1)

    def test_schema_failure_is_saved_then_retried_without_success_replay(self):
        frozen = bundle()
        invalid = chat_reply('{"preferred":"a"}', model='reported-model')
        opener = FakeOpener(invalid, reply('a'), reply('b'))
        adapter = self.adapter(self.config(), frozen['protocol']['judges'], {'glm-flash': opener})
        records = self.run_adapter(frozen, adapter)
        self.assertEqual(opener.calls, 3)
        self.assertEqual([(r['order'], r['attempt'], r['status']) for r in records],
                         [('ab', 1, 'failed'), ('ab', 2, 'ok'), ('ba', 1, 'ok')])
        self.assertEqual(records[0]['failure_type'], 'response_invalid')
        self.assertEqual(records[0]['raw_response'], '{"preferred":"a"}')
        self.assertEqual(records[0]['provider_metadata']['raw_provider_response'], invalid)
        call_ids = [r['provider_metadata']['call_id'] for r in records]
        self.assertEqual(call_ids, [entry['item_id'] for entry in rows(self.calls)])
        self.assertEqual(len(set(call_ids)), 3)
        self.assertEqual(analyze(frozen, records)['reports']['baseline']['primary']['W'], 1)
        self.assertEqual(self.run_adapter(frozen, adapter), records)
        self.assertEqual(opener.calls, 3)

    def test_selected_primary_does_not_default_or_construct_secondary(self):
        frozen = bundle({'primary': 'glm-flash', 'secondary': 'explicit-secondary'})
        opener = FakeOpener(reply('a'), reply('b'))
        adapter = self.adapter(self.config(), {'primary': 'glm-flash'}, {'glm-flash': opener})
        records = self.run_adapter(frozen, adapter, selected=['primary'])
        self.assertEqual({r['judge'] for r in records}, {'primary'})
        self.assertEqual(len(self.built_specs), 1)
        report = analyze(frozen, records)
        self.assertEqual(report['reports']['baseline']['primary']['valid_n'], 1)
        self.assertEqual(report['reports']['baseline']['secondary']['valid_n'], 0)
        with self.assertRaises(ValueError):
            ProductionJudgeAdapter(self.config(), frozen['protocol']['judges'], self.calls, env=self.env)
        self.assertEqual(opener.calls, 2)

    def test_secondary_failure_preserves_primary_and_never_becomes_tie(self):
        frozen = bundle({'primary': 'glm-flash', 'secondary': 'explicit-secondary'})
        primary = FakeOpener(reply('a'), reply('b'))
        secondary = FakeOpener(http_error(401))
        adapter = self.adapter(self.config(secondary=True), frozen['protocol']['judges'],
                               {'glm-flash': primary, 'explicit-secondary': secondary})
        records = self.run_adapter(frozen, adapter)
        report = analyze(frozen, records)['reports']['baseline']
        self.assertEqual((report['primary']['valid_n'], report['primary']['W']), (1, 1))
        self.assertEqual((report['secondary']['valid_n'], report['secondary']['T']), (0, 0))
        self.assertEqual((primary.calls, secondary.calls), (2, 2))
        self.run_adapter(frozen, adapter)
        self.assertEqual((primary.calls, secondary.calls), (2, 2))

    def test_explicit_secondary_can_follow_primary_in_the_same_ledger(self):
        frozen = bundle({'primary': 'glm-flash', 'secondary': 'explicit-secondary'})
        primary = FakeOpener(reply('a'), reply('b'))
        primary_adapter = self.adapter(self.config(), {'primary': 'glm-flash'}, {'glm-flash': primary})
        initial = self.run_adapter(frozen, primary_adapter, selected=['primary'])
        secondary = FakeOpener(reply('tie'), reply('tie'))
        secondary_adapter = self.adapter(self.config(secondary=True), {'secondary': 'explicit-secondary'},
                                         {'explicit-secondary': secondary})
        complete = self.run_adapter(frozen, secondary_adapter, selected=['secondary'])
        self.assertEqual(complete[:2], initial)
        self.assertEqual((primary.calls, secondary.calls), (2, 2))
        self.assertEqual(len(complete), 4)
        self.run_adapter(frozen, primary_adapter, selected=['primary'])
        self.run_adapter(frozen, secondary_adapter, selected=['secondary'])
        self.assertEqual((primary.calls, secondary.calls), (2, 2))
        result = analyze(frozen, complete)
        self.assertEqual(result['reports']['baseline']['primary']['W'], 1)
        self.assertEqual(result['reports']['baseline']['secondary']['T'], 1)

    def test_unchanged_resume_reuses_records_and_changed_settings_are_rejected(self):
        frozen = bundle()
        opener = FakeOpener(reply('a'), reply('b'))
        cfg = self.config()
        adapter = self.adapter(cfg, frozen['protocol']['judges'], {'glm-flash': opener})
        records = self.run_adapter(frozen, adapter)
        original = self.orders.read_bytes()
        resumed = self.adapter(cfg, frozen['protocol']['judges'], {'glm-flash': opener})
        self.assertEqual(self.run_adapter(frozen, resumed), records)
        self.assertEqual(opener.calls, 2)
        changed_params = cfg.with_overrides(params={'max_tokens': 5000})
        changed_endpoint = cfg.with_overrides(judge_provider={'base_url': 'https://other.invalid/v1'})
        for changed in (changed_params, changed_endpoint):
            with self.subTest(changed=changed):
                other = self.adapter(changed, frozen['protocol']['judges'], {'glm-flash': opener})
                with self.assertRaises(ValueError):
                    self.run_adapter(frozen, other)
                self.assertEqual(opener.calls, 2)
                self.assertEqual(self.orders.read_bytes(), original)
        with self.assertRaises(ValueError):
            self.run_adapter(bundle(context='Changed checked source evidence'), adapter)
        prompt = self.root / 'changed-prompt.txt'
        prompt.write_text(PROMPT.read_text() + '\nChanged instruction')
        with patch('slidemate.experiments.frozen_judging.PROMPT', prompt):
            with self.assertRaises(ValueError):
                self.run_adapter(frozen, adapter)
        self.assertEqual(opener.calls, 2)

    def test_failure_only_retry_is_bounded_across_transport_and_resume(self):
        frozen = bundle()
        opener = FakeOpener(http_error(503))
        adapter = self.adapter(self.config(), frozen['protocol']['judges'], {'glm-flash': opener})
        records = self.run_adapter(frozen, adapter)
        self.assertEqual(opener.calls, 4)
        self.assertTrue(all(r['status'] == 'failed' for r in records))
        self.assertEqual([(r['order'], r['attempt']) for r in records],
                         [('ab', 1), ('ab', 2), ('ba', 1), ('ba', 2)])
        self.assertTrue(all(s['retry']['max_attempts'] == 1 for s in self.built_specs))
        self.assertEqual(len(rows(self.calls)), 4)
        self.run_adapter(frozen, adapter)
        self.assertEqual(opener.calls, 4)

    def test_rate_limit_failure_recovers_without_repeating_completed_order(self):
        frozen = bundle()
        opener = FakeOpener(http_error(429), reply('a'), reply('b'))
        adapter = self.adapter(self.config(), frozen['protocol']['judges'], {'glm-flash': opener})
        records = self.run_adapter(frozen, adapter)
        self.assertEqual(opener.calls, 3)
        self.assertEqual([r['status'] for r in records], ['failed', 'ok', 'ok'])
        self.assertTrue(records[0]['retryable'])
        self.assertFalse(records[0]['ambiguous'])
        self.assertEqual([r['status'] for r in rows(self.calls)], ['error', 'ok', 'ok'])
        self.assertEqual(analyze(frozen, records)['reports']['baseline']['primary']['W'], 1)

    def test_ambiguous_timeout_is_preserved_and_never_automatically_replayed(self):
        frozen = bundle()
        opener = FakeOpener(TimeoutError('untrusted transport text'), reply('b'))
        adapter = self.adapter(self.config(), frozen['protocol']['judges'], {'glm-flash': opener})
        records = self.run_adapter(frozen, adapter)
        self.assertEqual(opener.calls, 2)
        self.assertEqual(records[0]['status'], 'failed')
        self.assertTrue(records[0]['ambiguous'])
        self.assertFalse(records[0]['retryable'])
        report = analyze(frozen, records)['reports']['baseline']['primary']
        self.assertEqual((report['valid_n'], report['T']), (0, 0))
        self.run_adapter(frozen, adapter)
        self.assertEqual(opener.calls, 2)
        self.assertNotIn('untrusted transport text', self.calls.read_text())

    def test_gateway_timeout_statuses_are_ambiguous_and_not_replayed(self):
        frozen = bundle()
        for status in (408, 500, 502, 504):
            with self.subTest(status=status):
                case_root = self.root / str(status)
                case_root.mkdir()
                self.orders, self.calls = case_root / 'orders.jsonl', case_root / 'calls.jsonl'
                opener = FakeOpener(http_error(status))
                adapter = self.adapter(self.config(), frozen['protocol']['judges'], {'glm-flash': opener})
                records = self.run_adapter(frozen, adapter)
                self.assertEqual(opener.calls, 2)
                self.assertTrue(all(r['ambiguous'] and not r['retryable'] for r in records))
                self.assertTrue(all(r['status'] == 'failed' for r in records))
                self.run_adapter(frozen, adapter)
                self.assertEqual(opener.calls, 2)

    def test_interrupted_started_call_blocks_resume_before_provider(self):
        frozen = bundle()
        opener = FakeOpener(KeyboardInterrupt())
        adapter = self.adapter(self.config(), frozen['protocol']['judges'], {'glm-flash': opener})
        with self.assertRaises(KeyboardInterrupt):
            self.run_adapter(frozen, adapter)
        self.assertEqual(opener.calls, 1)
        journal = rows(str(self.orders) + '.attempts.jsonl')
        self.assertTrue(journal)
        with self.assertRaises(ValueError):
            self.run_adapter(frozen, adapter)
        self.assertEqual(opener.calls, 1)

    def test_second_writer_is_refused_before_any_provider_call(self):
        try:
            import fcntl
        except ImportError:
            self.skipTest('production execution requires POSIX file locks')
        frozen = bundle()
        opener = FakeOpener(reply('a'), reply('b'))
        adapter = self.adapter(self.config(), frozen['protocol']['judges'], {'glm-flash': opener})
        with Path(str(self.orders) + '.lock').open('a') as held:
            fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
            try:
                with self.assertRaisesRegex(ValueError, 'already in use'):
                    self.run_adapter(frozen, adapter)
                self.assertEqual(opener.calls, 0)
            finally:
                fcntl.flock(held, fcntl.LOCK_UN)
        self.run_adapter(frozen, adapter)
        self.assertEqual(opener.calls, 2)

    def test_crash_after_terminal_record_preserves_and_reuses_completed_order(self):
        import slidemate.experiments.frozen_judging as judging
        frozen = bundle()
        opener = FakeOpener(reply('a'), reply('b'))
        adapter = self.adapter(self.config(), frozen['protocol']['judges'], {'glm-flash': opener})
        append = judging._append
        def interrupt_finish(stream, record):
            if record.get('event') == 'finished':
                raise KeyboardInterrupt()
            append(stream, record)
        with patch.object(judging, '_append', side_effect=interrupt_finish):
            with self.assertRaises(KeyboardInterrupt):
                self.run_adapter(frozen, adapter)
        self.assertEqual(opener.calls, 1)
        saved_ab = rows(self.orders)
        self.assertEqual(len(saved_ab), 1)
        self.assertEqual(saved_ab[0]['status'], 'ok')
        self.assertEqual([r['event'] for r in rows(str(self.orders) + '.attempts.jsonl')], ['started'])
        complete = self.run_adapter(frozen, adapter)
        self.assertEqual(opener.calls, 2)
        self.assertEqual(complete[:1], saved_ab)
        self.assertEqual(analyze(frozen, complete)['reports']['baseline']['primary']['W'], 1)

    def test_truncated_attempt_journal_blocks_resume_without_provider_calls(self):
        frozen = bundle()
        opener = FakeOpener(reply('a'), reply('b'))
        adapter = self.adapter(self.config(), frozen['protocol']['judges'], {'glm-flash': opener})
        self.run_adapter(frozen, adapter)
        orders_before = self.orders.read_bytes()
        journal = Path(str(self.orders) + '.attempts.jsonl')
        journal_before = journal.read_bytes()
        for suffix in (b'{"event":"started"', b'\xff'):
            with self.subTest(suffix=suffix):
                journal.write_bytes(journal_before + suffix)
                with self.assertRaisesRegex(ValueError, 'reconcile'):
                    self.run_adapter(frozen, adapter)
                self.assertEqual(opener.calls, 2)
                self.assertEqual(self.orders.read_bytes(), orders_before)
                self.assertEqual(journal.read_bytes(), journal_before + suffix)

    def test_complete_json_without_terminal_newline_blocks_each_append_ledger(self):
        import slidemate.experiments.frozen_judging as judging
        frozen = bundle()
        for ledger_name in ('orders', 'attempts', 'calls'):
            with self.subTest(ledger=ledger_name):
                case_root = self.root / ledger_name
                case_root.mkdir()
                self.orders, self.calls = case_root / 'orders.jsonl', case_root / 'calls.jsonl'
                opener = FakeOpener(reply('a'), reply('b'))
                adapter = self.adapter(self.config(), frozen['protocol']['judges'], {'glm-flash': opener})
                append = judging._append
                def interrupt_finish(stream, record):
                    if record.get('event') == 'finished':
                        raise KeyboardInterrupt()
                    append(stream, record)
                with patch.object(judging, '_append', side_effect=interrupt_finish):
                    with self.assertRaises(KeyboardInterrupt):
                        self.run_adapter(frozen, adapter)
                self.assertEqual(opener.calls, 1)
                path = {'orders': self.orders, 'attempts': Path(str(self.orders) + '.attempts.jsonl'),
                        'calls': self.calls}[ledger_name]
                original = path.read_bytes()
                self.assertTrue(original.endswith(b'\n'))
                # The JSON itself is complete; appending here would concatenate two objects.
                damaged = original[:-1]
                json.loads(damaged)
                path.write_bytes(damaged)
                with self.assertRaises(ValueError):
                    self.run_adapter(frozen, adapter)
                self.assertEqual(opener.calls, 1)
                self.assertEqual(path.read_bytes(), damaged)

    def test_credential_echoes_in_content_raw_and_exception_are_not_persisted(self):
        secret = self.env['FROZEN_TEST_KEY']
        outcomes = [chat_reply(secret), reply('tie', diagnostic={'authorization': secret}),
                    RuntimeError('untrusted exception ' + secret)]
        for index, outcome in enumerate(outcomes):
            with self.subTest(source=index):
                case_root = self.root / str(index)
                case_root.mkdir()
                self.orders, self.calls = case_root / 'orders.jsonl', case_root / 'calls.jsonl'
                frozen = bundle()
                opener = FakeOpener(outcome)
                adapter = self.adapter(self.config(), frozen['protocol']['judges'], {'glm-flash': opener})
                records = self.run_adapter(frozen, adapter)
                self.assertTrue(all(r['status'] == 'failed' for r in records))
                for path in case_root.iterdir():
                    self.assertNotIn(secret, path.read_text())
                for record in records:
                    self.assertTrue(validate_record(frozen, record))

    def test_unicode_escaped_credentials_are_rejected_before_decoding_can_persist_them(self):
        secret = self.env['FROZEN_TEST_KEY']
        escaped = ''.join('\\u%04x' % ord(char) for char in secret)
        mixed = ''.join(char if index % 2 else '\\u%04x' % ord(char)
                        for index, char in enumerate(secret))
        nested_json = '{"diagnostic":"' + escaped + '"}'
        outcomes = [chat_reply('{"preferred":"a","rationale":"' + escaped + '"}'),
                    chat_reply('{"preferred":"a","rationale":"' + mixed + '"}'),
                    reply('tie', diagnostic=nested_json),
                    reply('tie', diagnostic=json.dumps(nested_json))]

        def strings_after_decoding(value, depth=0):
            if depth > 12:
                return
            if isinstance(value, dict):
                for key, member in value.items():
                    yield from strings_after_decoding(key, depth + 1)
                    yield from strings_after_decoding(member, depth + 1)
            elif isinstance(value, list):
                for member in value:
                    yield from strings_after_decoding(member, depth + 1)
            elif isinstance(value, str):
                yield value
                try:
                    decoded = json.loads(value)
                except (ValueError, TypeError):
                    return
                if decoded != value:
                    yield from strings_after_decoding(decoded, depth + 1)

        for index, outcome in enumerate(outcomes):
            with self.subTest(encoding=index):
                case_root = self.root / str(index)
                case_root.mkdir()
                self.orders, self.calls = case_root / 'orders.jsonl', case_root / 'calls.jsonl'
                frozen = bundle()
                opener = FakeOpener(outcome)
                adapter = self.adapter(self.config(), frozen['protocol']['judges'], {'glm-flash': opener})
                records = self.run_adapter(frozen, adapter)
                self.assertEqual(len(records), 2)
                self.assertTrue(all(r['status'] == 'failed' and not r['retryable'] for r in records))
                for path in case_root.iterdir():
                    self.assertNotIn(secret, path.read_text())
                    if path.suffix == '.jsonl':
                        for saved in rows(path):
                            self.assertTrue(all(secret not in text for text in strings_after_decoding(saved)))

    def test_configuration_errors_fail_before_calls_without_secret_disclosure(self):
        cases = [self.config().with_overrides(judge_provider={'retry': {'max_attempts': 5}}),
                 self.config().with_overrides(judge_provider={'extra_body': {'messages': []}}),
                 self.config().with_overrides(judge_provider={'extra_body': {'model': 'unfrozen-model'}}),
                 self.config().with_overrides(judge_provider={'api_key_env': 'MISSING_TEST_KEY'}),
                 self.config().with_overrides(judge_provider={'base_url': 'https://user:password@judge.invalid/v1'})]
        for cfg in cases:
            with self.subTest(provider=cfg.judge_provider):
                with self.assertRaises(ValueError):
                    ProductionJudgeAdapter(cfg, {'primary': 'glm-flash'}, self.calls, env=self.env)
        self.assertFalse(self.calls.exists())

    def test_unsafe_blind_content_is_rejected_before_any_request_or_start(self):
        opener = FakeOpener(reply('tie'))
        adapter = self.adapter(self.config(), {'primary': 'glm-flash'}, {'glm-flash': opener})
        unsafe = [bundle(candidate_extra={'system': 'slidemate'}),
                  bundle(candidate_extra={'source_system': 'slidemate'}),
                  bundle(candidate_extra={'system_identity': 'slidemate'}),
                  bundle(candidate_extra={'rubric': [{'label': 'Criterion',
                                                     'metadata': {'sourceSystem': 'slidemate'}}]}),
                  bundle(candidate_extra={'unexpected_metadata': {'note': 'Unrecognized content field'}}),
                  bundle(context='Source includes ' + self.env['FROZEN_TEST_KEY'])]
        for frozen in unsafe:
            original = copy.deepcopy(frozen)
            with self.assertRaises(ValueError):
                self.run_adapter(frozen, adapter)
            self.assertEqual(frozen, original)
        self.assertEqual(opener.calls, 0)
        self.assertFalse(Path(str(self.orders) + '.attempts.jsonl').exists())

    def test_mixed_effective_settings_rejected_during_offline_reconstruction(self):
        frozen = bundle()
        opener = FakeOpener(reply('a'), reply('b'))
        adapter = self.adapter(self.config(), frozen['protocol']['judges'], {'glm-flash': opener})
        records = self.run_adapter(frozen, adapter)
        altered = copy.deepcopy(records)
        record = altered[-1]
        record['execution_settings']['params']['max_tokens'] += 1
        record['execution_settings_hash'] = digest(record['execution_settings'])
        record['execution_fingerprint'] = digest({'fingerprint': record['fingerprint'],
                                                 'execution_settings_hash': record['execution_settings_hash']})
        with self.assertRaises(ValueError):
            analyze(frozen, altered)

    def test_production_metadata_and_settings_hash_tampering_is_rejected(self):
        frozen = bundle()
        opener = FakeOpener(reply('a'), reply('b'))
        adapter = self.adapter(self.config(), frozen['protocol']['judges'], {'glm-flash': opener})
        records = self.run_adapter(frozen, adapter)
        for field in ('provider_metadata_hash', 'execution_settings_hash', 'execution_fingerprint'):
            with self.subTest(field=field):
                changed = copy.deepcopy(records[0])
                changed[field] = 'not-the-saved-hash'
                with self.assertRaises(ValueError):
                    validate_record(frozen, changed)
        changed = copy.deepcopy(records[0])
        changed['provider_metadata']['returned_model'] = 'different-returned-model'
        with self.assertRaises(ValueError):
            validate_record(frozen, changed)
        changed = copy.deepcopy(records)
        changed[0]['execution_settings']['params']['temperature'] = 0.4
        self.orders.write_text(''.join(json.dumps(r) + '\n' for r in changed))
        with self.assertRaises(ValueError):
            self.run_adapter(frozen, adapter)
        self.assertEqual(opener.calls, 2)

    def test_production_cli_and_offline_analysis_need_no_researcher_callback(self):
        cli_path = Path(__file__).resolve().parents[2] / 'tools/frozen_preference.py'
        spec = importlib.util.spec_from_file_location('frozen_preference_test_cli', cli_path)
        cli = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cli)
        frozen = bundle({'primary': 'glm-flash', 'secondary': 'explicit-secondary'})
        bundle_path, config_path = self.root / 'bundle.json', self.root / 'config.json'
        bundle_path.write_text(json.dumps(frozen))
        config_path.write_text(json.dumps(self.config().resolved()))
        opener = FakeOpener(reply('a'), reply('b'))
        def factory(provider_spec, *, env):
            provider = build_provider(provider_spec, env=env)
            provider._opener = opener
            return provider
        with patch.dict('os.environ', self.env, clear=True), \
             patch('slidemate.experiments.frozen_provider.build_provider', side_effect=factory), \
             patch('sys.argv', [str(cli_path), 'judge', str(bundle_path), str(self.orders),
                                '--config', str(config_path), '--judge', 'primary']):
            cli.main()
        self.assertEqual(opener.calls, 2)
        self.assertEqual({r['judge'] for r in rows(self.orders)}, {'primary'})
        output = self.root / 'analysis.json'
        with patch('slidemate.experiments.frozen_provider.build_provider', side_effect=AssertionError('offline')), \
             patch('sys.argv', [str(cli_path), 'analyze', str(bundle_path), str(output), '--records', str(self.orders)]):
            cli.main()
        self.assertEqual(json.loads(output.read_text())['reports']['baseline']['primary']['W'], 1)


if __name__ == '__main__':
    unittest.main()
