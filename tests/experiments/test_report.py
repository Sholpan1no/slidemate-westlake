import unittest

from slidemate.experiments.report import compare, markdown_table, render


class ReportTests(unittest.TestCase):
    def test_render_includes_tables_and_call_summary(self):
        metrics = {'pipeline': 'authoring', 'rows': 6, 'errors': 0,
                   'calls': {'calls': 9, 'cached': 2, 'errors': 0, 'usage': {'prompt_tokens': 90, 'completion_tokens': 45}, 'latency_ms': {'p50': 1, 'p95': 2}, 'cost_usd_estimate': 0.0},
                   'authoring': {'conditions': {'full': {'coverage': 0.5, 'support_rate': 1.0, 'contradiction_rate': 0.0, 'apply_or_above': 1.0, 'rating_mean': 4.2, 'win_rate': None, 'flagged_rate': 0.0, 'questions': 6,
                                                            'ci': {'coverage': {'low': 0.4, 'high': 0.6}}}}}}
        text = render(metrics, {'experiment': 'ci_mock', 'run_id': 'r1', 'status': 'complete', 'git': {'commit': 'abcdef1234', 'dirty': True}})
        self.assertIn('# ci_mock — r1', text)
        self.assertIn('| full | 50.0 [40.0, 60.0] | 100.0', text)
        self.assertIn('(dirty)', text)
        self.assertIn('Model calls: 9 (2 cached', text)

    def test_markdown_table_handles_missing_values(self):
        table = markdown_table({'a': {'x': None}}, (('x', 'X', True),), title='T')
        self.assertIn('| a | -- |', table)
        self.assertEqual(compare([]), 'No metrics found.\n')


if __name__ == '__main__':
    unittest.main()
