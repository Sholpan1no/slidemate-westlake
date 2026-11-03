"""The app's legacy reviewed bank (learning-extract / learning-assess prompts) on top of a Provider."""
from ..agents import assessor, extractor
from ..agents.base import JSON_PARAMS
from ..errors import ModelOutputError
from ..prompts import DEFAULT_PROMPTS


def _ask(provider, request, parse_text, retries):
    """Call once plus `retries` re-asks while the legacy text parser rejects the contract."""
    last = None
    for _ in range(retries + 1):
        try:
            return parse_text(provider.complete(request).text)
        except ModelOutputError as exc:
            last = exc
    raise last


def extract_concepts(slides, provider, *, language='en', prompts=DEFAULT_PROMPTS, params=JSON_PARAMS, retries=1):
    """Draft reviewed-bank concepts from the app's slide dicts; returns validated concept dicts."""
    request = extractor.build_request(slides, language=language, prompts=prompts, params=params)
    return _ask(provider, request, lambda text: extractor.parse(text, slides), retries)


def assess_attempt(task, answer, provider, *, language='en', prompts=DEFAULT_PROMPTS, params=JSON_PARAMS, retries=1):
    """Score one attempt against the reviewed criteria; returns (feedback, state) as the app expects."""
    request = assessor.build_legacy_request(task, answer, language=language, prompts=prompts, params=params)
    return _ask(provider, request, lambda text: assessor.parse_legacy_checks(text, task, answer), retries)
