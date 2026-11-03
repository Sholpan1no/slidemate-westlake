"""Text normalisation shared by every ingest path."""


def clean_text(value, limit):
    """Strip control characters and bound the length (teaching.py upload rule, unchanged)."""
    text = str(value or '').replace('\x00', ' ').replace('\r\n', '\n').replace('\r', '\n')
    text = '\n'.join(' '.join(line.split()) for line in text.split('\n')).strip()
    return text[:limit]


def first_line(text, limit=200):
    for line in str(text or '').splitlines():
        if line.strip():
            return line.strip()[:limit]
    return ''
