"""Shared request construction, JSON calling with bounded retries, and slide payloads."""
import json
from dataclasses import replace

from slidemate.llm.base import GenerationParams, Message, Request

from ..errors import ModelOutputError
from ..validation import parse_json

JSON_PARAMS = GenerationParams(temperature=0.0, json_mode=True)


def slide_payload(slide, *, limit=10000):
    """The JSON view of a slide that prompts receive (text, notes and transcript, bounded)."""
    return {'page': slide.page, 'title': slide.title[:200], 'text': slide.text[:limit],
            'notes': slide.notes[:limit // 2], 'transcript': slide.transcript[:limit]}


def slides_payload(slides, *, limit=10000):
    return [slide_payload(s, limit=limit) for s in slides]


def images_for(slides, *, enabled, limit=3):
    """Slide images to attach when multimodal input is enabled (at most `limit`, in page order)."""
    if not enabled:
        return ()
    return tuple(s.image for s in slides if s.image is not None)[:limit]


def json_request(system, data, *, tag, params=JSON_PARAMS, images=()):
    """System prompt + one user message carrying the JSON data (and optional images)."""
    return Request(system=system, params=params, tag=tag,
                   messages=(Message('user', json.dumps(data, ensure_ascii=False), tuple(images)),))


def call_json(provider, request, *, parse=None, retries=1, repair_feedback=False):
    """Call the provider and parse a JSON object; re-ask up to `retries` times on contract failures.

    `parse(data) -> value` may raise ModelOutputError to trigger a retry. Returns (value, responses).
    """
    responses, last = [], None
    for attempt in range(retries + 1):
        retry_request = request
        if attempt:
            retry_request = replace(request.with_params(seed=_bump_seed(request, attempt)),
                                    messages=request.messages + (
                Message('assistant', responses[-1].text),
                Message('user', 'Your previous JSON failed validation: ' + last.message +
                        '\nReturn the complete corrected JSON using the same source, goals and task requirements. '
                        'Evidence quotations must be copied from the supplied textual text/notes/transcript, '
                        'not transcribed from an image. Images may still support reasoning, but do not invent '
                        'textual quotations or substitute irrelevant citations to pass validation. '
                        'Use a relevant textual span on an appropriate supplied page.')))
        if attempt and repair_feedback:
            retry_request = replace(request.with_params(seed=_bump_seed(request, attempt)),
                                    messages=request.messages + (Message('user',
                                        'The previous JSON failed validation: ' + last.message[:600] +
                                        '\nReturn a complete corrected JSON object using the original source.'),))
        response = provider.complete(retry_request)
        responses.append(response)
        try:
            data = parse_json(response.text)
            return (parse(data) if parse else data), responses
        except ModelOutputError as exc:
            last = exc
    raise ModelOutputError(f'{last.message} (after {retries + 1} attempts)') from last


def _bump_seed(request, attempt):
    seed = request.params.seed
    return None if seed is None else seed + attempt


def call_json_staged(provider, request, stages, *, parse=None, retries=1, note=None, repair_feedback=False):
    """call_json plus one stage-summary record appended to `stages` (a list, or None to skip).

    `note` adds keys to the record: a dict, or a callable of the parsed value.
    """
    try:
        value, responses = call_json(provider, request, parse=parse, retries=retries, repair_feedback=repair_feedback)
    except ModelOutputError as exc:
        if stages is not None:
            stages.append({'tag': request.tag, 'calls': retries + 1, 'error': exc.message})
        raise
    if stages is not None:
        extra = note(value) if callable(note) else (note or {})
        stages.append({'tag': request.tag, **responses_summary(responses), **extra})
    return value


def responses_summary(responses):
    """Usage and latency totals of the calls behind one parsed output."""
    return {'calls': len(responses),
            'latency_ms': sum(r.latency_ms for r in responses),
            'prompt_tokens': sum(r.usage.prompt_tokens or 0 for r in responses),
            'completion_tokens': sum(r.usage.completion_tokens or 0 for r in responses),
            'cached': sum(1 for r in responses if r.cached),
            'model': responses[-1].model if responses else None}


__all__ = ['JSON_PARAMS', 'slide_payload', 'slides_payload', 'images_for', 'json_request', 'call_json', 'call_json_staged', 'responses_summary']
