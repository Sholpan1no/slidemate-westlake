"""Repository and data locations.

A source checkout is detected from pyproject.toml. Installed wheels rely on the
SLIDEMATE_REPO_ROOT / SLIDEMATE_DATA / SLIDEMATE_RESULTS / SLIDEMATE_CACHE overrides.
"""
from functools import lru_cache
import os
from pathlib import Path


def _find_root(start):
    for candidate in (start, *start.parents):
        marker = candidate / 'pyproject.toml'
        if marker.is_file() and 'slidemate-westlake' in marker.read_text(encoding='utf-8', errors='ignore'):
            return candidate
    return None


@lru_cache(maxsize=1)
def repo_root():
    override = os.environ.get('SLIDEMATE_REPO_ROOT')
    if override:
        return Path(override).expanduser().resolve()
    return _find_root(Path(__file__).resolve()) or _find_root(Path.cwd())


PROJECT_ROOT = repo_root() or Path(__file__).resolve().parents[2]


def _directory(variable, default):
    return Path(os.environ.get(variable, str(default))).expanduser().resolve()


def data_dir():
    return _directory('SLIDEMATE_DATA', PROJECT_ROOT / 'data')


def results_dir():
    return _directory('SLIDEMATE_RESULTS', PROJECT_ROOT / 'results')


def cache_dir():
    return _directory('SLIDEMATE_CACHE', PROJECT_ROOT / 'cache')
