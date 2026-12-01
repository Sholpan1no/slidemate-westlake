import json
from slidemate.evaluation import rubric


def test_form_keys_match_output_order():
    output = rubric.prompt_text().split('\nOUTPUT\n', 1)[1]
    obj = json.loads(output[output.index('{'):])
    assert tuple(obj) == rubric.FORM_KEYS
    assert len(rubric.CHECK_IDS) == 16
    for check in rubric.CHECK_IDS:
        assert check in rubric.prompt_text().split('\nOUTPUT\n')[0]


def test_frozen_hashes():
    assert rubric.prompt_sha256() == 'f3f575ec7314913fc03627265e8cf2342010e55904ebc1fdc3ee13b4c57fe0b1'
    assert rubric.rubric_sha256() == 'f3a419358ecf4da1c162f9dee7ca52835a56e979eb0da4ddbd92d1b85b6da9b5'
