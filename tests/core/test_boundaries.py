"""The research packages never depend on the classroom product, SQLite, HTTP servers or the environment."""
import ast
import unittest
from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / 'src' / 'slidemate'
FORBIDDEN_MODULES = ('slidemate.app', 'sqlite3', 'http.server')


class BoundaryTests(unittest.TestCase):
    def check_package(self, package):
        for path in (SRC / package).rglob('*.py'):
            tree = ast.parse(path.read_text(encoding='utf-8'), filename=str(path))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    names = [a.name for a in node.names]
                elif isinstance(node, ast.ImportFrom):
                    names = [node.module or '']
                else:
                    continue
                for name in names:
                    for forbidden in FORBIDDEN_MODULES:
                        self.assertFalse(name == forbidden or name.startswith(forbidden + '.'), f'{path} imports {name}')
            for node in ast.walk(tree):
                reads_env = (isinstance(node, ast.Attribute) and node.attr == 'environ' and isinstance(node.value, ast.Name) and node.value.id == 'os') or \
                            (isinstance(node, ast.ImportFrom) and node.module == 'os' and any(a.name == 'environ' for a in node.names))
                self.assertFalse(reads_env, f'{path} reads the environment')

    def test_core_llm_and_experiments_are_isolated(self):
        for package in ('core', 'llm', 'experiments'):
            self.check_package(package)


if __name__ == '__main__':
    unittest.main()
