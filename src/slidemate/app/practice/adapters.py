"""Bridges between the HTTP app and the research core: a Provider per request, error translation."""
import time
from dataclasses import replace
from contextlib import contextmanager

from slidemate.core.errors import CoreError, InputError, ModelOutputError, PolicyError, PromptIntegrityError, UnusableSourceError
from slidemate.llm.base import ProviderError, Response
from slidemate.llm.responses import ResponsesProvider
from slidemate.llm.openai_compat import OpenAICompatProvider

from ..classroom.state import ClassroomError
from ..config import api_key, api_kind, app_images, app_thinking, app_timeout_seconds, settings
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
    """One server-side provider for all users; no browser credential is involved."""
    current = settings()
    key = api_key()
    if not key:
        raise ClassroomError(503, 'SlideMate AI is temporarily unavailable. Please contact the instructor. / 小西 AI 暂不可用，请联系教师。')
    kind = api_kind()
    thinking = 'default'
    images = 'provider_default'
    if kind == 'openai_compat':
        from ..llm.hpc_direct import direct_opener
        thinking = app_thinking()
        images = app_images()
        extra = ({'reasoning_effort': 'none'} if thinking == 'disabled' else
                 {'thinking': {'type': 'enabled'}} if thinking == 'enabled' else None)
        provider = OpenAICompatProvider(current.api_base, current.model, key, timeout_s=app_timeout_seconds(),
                                        opener=direct_opener(current.api_base),
                                        text_only=images != 'enabled', supports_json_mode=False,
                                        extra_body=extra)
    else:
        provider = ResponsesProvider(current.api_base, current.model, key, timeout_s=90)
    return ServerProvider(provider, key, thinking=thinking, images=images)


class ServerProvider:
    """Keep accidental provider echoes of the server credential out of public responses."""
    def __init__(self, provider, key, *, thinking='default', images='provider_default'):
        self.provider, self._key, self.name = provider, key, provider.name
        self._thinking = thinking if thinking in ('default', 'disabled', 'enabled') else 'default'
        self._images = images if images in ('disabled', 'enabled', 'provider_default') else 'disabled'

    def complete(self, request):
        response = self.provider.complete(request)
        return replace(response, text=response.text.replace(self._key, '[redacted]'), raw=None)

    def describe(self):
        control = {'default': 'provider_default', 'disabled': 'reasoning_effort:none',
                   'enabled': 'thinking.type:enabled'}[self._thinking]
        return {**self.provider.describe(), 'app_thinking': self._thinking, 'app_thinking_control': control,
                'app_images': self._images}

    def health(self, timeout_s=0.0):
        return self.provider.health(timeout_s)


def provider_for_current_request():
    """University session when a student is bound to this request, else the operator provider."""
    student = university.CURRENT.get()
    return UniversityProvider(student) if university.enabled() and student is not None else operator_provider()
