"""Recovery must preserve source slot identity and successful work on later failures."""
import importlib.util
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from slidemate.core.types import AuthoredItem
from slidemate.llm.base import ProviderError


spec = importlib.util.spec_from_file_location('goal_generator', Path(__file__).parents[2] / 'tools/generate_goal_candidates.py')
generator = importlib.util.module_from_spec(spec)
spec.loader.exec_module(generator)


def generate(outcomes, indices=(1, 2)):
    stages = []
    cell = {'goal_id': 'goal', 'goal_type': 'explain'}
    deck = SimpleNamespace(language='en')
    with patch.object(generator, 'make_concept', return_value=object()), patch.object(generator, 'slides_for', return_value=[]), patch.object(generator, 'author_unit', side_effect=outcomes) as author:
        result = generator.generated_tasks('slidemate', deck, cell, None, None, 1, stages, indices)
    return result, stages, author


def test_invalid_first_question_does_not_renumber_second():
    task = object()
    result, stages, _ = generate([[AuthoredItem('c', 1, None, status='invalid', error='evidence invalid')], [AuthoredItem('c', 1, task)]])
    assert result == {2: task}
    assert stages[0]['errors'] == ['evidence invalid']


def test_second_transport_failure_preserves_first_question():
    task = object()
    result, stages, _ = generate([[AuthoredItem('c', 1, task)], ProviderError('timeout')])
    assert result == {1: task}
    assert stages[-1]['status'] == 'failed'


def test_recovery_requests_only_selected_kind_and_keeps_its_index():
    task = object()
    result, _, author = generate([[AuthoredItem('c', 1, task)]], (2,))
    assert result == {2: task}
    assert author.call_count == 1
    assert author.call_args.args[4].kinds == ('apply',)


def test_critic_flagged_question_is_retained_with_visible_status():
    task = SimpleNamespace(critique='The reference answer contradicts the slide.')
    result, stages, _ = generate([[AuthoredItem('c', 1, task, status='flagged')]], (1,))
    assert result == {1: task}
    assert stages[-1]['status'] == 'flagged'
    assert stages[-1]['critic_feedback'] == [task.critique]
