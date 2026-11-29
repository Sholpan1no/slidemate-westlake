import unittest
from dataclasses import replace
from pathlib import Path

try:
    from core.support import ScriptedProvider, request_data
except ImportError:  # unittest discovery from the repository root
    from tests.core.support import ScriptedProvider, request_data
from slidemate.core.errors import ModelOutputError
from slidemate.core.types import ImageRef
from slidemate.experiments.baselines import bloom_cot, generate_baseline, notebooklm, plain_llm
from slidemate.experiments.evalset import load_lecture

FIXTURE = Path(__file__).resolve().parents[1] / 'fixtures' / 'decks' / 'demo'


def plain(request):
    count = request_data(request)['count']
    return {'tasks': [{'question': f'Question {i}?'} for i in range(count)]}


def cot(request):
    data = request_data(request)
    return {'tasks': [{'reasoning': 'The lecture defines the concept. Recall it in the question.', 'bloom': level, 'question': f'Q{i}?'} for i, level in enumerate(data['levels'])]}


class BaselineTests(unittest.TestCase):
    def setUp(self):
        self.lecture = load_lecture(FIXTURE)

    def test_plain_and_bloom_cot(self):
        provider = ScriptedProvider({'baseline_plain': plain, 'baseline_bloom_cot': cot})
        tasks = plain_llm(self.lecture, provider, count=4)
        self.assertEqual(len(tasks), 4)
        self.assertEqual(tasks[0].kind.value, 'open')
        self.assertEqual(tasks[0].reference_answer, '')
        tasks = bloom_cot(self.lecture, provider, count=4, levels=['apply', 'analyze', 'apply', 'analyze'])
        self.assertEqual([t.bloom for t, reasoning in tasks], ['apply', 'analyze', 'apply', 'analyze'])
        self.assertTrue(all(reasoning for task, reasoning in tasks))
        self.assertTrue(all(not task.reference_answer for task, reasoning in tasks))
        bad_cot = ScriptedProvider({'baseline_bloom_cot': {'tasks': [{'bloom': 'apply', 'reasoning': 'x', 'question': 'Q?', 'reference_answer': 'A'}]}})
        with self.assertRaises(ModelOutputError):
            bloom_cot(self.lecture, bad_cot, count=1, levels=['apply'])
        bad = ScriptedProvider({'baseline_plain': {'tasks': []}})
        with self.assertRaises(ModelOutputError):
            plain_llm(self.lecture, bad, count=2, retries=0)

    def test_plain_image_input_requires_and_attaches_every_page(self):
        provider = ScriptedProvider({'baseline_plain': plain})
        with self.assertRaisesRegex(ValueError, 'every lecture page'):
            plain_llm(self.lecture, provider, count=1, include_images=True)
        self.assertEqual(provider.calls, [])
        image = ImageRef.from_bytes(b'image', 'image/png')
        slides = tuple(replace(slide, image=image) for slide in self.lecture.deck.slides)
        tasks = plain_llm(self.lecture, provider, count=1, slides=slides, include_images=True, retries=0)
        self.assertEqual(len(tasks), 1)
        self.assertEqual(len(provider.calls[0].messages[0].images), len(slides))

    def test_notebooklm_import_and_retired_autoslides_baseline(self):
        tasks = notebooklm(self.lecture)
        self.assertEqual(len(tasks), 2)
        self.assertEqual(tasks[0].kind.value, 'mcq')
        self.assertEqual(tasks[0].concept_id, 'proj')
        self.assertEqual(len(notebooklm(self.lecture, per_concept=1)), 2)
        with self.assertRaisesRegex(ValueError, 'retired question-generation baseline'):
            generate_baseline('autoslides_prompt', self.lecture, ScriptedProvider({}), count=2)
        with self.assertRaises(ValueError):
            generate_baseline('unknown', self.lecture, ScriptedProvider({}), count=2)


if __name__ == '__main__':
    unittest.main()
