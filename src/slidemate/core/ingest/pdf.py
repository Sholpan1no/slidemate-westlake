"""PDF → Deck with per-page text and WebP images (PyMuPDF; optional `ingest` extra).

The extraction rules are those of the app's upload route, so a deck ingested for an experiment is
the same deck a student would see: text per page capped at 20,000 characters, title = first
non-empty line, full image at scale min(1.5, 1600/max(w, h)), thumbnail at 240 px.
"""
import hashlib
import re
from pathlib import Path

from ..images import load_image
from ..types import Deck, Slide
from .jsonl import write_deck

MAX_PAGES = 200
TEXT_LIMIT = 20000


def clean_control(value, limit):
    """Strip C0 control characters except tab/newline and bound the length (teaching.clean)."""
    return re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f]', '', str(value or ''))[:limit]


def load_pdf(source, *, deck_id, output_dir=None, render=True, language='en', title=None, notes=None,
             transcripts=None, max_px=1600, scale_cap=1.5, thumb_px=240, max_pages=MAX_PAGES):
    """Parse a PDF (path or bytes). With `render`, write pages/NNN.webp and thumbs/NNN.webp to output_dir.

    `notes` and `transcripts` are optional {page: text} mappings (speaker notes exported separately).
    """
    import pymupdf as fitz  # imported lazily: the wheelhouse ships it as an optional extra

    raw = Path(source).read_bytes() if not isinstance(source, (bytes, bytearray)) else bytes(source)
    if not raw.startswith(b'%PDF-'):
        raise ValueError('Not a PDF file')
    if render and output_dir is None:
        raise ValueError('output_dir is required when rendering page images')
    output_dir = Path(output_dir) if output_dir else None
    if output_dir:
        (output_dir / 'pages').mkdir(parents=True, exist_ok=True)
        (output_dir / 'thumbs').mkdir(parents=True, exist_ok=True)
    notes, transcripts = notes or {}, transcripts or {}
    slides = []
    with fitz.open(stream=raw, filetype='pdf') as document:
        if document.is_encrypted or not 0 < len(document) <= max_pages:
            raise ValueError('Encrypted PDF or too many pages')
        for index, page in enumerate(document):
            number = index + 1
            text = clean_control(page.get_text(), TEXT_LIMIT)
            page_title = next((line.strip() for line in text.splitlines() if line.strip()), f'Slide {number}')[:200]
            image = thumbnail = None
            if render:
                longest = max(page.rect.width, page.rect.height)
                scale = min(scale_cap, max_px / longest)
                image_path = output_dir / 'pages' / f'{number:03d}.webp'
                thumb_path = output_dir / 'thumbs' / f'{number:03d}.webp'
                page.get_pixmap(matrix=fitz.Matrix(scale, scale)).pil_save(image_path, format='WEBP')
                page.get_pixmap(matrix=fitz.Matrix(thumb_px / longest, thumb_px / longest)).pil_save(thumb_path, format='WEBP')
                image, thumbnail = load_image(image_path), load_image(thumb_path)
            slides.append(Slide(page=number, title=page_title, text=text, notes=str(notes.get(number, '')),
                                transcript=str(transcripts.get(number, '')), image=image, thumbnail=thumbnail))
    deck = Deck(id=deck_id, revision=hashlib.sha256(raw).hexdigest(), title=title or deck_id, language=language,
                slides=tuple(slides), source={'format': 'pdf', 'sha256': hashlib.sha256(raw).hexdigest(),
                                              'path': str(source) if not isinstance(source, (bytes, bytearray)) else None})
    if output_dir:
        write_deck(deck, output_dir)
    return deck
