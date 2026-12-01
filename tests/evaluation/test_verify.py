import pytest

from slidemate.evaluation.verify import LectureEvidence, norm1, norm2, verify_quote


def test_normalization():
    assert norm1('  Ａ ‘Word’ “Quote” –—−  ') == 'a \'word\' "quote" ---'
    assert norm2('One, TWO—３!') == 'onetwo3'


@pytest.mark.parametrize('quote', ['A synthetic lecture explains vectors',
                                  '  “A synthetic lecture explains vectors”  ',
                                  'A synthetic\nlecture   explains vectors'])
def test_exact_and_whitespace_tier_one(quote):
    assert verify_quote(quote, 'A synthetic lecture explains vectors and matrices.') == (True, 1)


def test_tier_two_threshold():
    assert verify_quote('abcdefghijklmnopqrst!', 'abcdefghijklmnopqrst?') == (True, 2)
    assert verify_quote('abcdefghijklmnopqrs!', 'abcdefghijklmnopqrs?') == (False, None)
    assert verify_quote('abcdefghijkl', 'abcdefghijkl') == (True, 1)
    assert verify_quote('abcdefghijk', 'abcdefghijk') == (False, None)


def test_ellipsis_requires_every_part_and_reports_weakest_tier():
    evidence = LectureEvidence.from_text('abcdefghijklmnop goes here. abcdefghijklmnopqrst?')
    assert evidence.verify('abcdefghijklmnop ... abcdefghijklmnopqrst!') == (True, 2)
    assert evidence.verify('abcdefghijklmnop … abcdefghijklmnopqrst?') == (True, 1)
    assert evidence.verify('abcdefghijklmnop ... definitely absent material') == (False, None)
    assert evidence.verify('... …') == (False, None)


def test_question_only_quote_does_not_verify():
    question = 'This special statement occurs only in the question.'
    assert verify_quote(question, 'This is a synthetic lecture about matrices.') == (False, None)
