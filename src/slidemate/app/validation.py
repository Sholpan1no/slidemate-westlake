"""ClassroomError-raising wrappers around the core validators (messages unchanged for the UI)."""
from slidemate.core import validation as core
from slidemate.core.errors import InputError, ModelOutputError

from slidemate.app.classroom.state import ClassroomError


def field(value, limit):
    try:
        return core.field(value, limit)
    except InputError:
        raise ClassroomError(400, 'Invalid draft content / 草稿内容无效') from None


def parse_json(answer):
    try:
        return core.parse_json(answer)
    except ModelOutputError:
        raise ClassroomError(502, 'AI returned an invalid draft; please retry / AI 草稿格式无效，请重试') from None
