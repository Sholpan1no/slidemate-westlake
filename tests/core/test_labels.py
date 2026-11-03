import unittest

from slidemate.core.labels import CriterionStatus, Label, aggregate_criteria, parse_criterion_status, parse_label


class LabelTests(unittest.TestCase):
    def test_legacy_spellings_map_to_one_taxonomy(self):
        self.assertIs(parse_label('misunderstood'), Label.MISCONCEPTION)
        self.assertIs(parse_label('supported'), Label.UNDERSTOOD)
        self.assertIs(parse_label('partially understood'), Label.PARTIAL)
        self.assertIs(parse_criterion_status('correct'), CriterionStatus.MET)
        with self.assertRaises(ValueError):
            parse_label('great')

    def test_aggregation_rule_matches_the_classroom_rule(self):
        self.assertIs(aggregate_criteria(['met', 'met']), Label.UNDERSTOOD)
        self.assertIs(aggregate_criteria(['met', 'missing']), Label.PARTIAL)
        self.assertIs(aggregate_criteria(['met', 'incorrect']), Label.MISCONCEPTION)
        self.assertIs(aggregate_criteria(['incorrect', 'uncertain']), Label.UNCERTAIN)
        with self.assertRaises(ValueError):
            aggregate_criteria([])


if __name__ == '__main__':
    unittest.main()
