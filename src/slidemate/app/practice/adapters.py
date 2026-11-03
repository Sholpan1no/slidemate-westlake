"""Bridges between the HTTP app and the research core: a Provider per request, error translation."""
import time
from contextlib import contextmanager

from slidemate.core.errors import CoreError, InputError, ModelOutputError, PolicyError, PromptIntegrityError, UnusableSourceError
from slidemate.llm.base import ProviderError, Response
from slidemate.llm.responses import ResponsesProvider

from ..classroom.state import ClassroomError
from ..config import api_key, settings
from ..llm import university

HTTP_STATUS = ((InputError, 400), (PolicyError, 409), (UnusableSourceError, 422), (ModelOutputError, 502),
               (PromptIntegrityError, 500), (ProviderError, 502))


@contextmanager
def translate_errors():
    """Map core/provider errors to ClassroomError with the HTTP code the routes already handle."""
    try:
        yield
    except ClassroomError:
        raise
    except (CoreError, ProviderError) as exc:
        code = next((status for kind, status in HTTP_STATUS if isinstance(exc, kind)), 502)
        raise ClassroomError(code, exc.message) from exc


class UniversityProvider:
    """A student's own campus connection as a Provider (text only; credentials stay in memory)."""
    name = 'university'

    def __init__(self, student):
        self.student = student

    def complete(self, request):
        if request.has_images():
            university.fail(422, 'images_unverified', 'Image requests are disabled until separately verified. / 图片请求尚未单独验证，已禁用。')
        messages = [{'role': 'system', 'content': request.system}] if request.system else []
        messages += [{'role': m.role, 'content': m.text} for m in request.messages]
        body = {'model': self.student.model, 'messages': messages, 'stream': False}
        if request.params.max_tokens:
            body['max_tokens'] = request.params.max_tokens
        start = time.monotonic()
        answer, model = university.upstream(self.student, body)
        return Response(text=answer, model=model, latency_ms=int((time.monotonic() - start) * 1000))

    def health(self, timeout_s=0.0):
        return True

    def describe(self):
        return {'kind': 'university', 'model': self.student.model}


def operator_provider():
    """The maintainer's configured Responses endpoint (OPENAI_API_BASE / OPENAI_MODEL / OPENAI_API_KEY)."""
    current = settings()
    return ResponsesProvider(current.api_base, current.model, api_key(), timeout_s=90)


def provider_for_current_request():
    """University session when a student is bound to this request, else the operator provider."""
    student = university.CURRENT.get()
    return UniversityProvider(student) if student is not None else operator_provider()
