"""Parse the self-contained HTML decks that the app serves (one <section class="slide"> per slide)."""
import hashlib
from html.parser import HTMLParser

from ..types import Deck, Slide


class DeckText(HTMLParser):
    """Collect per-slide text from nested <section> elements (moved from classroom/improvements.py)."""

    def __init__(self):
        super().__init__()
        self.slides, self.depth, self.current = [], 0, None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == 'section':
            if self.current:
                self.depth += 1
            elif 'slide' in attrs.get('class', '').split():
                self.depth = 1
                self.current = {'number': len(self.slides) + 1, 'title': attrs.get('data-title', ''), 'content': ''}

    def handle_endtag(self, tag):
        if tag == 'section' and self.current:
            self.depth -= 1
            if not self.depth:
                self.slides.append(self.current)
                self.current = None

    def handle_data(self, data):
        if self.current:
            self.current['content'] += data + ' '


def parse_deck_html(source, *, deck_id='deck', title='', language='en'):
    """A Deck from HTML text; revision is the sha256 of the source text (as the app computes it)."""
    parser = DeckText()
    parser.feed(source)
    slides = tuple(Slide(page=s['number'], title=s['title'] or str(s['number']), text=' '.join(s['content'].split()))
                   for s in parser.slides)
    return Deck(id=deck_id, revision=hashlib.sha256(source.encode()).hexdigest(), title=title or deck_id,
                language=language, slides=slides, source={'format': 'html'})
