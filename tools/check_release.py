"""Check source/wheel boundaries without printing any matching secret contents."""
import json
from pathlib import Path
import re
import subprocess
import zipfile

ROOT = Path(__file__).resolve().parents[1]


def main():
    tracked = subprocess.check_output(['git', 'ls-files', '-z'], cwd=ROOT).decode().rstrip('\0').split('\0')
    forbidden = ('.sqlite3', '.db', '.pdf', '.zip', '.pyc')
    # This intentionally versioned research report is not an application asset.
    # Keep all other generated PDFs forbidden, including every PDF in the wheel.
    research_reports = {'advisor-progress-report-20261202/main.pdf'}
    for name in tracked:
        assert name in research_reports or not name.endswith(forbidden), f'Private/generated artifact tracked: {name}'
        assert not any(part in name.split('/') for part in ('node_modules', '__pycache__', '.venv', 'private-lectures')), name
        assert Path(name).name not in ('.env', 'demo-access.json', 'courses.local.json'), name
        path = ROOT / name
        if path.suffix in ('.py', '.js', '.cjs', '.json', '.md', '.toml', '.txt', '.html', '.yml'):
            text = path.read_text(encoding='utf-8')
            assert not re.search(r'(?:gh[pousr]_[A-Za-z0-9]{30,}|sk-(?:proj-)?[A-Za-z0-9_-]{40,})', text), f'Possible credential: {name}'
            assert ('/' + 'Users/') not in text and ('10.21.' + '3.45') not in text, f'Machine-specific content: {name}'
    web = ROOT / 'src/slidemate/app/web'
    courses = json.loads((web / 'assets/courses.json').read_text())
    assert len(courses) == 4
    assert sum(len(c['lectures']) for c in courses) == 7
    assert all(not l.get('source') for c in courses for l in c['lectures'])
    for html in web.glob('*.html'):
        for ref in re.findall(r'(?:src|href)=["\'](assets/[^"\'#?]+)', html.read_text()):
            assert (web / ref).is_file(), f'Missing asset in {html.name}: {ref}'
    wheels = list((ROOT / 'dist').glob('*.whl'))
    assert wheels, 'Build the wheel first: python -m pip wheel --no-deps . -w dist'
    for wheel in wheels:
        with zipfile.ZipFile(wheel) as archive:
            names = archive.namelist()
            for required in ('slidemate/app/web/student.html', 'slidemate/app/web/deck.html',
                             'slidemate/app/web/assets/vendor/inter/OFL.txt', 'slidemate/core/prompts/manifest.json'):
                assert required in names, f'Missing wheel resource: {required}'
            assert not any('private-lectures/' in n or n.endswith(('.sqlite3', '.pdf', 'courses.local.json')) for n in names)
    print(f'Release checks passed: {len(tracked)} tracked files, four courses/seven lectures, wheel assets and private boundaries.')


if __name__ == '__main__':
    main()
