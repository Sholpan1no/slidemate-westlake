import importlib.util
import json
from pathlib import Path

import pytest


def load():
    spec = importlib.util.spec_from_file_location('run_autoslides',Path(__file__).parents[2]/'tools/run_autoslides_from_extraction.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_sdk_renamed_limit_preserves_messages_and_other_controls():
    body = {'messages':[{'role':'user','content':'Synthetic input'}], 'model':'deepseek-flash','max_completion_tokens':12000,'temperature':0.7}
    encoded,changed = load().normalize_sdk_token_limit(json.dumps(body).encode())
    actual = json.loads(encoded)
    assert changed
    assert actual['max_tokens'] == 12000
    assert 'max_completion_tokens' not in actual
    assert actual['messages'] == body['messages']
    assert actual['temperature'] == body['temperature']
    with pytest.raises(ValueError,match='Conflicting'):
        load().normalize_sdk_token_limit(json.dumps({**body,'max_tokens':100}).encode())


def test_ordinary_sdk_payload_remains_byte_identical():
    body = b'{"max_tokens":8192,"messages":[]}'
    assert load().normalize_sdk_token_limit(body) == (body,False)
