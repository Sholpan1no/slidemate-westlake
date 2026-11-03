"""Pure pipelines over the data model: authoring (before class) and practice (during study)."""
from .authoring import AuthoringOutcome, author_deck, build_catalog, slide_windows
from .practice import PracticeContext, PracticeRunner

__all__ = ['AuthoringOutcome', 'author_deck', 'build_catalog', 'slide_windows', 'PracticeContext', 'PracticeRunner']
