"""Read the frozen evaluation protocol without transforming its prompt bytes."""
import hashlib
import json
from importlib.resources import files


def _bytes(name):
    return files('slidemate.evaluation').joinpath(name).read_bytes()


RUBRIC = json.loads(_bytes('rubric.json'))
DIMENSIONS = {name: list(value['checks']) for name, value in RUBRIC['dimensions'].items()}
CHECK_IDS = tuple(check for checks in DIMENSIONS.values() for check in checks)
GROUNDING_IDS = ('G1', 'G2')
FORM_KEYS = GROUNDING_IDS + CHECK_IDS + ('BLOOM',)
SEVERITY = {check: severity for dim in RUBRIC['dimensions'].values() for check, severity in dim['checks'].items()}
BLOOM_LEVELS = tuple(RUBRIC['bloom']['levels'])
APPLY_PLUS = tuple(RUBRIC['bloom']['apply_plus'])
BLOOM_ALIASES = dict(RUBRIC['bloom']['aliases'])
FAILED_SLOT = dict(RUBRIC['failed_slot'])


def prompt_text():
    return _bytes('prompts/judge.v1.txt').decode('utf-8')


def prompt_sha256():
    return hashlib.sha256(_bytes('prompts/judge.v1.txt')).hexdigest()


def rubric_sha256():
    return hashlib.sha256(_bytes('rubric.json')).hexdigest()
