"""One label taxonomy for assessment outcomes, with mappings from the legacy vocabularies.

The paper (Section 3.2, Appendix B) labels a whole answer as understood, partially understood,
or showing a misconception, and marks each rubric criterion as met or missing. The research
dataset additionally allows `uncertain` as a model abstention, and the practice flows report
`nonattempt` when a submission contains no reasoning to assess.
"""
from enum import Enum


class Label(str, Enum):
    UNDERSTOOD = 'understood'
    PARTIAL = 'partial'
    MISCONCEPTION = 'misconception'
    UNCERTAIN = 'uncertain'      # abstention: the model could not judge
    NONATTEMPT = 'nonattempt'    # process outcome, never a knowledge state

    def __str__(self):
        return self.value


class CriterionStatus(str, Enum):
    MET = 'met'
    MISSING = 'missing'
    INCORRECT = 'incorrect'
    UNCERTAIN = 'uncertain'

    def __str__(self):
        return self.value


# Three-way knowledge states used by human annotators (research dataset `labels.*`).
HUMAN_LABELS = (Label.UNDERSTOOD, Label.PARTIAL, Label.MISCONCEPTION)

# Legacy vocabularies kept in the versioned prompt files and the old dataset schema.
LEGACY_LABELS = {
    'understood': Label.UNDERSTOOD, 'partial': Label.PARTIAL, 'partially understood': Label.PARTIAL,
    'misconception': Label.MISCONCEPTION, 'misunderstood': Label.MISCONCEPTION,
    'supported': Label.UNDERSTOOD,            # socratic-assessor.v1
    'uncertain': Label.UNCERTAIN, 'nonattempt': Label.NONATTEMPT,
}
LEGACY_CRITERION_STATUS = {
    'met': CriterionStatus.MET, 'correct': CriterionStatus.MET,      # learning-assess.v1 says correct
    'missing': CriterionStatus.MISSING, 'incorrect': CriterionStatus.INCORRECT,
    'uncertain': CriterionStatus.UNCERTAIN,
}
# The research dataset (and the first release) spell the third label `misunderstood`.
TO_DATASET = {Label.UNDERSTOOD: 'understood', Label.PARTIAL: 'partial', Label.MISCONCEPTION: 'misunderstood',
              Label.UNCERTAIN: 'uncertain'}
DATASET_LABELS = ('understood', 'partial', 'misunderstood')


def parse_label(value):
    """Normalise any legacy or canonical spelling; raises ValueError for unknown labels."""
    key = str(value).strip().lower()
    if key not in LEGACY_LABELS:
        raise ValueError(f'Unknown assessment label: {value!r}')
    return LEGACY_LABELS[key]


def to_dataset_label(value):
    """Any label spelling → the dataset spelling; unknown strings pass through unchanged, None stays None."""
    if value is None:
        return None
    try:
        return TO_DATASET.get(parse_label(value), str(value))
    except ValueError:
        return str(value)


def parse_criterion_status(value):
    key = str(value).strip().lower()
    if key not in LEGACY_CRITERION_STATUS:
        raise ValueError(f'Unknown criterion status: {value!r}')
    return LEGACY_CRITERION_STATUS[key]


def aggregate_criteria(statuses):
    """Whole-answer label from per-criterion statuses (classroom/learning.py rule, unchanged).

    uncertain if any criterion is uncertain; understood if all are met; misconception if any is
    incorrect; otherwise partial.
    """
    statuses = [parse_criterion_status(s) if not isinstance(s, CriterionStatus) else s for s in statuses]
    if not statuses:
        raise ValueError('At least one criterion is required')
    if any(s is CriterionStatus.UNCERTAIN for s in statuses):
        return Label.UNCERTAIN
    if all(s is CriterionStatus.MET for s in statuses):
        return Label.UNDERSTOOD
    if any(s is CriterionStatus.INCORRECT for s in statuses):
        return Label.MISCONCEPTION
    return Label.PARTIAL
