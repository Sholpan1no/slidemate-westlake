"""Deterministic, lecture-only verification of quoted evidence."""
from dataclasses import dataclass
import re
import unicodedata

_TRANSLATION = str.maketrans({**dict.fromkeys('‘’ʼ', "'"), **dict.fromkeys('“”', '"'), **dict.fromkeys('–—−', '-')})
_QUOTE_CHARS = '\"\'‘’ʼ“”'


def norm1(text):
    text = unicodedata.normalize('NFKC', text).translate(_TRANSLATION).casefold()
    return ' '.join(text.split())


def norm2(text):
    return ''.join(char for char in norm1(text) if char.isalnum())


@dataclass(frozen=True)
class LectureEvidence:
    """Normalize lecture text once, then reuse it for all its questions."""
    normalized: str
    alphanumeric: str

    @classmethod
    def from_text(cls, text):
        normalized = norm1(text)
        return cls(normalized, ''.join(c for c in normalized if c.isalnum()))

    def verify(self, quote):
        cleaned = quote.strip().strip(_QUOTE_CHARS).strip()
        parts = [part.strip() for part in re.split(r'\.\.\.|…', cleaned) if part.strip()]
        if not parts:
            return False, None
        tiers = []
        for part in parts:
            normalized = norm1(part)
            alphanumeric = ''.join(c for c in normalized if c.isalnum())
            if len(alphanumeric) >= 12 and normalized in self.normalized:
                tiers.append(1)
            elif len(alphanumeric) >= 20 and alphanumeric in self.alphanumeric:
                tiers.append(2)
            else:
                return False, None
        return True, max(tiers)


def verify_quote(quote, lecture):
    """Return (verified, weakest tier); never inspect question text."""
    evidence = lecture if isinstance(lecture, LectureEvidence) else LectureEvidence.from_text(lecture)
    return evidence.verify(quote)
