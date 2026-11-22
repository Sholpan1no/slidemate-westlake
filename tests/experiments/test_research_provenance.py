import importlib.util
from pathlib import Path
from unittest.mock import patch

import pytest

spec = importlib.util.spec_from_file_location('research_provenance', Path(__file__).parents[2]/'tools/research_provenance.py')
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def test_unpublished_commit_cannot_start_acquisition(tmp_path):
    with patch.object(module.subprocess, 'check_output', side_effect=['local', 'branch', '', 'remote\trefs/heads/branch']):
        with pytest.raises(ValueError, match='not the published'):
            module.published_source(tmp_path)


def test_dirty_source_cannot_start_acquisition(tmp_path):
    with patch.object(module.subprocess, 'check_output', side_effect=['local', 'branch', ' M tools/run.py']):
        with pytest.raises(ValueError, match='Publish all'):
            module.published_source(tmp_path)


def test_published_clean_source_binds_actual_file_bytes(tmp_path):
    (tmp_path/'tools').mkdir()
    (tmp_path/'tools/run.py').write_text('print(1)\n')
    with patch.object(module.subprocess, 'check_output', side_effect=['same', 'branch', '', 'same\trefs/heads/branch', 'tools/run.py', 'https://example.org/repo.git']):
        result = module.published_source(tmp_path)
    assert result['published_head_verified_before_execution']
    assert result['files_sha256']['tools/run.py'] == module.hashlib.sha256(b'print(1)\n').hexdigest()
