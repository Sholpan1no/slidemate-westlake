import importlib.util
from pathlib import Path
from unittest.mock import patch
import tempfile
import unittest

spec = importlib.util.spec_from_file_location('research_provenance', Path(__file__).parents[2]/'tools/research_provenance.py')
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class PublishedSourceTests(unittest.TestCase):
    def test_unpublished_commit_cannot_start_acquisition(self):
        with tempfile.TemporaryDirectory() as path, patch.object(module.subprocess, 'check_output', side_effect=['local', 'branch', '', 'remote\trefs/heads/branch']):
            with self.assertRaisesRegex(ValueError, 'not the published'):
                module.published_source(path)

    def test_dirty_source_cannot_start_acquisition(self):
        with tempfile.TemporaryDirectory() as path, patch.object(module.subprocess, 'check_output', side_effect=['local', 'branch', ' M tools/run.py']):
            with self.assertRaisesRegex(ValueError, 'Publish all'):
                module.published_source(path)

    def test_published_clean_source_binds_actual_file_bytes(self):
        with tempfile.TemporaryDirectory() as path:
            root = Path(path)
            (root/'tools').mkdir()
            (root/'tools/run.py').write_text('print(1)\n')
            with patch.object(module.subprocess, 'check_output', side_effect=['same', 'branch', '', 'same\trefs/heads/branch', 'tools/run.py', 'https://example.org/repo.git']):
                result = module.published_source(root)
            self.assertTrue(result['published_head_verified_before_execution'])
            self.assertEqual(result['files_sha256']['tools/run.py'], module.hashlib.sha256(b'print(1)\n').hexdigest())


if __name__ == '__main__':
    unittest.main()
