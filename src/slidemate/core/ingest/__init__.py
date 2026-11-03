"""Turn lecture sources (PDF, HTML decks, JSON) into the Deck data model."""
from .html import parse_deck_html
from .jsonl import read_deck, write_deck, load_decks, read_jsonl, append_jsonl
from .text import clean_text, first_line
from .transcript import align_to_slides, load_transcript, parse_captions, transcript_mapping

__all__ = ['parse_deck_html', 'read_deck', 'write_deck', 'load_decks', 'read_jsonl', 'append_jsonl', 'clean_text', 'first_line',
           'align_to_slides', 'load_transcript', 'parse_captions', 'transcript_mapping']
