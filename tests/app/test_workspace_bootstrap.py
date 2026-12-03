"""The public bootstrap is isolated, idempotent and usable without provider keys."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from urllib.request import Request, build_opener, HTTPCookieProcessor, urlopen


class WorkspaceBootstrapTests(unittest.TestCase):
    def test_bootstrap_isolates_credentials_and_retains_private_state(self):
        with tempfile.TemporaryDirectory(prefix='slidemate-bootstrap-') as tmp:
            private = Path(tmp) / 'private'
            env = dict(os.environ, OPENAI_API_KEY='synthetic-operator-sentinel',
                       PPT_AI_MODE='operator', UNIVERSITY_PUBLIC_ORIGIN='https://invalid.example')
            access_before = None
            for _ in range(2):
                proc = subprocess.Popen([sys.executable, '-u', '-m', 'slidemate', 'demo',
                                         'workspace', '--port', '0', '--data-dir', str(private)],
                                        env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
                try:
                    for _ in range(10):
                        line = proc.stdout.readline()
                        if not line:
                            self.fail('Bootstrap exited before readiness: ' + proc.stderr.read())
                        if line.startswith('Westlake HTML presentation: '):
                            base = line.strip().split(': ', 1)[1]
                            break
                    else:
                        self.fail('Missing readiness URL')
                    with urlopen(base + '/api/health') as response:
                        self.assertFalse(json.load(response)['configured'])
                    with urlopen(base + '/api/university/status') as response:
                        state = json.load(response)
                        self.assertFalse(state['required'])
                        self.assertFalse(state['configured'])
                        self.assertEqual(state['models'], [])
                        self.assertFalse(state['connected'])
                    access = private / 'demo-access.json'
                    self.assertEqual(access.stat().st_mode & 0o777, 0o600)
                    if access_before is not None:
                        self.assertEqual(access.read_bytes(), access_before)
                    access_before = access.read_bytes()
                    credentials = json.loads(access_before)
                    self.assertEqual(credentials['student_password'], 'DEMO2026')
                    client = build_opener(HTTPCookieProcessor())
                    request = Request(base + '/api/auth/login', method='POST',
                                      data=json.dumps({'id': 'DEMO2026', 'password': 'DEMO2026'}).encode(),
                                      headers={'Content-Type': 'application/json', 'Origin': base})
                    with client.open(request) as response:
                        self.assertEqual(response.status, 200)
                    with client.open(base + '/api/courses') as response:
                        self.assertEqual(len(json.load(response)['courses']), 4)
                finally:
                    proc.terminate()
                    proc.communicate(timeout=10)
