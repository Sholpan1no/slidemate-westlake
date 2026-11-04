"""Test orchestration; existing Node browser checks remain intact."""
import importlib.util
from pathlib import Path
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
from urllib.request import urlopen

from ..paths import PROJECT_ROOT
from ..cli import child_environment


def run_tests(suite):
    root=PROJECT_ROOT
    if not (root/'tests').is_dir():raise ValueError('Run tests from an editable source checkout')
    env=child_environment()
    # Tests never inherit operator credentials, campus sessions or private state.
    for key in list(env):
        if key.startswith('UNIVERSITY_') or key in ('OPENAI_API_KEY', 'TEACHER_PASSWORD',
                'WORKSPACE_AUTH_DB', 'LEARNING_STUDY_APPROVAL', 'LEARNING_STUDY_INFO'):
            env.pop(key, None)
    env.update(PPT_AI_MODE='operator')
    if suite in ('unit','python','all'):
        # A test run must not load the user's private model configuration.
        with tempfile.TemporaryDirectory(prefix='westlake-tests-') as tmp:
            env.update(PPT_CONFIG_PATH=str(Path(tmp)/'absent.json'),CLASSROOM_DATA_DIR=str(Path(tmp)/'classroom'),
                       PPT_WEB_ROOT=str(root/'src'/'slidemate'/'app'/'web'),PPT_DECK='deck.html',HOST='127.0.0.1',
                       WORKSPACE_AUTH_DB=str(Path(tmp)/'accounts.sqlite3'),
                       ALLOWED_HOSTS='localhost,127.0.0.1,::1',ALLOWED_NETWORKS='127.0.0.0/8,::1/128')
            env.pop('OPENAI_API_KEY',None)
            # pytest runs the unittest-style suites unchanged; fall back to unittest when it is not installed.
            if importlib.util.find_spec('pytest'):runner=[sys.executable,'-m','pytest','-q','tests']
            else:runner=[sys.executable,'-m','unittest','discover','-s','tests','-p','test_*.py']
            code=subprocess.call(runner,cwd=root,env=env)
        if code:return code
    if suite=='python':return 0
    node=shutil.which('node')
    if not node:raise ValueError('Node.js is required for the existing frontend checks; use --suite python for Python only')
    if suite in ('unit','all'):
        frontend=sorted(str(p.relative_to(root)) for p in (root/'tests'/'frontend').glob('*.test.mjs'))
        code=subprocess.call([node,'--test','tests/browser/test_archive.cjs','tests/browser/test_i18n.cjs','tests/browser/test_eigen_geometry.cjs',*frontend],cwd=root,env=env)
        if code:return code
    if suite in ('browser','all'):
        return run_browser_tests(node,env)
    return 0


def run_browser_tests(node,env):
    root=PROJECT_ROOT
    with tempfile.TemporaryDirectory(prefix='westlake-browser-') as tmp:
        env=env.copy();password=secrets.token_urlsafe(24)
        env.update(PPT_CONFIG_PATH=str(Path(tmp)/'absent.json'),CLASSROOM_DATA_DIR=str(Path(tmp)/'classroom'),
                   PPT_WEB_ROOT=str(root/'src'/'slidemate'/'app'/'web'),PPT_DECK='deck.html',TEACHER_PASSWORD=password,
                   HOST='127.0.0.1',PORT='0',ALLOWED_HOSTS='localhost,127.0.0.1,::1',ALLOWED_NETWORKS='127.0.0.0/8,::1/128')
        env.pop('OPENAI_API_KEY',None)
        log_path=Path(tmp)/'server.log'
        with log_path.open('w') as log:
            server=subprocess.Popen([sys.executable,'-m','slidemate','serve'],cwd=root,env=env,stdout=log,stderr=log)
            try:
                base=None
                for _ in range(100):
                    if server.poll() is not None:raise ValueError('Isolated browser-test server did not start')
                    for line in log_path.read_text().splitlines():
                        if line.startswith('Westlake HTML presentation: '):base=line.split(': ',1)[1]
                    if base:break
                    time.sleep(.05)
                if not base:raise ValueError('Timed out starting browser-test server')
                with urlopen(base+'/api/health',timeout=5) as response:response.read()
                for prefix,name in [('REGION','region'),('HIGHLIGHTS','highlights'),('PERSONAL_SLIDES','personal_slides'),('IMPROVEMENT','improvements')]:
                    env[prefix+'_TEST_URL']=base+'/' if prefix in ('REGION','PERSONAL_SLIDES') else base
                    env[prefix+'_TEST_OUTPUT']=str(root/'results/browser'/name)
                env['IMPROVEMENT_TEST_PASSWORD']=password
                env['PRESENTATION_TEST_URL']=base+'/'
                for name in ('presentation_browser','presentation_served','region','highlights','personal_slides','improvements'):
                    code=subprocess.call([node,f'tests/browser/test_{name}.cjs'],cwd=root,env=env)
                    if code:return code
                return 0
            finally:
                server.terminate()
                try:server.wait(timeout=5)
                except subprocess.TimeoutExpired:server.kill();server.wait()
