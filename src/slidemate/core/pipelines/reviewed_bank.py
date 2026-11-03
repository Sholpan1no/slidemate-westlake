"""The app's legacy reviewed bank (learning-extract / learning-assess prompts) on top of a Provider."""
from ..agents import assessor, extractor
from ..agents.base import JSON_PARAMS, call_json
from ..errors import ModelOutputError
from ..prompts import DEFAULT_PROMPTS


def extract_concepts(slides, provider, *, language='en', prompts=DEFAULT_PROMPTS, params=JSON_PARAMS, retries=1):
    """Draft reviewed-bank concepts from the app's slide dicts; returns validated concept dicts."""
    request = extractor.build_request(slides, language=language, prompts=prompts, params=params)
    responses, last = [], None
    for attempt in range(retries + 1):
        response = provider.complete(request)
        responses.append(response)
        try:
            return extractor.parse(response.text, slides)
        except ModelOutputError as exc:
            last = exc
    raise last


def assess_attempt(task, answer, provider, *, language='en', prompts=DEFAULT_PROMPTS, params=JSON_PARAMS, retries=1):
    """Score one attempt against the reviewed criteria; returns (feedback, state) as the app expects."""
    request = assessor.build_legacy_request(task, answer, language=language, prompts=prompts, params=params)
    last = None
    for attempt in range(retries + 1):
        response = provider.complete(request)
        try:
            return assessor.parse_legacy_checks(response.text, task, answer)
        except ModelOutputError as exc:
            last = exc
    raise last
