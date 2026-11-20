import importlib.util
from pathlib import Path
import sys
from unittest.mock import Mock

import pytest


def load_module():
    tools = Path(__file__).parents[2]/'tools'
    sys.path.insert(0, str(tools))
    try:
        spec = importlib.util.spec_from_file_location('campus_python', tools/'campus_python.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module
    finally:
        sys.path.pop(0)


def test_binding_changes_only_hpc_socket_resolution():
    module = load_module()
    original = Mock(return_value=['synthetic socket addresses'])
    resolver = module.bound_resolver(original, '10.28.0.22')
    assert resolver(module.HOST, 443) == ['synthetic socket addresses']
    original.assert_called_with('10.28.0.22', 443)
    resolver('sub2api.westlakeagi.workers.dev', 443)
    original.assert_called_with('sub2api.westlakeagi.workers.dev', 443)
    resolver(module.HOST.encode(), 443)
    original.assert_called_with('10.28.0.22', 443)


def test_dns_binding_rejects_nonliteral_addresses():
    with pytest.raises(ValueError):
        load_module().bound_resolver(Mock(), 'untrusted.example')
