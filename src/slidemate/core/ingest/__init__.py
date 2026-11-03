"""Turn lecture sources (PDF, HTML decks, JSON) into the Deck data model."""
from .html import parse_deck_html
from .jsonl import read_deck, write_deck, read_jsonl, append_jsonl
from .transcript import align_to_slides, load_transcript, parse_captions, transcript_mapping

__all__ = ['parse_deck_html', 'read_deck', 'write_deck', 'read_jsonl', 'append_jsonl',
           'align_to_slides', 'load_transcript', 'parse_captions', 'transcript_mapping']
