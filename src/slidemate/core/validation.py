"""Small validators for model output and free-text fields; raise core errors only."""
import json
import re
import unicodedata

from .errors import InputError, ModelOutputError


def field(value, limit, *, what='content'):
    """A non-empty string of at most `limit` characters, stripped."""
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise InputError(f'Invalid {what}')
    return value.strip()


def optional_field(value, limit, *, what='content'):
    if value in (None, ''):
        return ''
    return field(value, limit, what=what)


def model_field(value, limit, *, what='content'):
    """Like `field`, but a violation is the model's fault (ModelOutputError → the caller may re-ask)."""
    try:
        return field(value, limit, what=what)
    except InputError as exc:
        raise ModelOutputError(f'Model output has an invalid {what}') from exc


def optional_model_field(value, limit, *, what='content'):
    if value in (None, ''):
        return ''
    return model_field(value, limit, what=what)


def parse_json(answer):
    """Parse a JSON object from model text, tolerating a ```json fence."""
    try:
        text = answer.strip()
        if text.startswith('```'):
            text = re.sub(r'^```(?:json)?\s*|\s*```$', '', text)
        result = json.loads(text)
        if not isinstance(result, dict):
            raise ValueError('not an object')
        return result
    except (ValueError, TypeError, AttributeError):
        raise ModelOutputError('The model did not return the requested JSON object') from None


def normalize_space(text):
    return ' '.join(unicodedata.normalize('NFKC', str(text or '')).split())


def quote_in(quote, source):
    """Whitespace-insensitive substring check used for every evidence quote."""
    return bool(quote) and normalize_space(quote) in normalize_space(source)
