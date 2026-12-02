from slidemate.app.practice.lecture import AUTHORING_MAX_TOKENS


def test_lecture_authoring_has_room_for_complete_grounded_json():
    assert AUTHORING_MAX_TOKENS == 12000
