import importlib.util
import io
import tempfile
import unittest
from html.parser import HTMLParser
from pathlib import Path

from PIL import Image

from slidemate.core.images import encode_jpeg, validate_image_data_url
from slidemate.core.ingest import parse_deck_html, read_deck, write_deck
from slidemate.core.types import Deck, ImageRef, Slide

WEB = Path(__file__).resolve().parents[2] / 'src' / 'slidemate' / 'app' / 'web'


class TitleParser(HTMLParser):
    """The parser server/app.py used before DeckText replaced it."""

    def __init__(self):
        super().__init__()
        self.titles = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == 'section' and 'slide' in attrs.get('class', '').split():
            self.titles.append(attrs.get('data-title', str(len(self.titles) + 1)))


def png_bytes(size=(16, 9)):
    buffer = io.BytesIO()
    Image.new('RGB', size, (200, 30, 30)).save(buffer, format='PNG')
    return buffer.getvalue()


class IngestTests(unittest.TestCase):
    def test_html_deck_titles_match_the_old_inline_parser(self):
        source = (WEB / 'deck.html').read_text(encoding='utf-8')
        legacy = TitleParser()
        legacy.feed(source)
        deck = parse_deck_html(source, deck_id='template')
        self.assertEqual([s.title for s in deck.slides], legacy.titles)
        self.assertEqual(len(deck.revision), 64)

    def test_deck_directory_round_trip_keeps_images_by_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / 'deck'
            (folder / 'pages').mkdir(parents=True)
            image_path = folder / 'pages' / '001.png'
            image_path.write_bytes(png_bytes())
            image = ImageRef.from_bytes(png_bytes(), 'image/png', 16, 9, path=str(image_path))
            deck = Deck('d', 'r', 'T', 'zh', (Slide(1, 'One', 'text', notes='n', transcript='t', image=image),), {'format': 'pdf'})
            write_deck(deck, folder)
            loaded = read_deck(folder)
            self.assertEqual(loaded.slides[0].transcript, 't')
            self.assertEqual(loaded.slides[0].image.sha256, image.sha256)
            self.assertEqual(Path(loaded.slides[0].image.path).read_bytes(), png_bytes())
            self.assertTrue(loaded.slides[0].image.data_url().startswith('data:image/png;base64,'))

    def test_image_validation_and_reencoding(self):
        ref = validate_image_data_url(ImageRef.from_bytes(png_bytes(), 'image/png').data_url())
        self.assertEqual((ref.width, ref.height), (16, 9))
        jpeg = encode_jpeg(png_bytes(), max_px=8)
        self.assertEqual(jpeg.mime, 'image/jpeg')
        self.assertLessEqual(max(jpeg.width, jpeg.height), 8)
        from slidemate.core.errors import InputError
        with self.assertRaises(InputError):
            validate_image_data_url('data:image/gif;base64,AAAA')

    @unittest.skipUnless(importlib.util.find_spec('pymupdf'), 'PyMuPDF not installed')
    def test_pdf_ingest_extracts_text_and_renders_pages(self):
        import pymupdf
        from slidemate.core.ingest.pdf import load_pdf
        document = pymupdf.open()
        for text in ('Projection\nEigenvalues 1 and 0', 'Reflection\nEigenvalues 1 and -1'):
            page = document.new_page()
            page.insert_text((72, 72), text)
        raw = document.tobytes()
        with tempfile.TemporaryDirectory() as tmp:
            deck = load_pdf(raw, deck_id='pdf-deck', output_dir=tmp, notes={2: 'speaker note'})
            self.assertEqual([s.title for s in deck.slides], ['Projection', 'Reflection'])
            self.assertIn('Eigenvalues 1 and 0', deck.slides[0].text)
            self.assertEqual(deck.slides[1].notes, 'speaker note')
            self.assertTrue(Path(deck.slides[0].image.path).is_file())
            self.assertTrue((Path(tmp) / 'deck.json').is_file())
            self.assertEqual(read_deck(tmp).revision, deck.revision)
            text_only = load_pdf(raw, deck_id='pdf-deck', render=False)
            self.assertIsNone(text_only.slides[0].image)


if __name__ == '__main__':
    unittest.main()
