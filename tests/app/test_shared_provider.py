"""No live credentials: private setup, real local HTTP adapter, and credential isolation."""
import io
import base64
import json
import os
from pathlib import Path
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

from slidemate.app import config
from slidemate.app.classroom.state import ClassroomError
from slidemate.app.llm import client, university
from slidemate.app.practice.adapters import operator_provider
from slidemate.app.provider_setup import save_provider_config
from slidemate.cli import main
from slidemate.core.types import ImageRef
from slidemate.llm.base import Message, Request, ProviderError
from .practice_fixture import chat_gateway


class SharedProviderTests(unittest.TestCase):
    def test_hidden_setup_writes_private_file_and_preserves_other_settings(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'private' / 'provider.json'
            path.parent.mkdir(); path.write_text(json.dumps({'CLASSROOM_DATA_DIR': '/private/state'}))
            output = io.StringIO()
            with patch('slidemate.app.provider_setup.getpass.getpass', return_value='SYNTHETIC_SHARED_KEY'), redirect_stdout(output):
                self.assertEqual(main(['configure-provider', '--config', str(path)]), 0)
            saved = json.loads(path.read_text())
            self.assertEqual(saved['OPENAI_API_KEY'], 'SYNTHETIC_SHARED_KEY')
            self.assertEqual(saved['PPT_AI_MODE'], 'operator')
            self.assertEqual(saved['CLASSROOM_DATA_DIR'], '/private/state')
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            self.assertNotIn('SYNTHETIC_SHARED_KEY', output.getvalue())

    def test_setup_rejects_public_paths_and_invalid_configuration_before_writing(self):
        from slidemate.app.config import WEB_ROOT
        for path, base, key in [(WEB_ROOT / 'provider.json', 'https://example.org/v1', 'SYNTHETIC'),
                                (Path(tempfile.gettempdir()) / 'unused-provider.json', 'http://outside.invalid/v1', 'SYNTHETIC'),
                                (Path(tempfile.gettempdir()) / 'unused-provider.json', 'https://example.org/v1', '')]:
            with self.assertRaises(ValueError):
                save_provider_config(path, base_url=base, model='model', kind='openai_compat', key=key)

    def test_one_private_config_drives_chat_and_ndjson_without_a_personal_session(self):
        server, calls = chat_gateway()
        self.addCleanup(server.server_close); self.addCleanup(server.shutdown)
        with tempfile.TemporaryDirectory() as tmp:
            path = save_provider_config(Path(tmp) / 'provider.json', base_url=f'http://127.0.0.1:{server.server_port}/v1',
                                        model='synthetic-shared-deepseek', kind='openai_compat', key='SYNTHETIC_SHARED_SERVER_KEY')
            original = dict(os.environ)
            for key in ('OPENAI_API_KEY', 'OPENAI_API_BASE', 'OPENAI_MODEL', 'PPT_AI_MODE', 'SLIDEMATE_APP_API_KIND', 'SLIDEMATE_APP_THINKING', 'SLIDEMATE_APP_IMAGES'):
                os.environ.pop(key, None)
            try:
                with patch.dict(os.environ, {'PPT_CONFIG_PATH': str(path)}):
                    config.settings.cache_clear(); config.settings()
                    self.assertFalse(university.enabled(type('Server', (), {'catalog_home': True})()))
                    body = {'instructions': 'Synthetic chat.', 'input': [{'role': 'user', 'content': [{'type': 'input_text', 'text': 'Explain.'}]}]}
                    answer, model = client.call_openai({}, body)
                    self.assertEqual(model, 'synthetic-shared-deepseek')
                    self.assertIn('[redacted]', answer)
                    self.assertNotIn('SYNTHETIC_SHARED_SERVER_KEY', answer)
                    events = []; client.stream_response(body, events.append)
                    self.assertEqual([e['type'] for e in events], ['start', 'delta', 'done'])
                    self.assertEqual(len(calls), 2)
                    self.assertEqual(calls[0]['messages'][0]['role'], 'system')
                    self.assertFalse(calls[0]['stream'])
                    self.assertNotIn('thinking', calls[0])
                    self.assertNotIn('instructions', calls[0])
                    self.assertNotIn('SYNTHETIC_SHARED_SERVER_KEY', json.dumps(events))
            finally:
                os.environ.clear(); os.environ.update(original); config.settings.cache_clear()

    def test_thinking_private_config_is_optional_validated_and_environment_wins(self):
        self.addCleanup(config.settings.cache_clear)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'provider.json'
            for stored, environment, expected in [(None, None, 'default'), ('default', None, 'default'),
                                                  ('disabled', None, 'disabled'), ('enabled', None, 'enabled'),
                                                  ('enabled', 'disabled', 'disabled')]:
                with self.subTest(stored=stored, environment=environment):
                    path.write_text(json.dumps({'SLIDEMATE_APP_THINKING': stored} if stored else {}))
                    env = {'PPT_CONFIG_PATH': str(path)}
                    if environment:
                        env['SLIDEMATE_APP_THINKING'] = environment
                    with patch.dict(os.environ, env, clear=True):
                        config.settings.cache_clear(); config.settings()
                        self.assertEqual(config.app_thinking(), expected)
            path.write_text(json.dumps({'SLIDEMATE_APP_THINKING': 'unsupported'}))
            with patch.dict(os.environ, {'PPT_CONFIG_PATH': str(path)}, clear=True):
                config.settings.cache_clear()
                with self.assertRaisesRegex(ValueError, 'SLIDEMATE_APP_THINKING'):
                    config.settings()

    def test_thinking_extension_reaches_real_local_http_and_preserves_text_only_contract(self):
        server, calls = chat_gateway()
        self.addCleanup(server.server_close); self.addCleanup(server.shutdown)
        self.addCleanup(config.settings.cache_clear)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'provider.json'
            for mode in ('default', 'disabled', 'enabled'):
                with self.subTest(mode=mode):
                    path.write_text(json.dumps({'OPENAI_API_KEY': 'SYNTHETIC_SHARED_SERVER_KEY',
                        'OPENAI_API_BASE': f'http://127.0.0.1:{server.server_port}/v1',
                        'OPENAI_MODEL': 'synthetic-shared-deepseek', 'SLIDEMATE_APP_API_KIND': 'openai_compat',
                        'SLIDEMATE_APP_THINKING': mode}))
                    with patch.dict(os.environ, {'PPT_CONFIG_PATH': str(path)}, clear=True):
                        config.settings.cache_clear()
                        provider = operator_provider()
                        response = provider.complete(Request('Synthetic chat.', (Message('user', 'Explain.'),)))
                        description = provider.describe()
                    if mode == 'default':
                        self.assertNotIn('thinking', calls[-1])
                        self.assertNotIn('reasoning_effort', calls[-1])
                    elif mode == 'disabled':
                        self.assertEqual(calls[-1]['reasoning_effort'], 'none')
                        self.assertNotIn('thinking', calls[-1])
                    else:
                        self.assertEqual(calls[-1]['thinking'], {'type': 'enabled'})
                        self.assertNotIn('reasoning_effort', calls[-1])
                    self.assertEqual(description['app_thinking'], mode)
                    self.assertEqual(description['app_thinking_control'],
                        {'default': 'provider_default', 'disabled': 'reasoning_effort:none', 'enabled': 'thinking.type:enabled'}[mode])
                    self.assertTrue(description['text_only'])
                    self.assertFalse(description['supports_json_mode'])
                    self.assertNotIn('response_format', calls[-1])
                    self.assertNotIn('SYNTHETIC_SHARED_SERVER_KEY', response.text)
                    self.assertIsNone(response.raw)

    def test_missing_key_fails_before_any_upstream_request(self):
        with patch('slidemate.app.practice.adapters.api_key', return_value=''):
            with self.assertRaises(ClassroomError) as error:
                operator_provider()
            self.assertEqual(error.exception.code, 503)

    def test_images_private_config_is_optional_validated_and_environment_wins(self):
        self.addCleanup(config.settings.cache_clear)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'provider.json'
            for stored, environment, expected in [(None, None, 'disabled'), ('disabled', None, 'disabled'),
                                                  ('enabled', None, 'enabled'), ('enabled', 'disabled', 'disabled'),
                                                  ('disabled', 'enabled', 'enabled')]:
                with self.subTest(stored=stored, environment=environment):
                    path.write_text(json.dumps({'SLIDEMATE_APP_IMAGES': stored} if stored else {}))
                    env = {'PPT_CONFIG_PATH': str(path)}
                    if environment:
                        env['SLIDEMATE_APP_IMAGES'] = environment
                    with patch.dict(os.environ, env, clear=True):
                        config.settings.cache_clear(); config.settings()
                        self.assertEqual(config.app_images(), expected)
            path.write_text(json.dumps({'SLIDEMATE_APP_IMAGES': 'automatic'}))
            with patch.dict(os.environ, {'PPT_CONFIG_PATH': str(path)}, clear=True):
                config.settings.cache_clear()
                with self.assertRaisesRegex(ValueError, 'SLIDEMATE_APP_IMAGES'):
                    config.settings()

    def test_images_reach_real_local_http_only_after_explicit_opt_in(self):
        from PIL import Image
        server, calls = chat_gateway()
        self.addCleanup(server.server_close); self.addCleanup(server.shutdown)
        self.addCleanup(config.settings.cache_clear)
        encoded = []
        for color in ('red', 'blue'):
            stream = io.BytesIO()
            Image.new('RGB', (2, 2), color).save(stream, format='PNG')
            encoded.append(stream.getvalue())
        images = tuple(ImageRef.from_bytes(data, 'image/png', width=2, height=2) for data in encoded)
        request = Request('Synthetic visual transport probe.',
                          (Message('user', 'Page 3 then page 7: read the attached content.', images),))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'provider.json'
            settings = {'OPENAI_API_KEY': 'SYNTHETIC_SHARED_SERVER_KEY',
                        'OPENAI_API_BASE': f'http://127.0.0.1:{server.server_port}/v1',
                        'OPENAI_MODEL': 'synthetic-shared-deepseek',
                        'SLIDEMATE_APP_API_KIND': 'openai_compat'}
            for mode in (None, 'disabled', 'enabled'):
                with self.subTest(mode=mode):
                    path.write_text(json.dumps({**settings, **({'SLIDEMATE_APP_IMAGES': mode} if mode else {})}))
                    with patch.dict(os.environ, {'PPT_CONFIG_PATH': str(path)}, clear=True):
                        config.settings.cache_clear(); provider = operator_provider()
                        description = provider.describe()
                        if mode != 'enabled':
                            previous_calls = len(calls)
                            with self.assertRaises(ProviderError) as error:
                                provider.complete(request)
                            self.assertEqual(error.exception.kind, 'images_unsupported')
                            self.assertEqual(len(calls), previous_calls)
                            self.assertTrue(description['text_only'])
                            self.assertEqual(description['app_images'], 'disabled')
                            continue
                        response = provider.complete(request)
                    content = calls[-1]['messages'][1]['content']
                    self.assertEqual(content[0], {'type': 'text', 'text': request.messages[0].text})
                    self.assertEqual([p['type'] for p in content], ['text', 'image_url', 'image_url'])
                    for part, original in zip(content[1:], encoded):
                        header, data = part['image_url']['url'].split(',', 1)
                        self.assertEqual(header, 'data:image/png;base64')
                        self.assertEqual(base64.b64decode(data, validate=True), original)
                    self.assertFalse(description['text_only'])
                    self.assertEqual(description['app_images'], 'enabled')
                    self.assertFalse(description['supports_json_mode'])
                    self.assertNotIn('SYNTHETIC_SHARED_SERVER_KEY', json.dumps(description))
                    self.assertNotIn('SYNTHETIC_SHARED_SERVER_KEY', response.text)
                    self.assertIsNone(response.raw)


if __name__ == '__main__': unittest.main()
