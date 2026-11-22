"""Verify published, unchanged research code before starting a new acquisition."""
import hashlib
from pathlib import Path
import platform
import subprocess


def published_source(root):
    root = Path(root).resolve()
    def git(*args):
        return subprocess.check_output(['git', '-C', str(root), *args], text=True).strip()
    commit = git('rev-parse', 'HEAD')
    branch = git('symbolic-ref', '--short', 'HEAD')
    if git('status', '--porcelain', '--untracked-files=all', '--', 'src', 'tools'):
        raise ValueError('Publish all source/tool changes before acquisition')
    remote = git('ls-remote', '--exit-code', 'origin', 'refs/heads/' + branch)
    if remote.split()[0] != commit:
        raise ValueError('Current source commit is not the published branch head')
    files = git('ls-files', 'src', 'tools').splitlines()
    return {'commit': commit, 'branch': branch, 'remote': git('remote', 'get-url', 'origin'),
            'published_head_verified_before_execution': True,
            'tracked_source_clean': True, 'python_version': platform.python_version(),
            'files_sha256': {p: hashlib.sha256((root/p).read_bytes()).hexdigest() for p in files}}
