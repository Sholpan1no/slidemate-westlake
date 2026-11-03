"""Lecture recordings as input: transcripts (SRT, WebVTT, timestamped text or JSON) aligned to slides.

The paper's input is "a sequence of slides, each with its text, speaker notes, and optionally an
aligned segment of the lecture transcript". A recording becomes such segments in two steps:
automatic speech recognition outside this package (e.g. Whisper on a GPU node) producing SRT/VTT,
then `align_to_slides` here, which assigns each caption to the slide shown at its start time using
the slide change times (`slide_times`: page → start second, from the recording or the presenter log).
Without timings, a transcript can still be attached whole (`page: 0` → every slide) or per page via JSON.
"""
import json
import re
from pathlib import Path

_TIME = re.compile(r'(?:(\d+):)?(\d{1,2}):(\d{2})(?:[.,](\d{1,3}))?')
_SRT_ARROW = re.compile(r'(\S+)\s*-->\s*(\S+)')


def parse_timestamp(value):
    """'HH:MM:SS,mmm' / 'MM:SS.mmm' / 'SS' → seconds (float)."""
    value = str(value).strip()
    if re.fullmatch(r'\d+(?:\.\d+)?', value):
        return float(value)
    match = _TIME.fullmatch(value)
    if not match:
        raise ValueError(f'Unrecognised timestamp: {value!r}')
    hours, minutes, seconds, millis = match.groups()
    return int(hours or 0) * 3600 + int(minutes) * 60 + int(seconds) + (int(millis.ljust(3, '0')) / 1000 if millis else 0.0)


def parse_captions(text):
    """SRT or WebVTT text → [{'start', 'end', 'text'}] in order; cue ids and WEBVTT headers are skipped."""
    segments, block = [], []
    for raw in text.replace('\r\n', '\n').split('\n') + ['']:
        line = raw.strip()
        if line:
            block.append(line)
            continue
        if block:
            cue = _parse_block(block)
            if cue:
                segments.append(cue)
            block = []
    return segments


def _parse_block(lines):
    if lines[0].upper().startswith(('WEBVTT', 'NOTE', 'STYLE', 'REGION')) and not any('-->' in l for l in lines):
        return None
    timing = next((i for i, l in enumerate(lines) if '-->' in l), None)
    if timing is None:
        return None
    match = _SRT_ARROW.search(lines[timing])
    start, end = parse_timestamp(match.group(1)), parse_timestamp(match.group(2))
    text = ' '.join(re.sub(r'<[^>]+>', '', l) for l in lines[timing + 1:]).strip()
    return {'start': start, 'end': end, 'text': text} if text else None


def parse_timed_text(text):
    """Plain text with leading timestamps, e.g. '[00:12] Today we ...' or '00:12 Today we ...'."""
    segments = []
    for line in text.splitlines():
        match = re.match(r'\s*\[?((?:\d+:)?\d{1,2}:\d{2}(?:[.,]\d{1,3})?)\]?\s+(.*\S)', line)
        if match:
            segments.append({'start': parse_timestamp(match.group(1)), 'end': None, 'text': match.group(2).strip()})
    return segments


def load_transcript(path):
    """A transcript file → either segments (list) or a {page: text} mapping (JSON object)."""
    path = Path(path)
    text = path.read_text(encoding='utf-8')
    suffix = path.suffix.lower()
    if suffix == '.json':
        data = json.loads(text)
        if isinstance(data, dict):
            return {int(k): str(v) for k, v in data.items()}
        return [{'start': parse_timestamp(s.get('start', 0)), 'end': parse_timestamp(s['end']) if s.get('end') is not None else None,
                 'text': str(s.get('text', ''))} for s in data]
    if suffix in ('.srt', '.vtt'):
        return parse_captions(text)
    segments = parse_timed_text(text)
    return segments or {0: text.strip()}


def load_slide_times(path):
    """Slide change times: JSON {page: seconds} or [{'page', 'start'}], or CSV 'page,start' lines."""
    path = Path(path)
    text = path.read_text(encoding='utf-8')
    if path.suffix.lower() == '.json':
        data = json.loads(text)
        if isinstance(data, dict):
            return {int(k): parse_timestamp(v) for k, v in data.items()}
        return {int(item['page']): parse_timestamp(item['start']) for item in data}
    times = {}
    for line in text.splitlines():
        parts = [p.strip() for p in line.split(',')]
        if len(parts) >= 2 and parts[0].isdigit():
            times[int(parts[0])] = parse_timestamp(parts[1])
    return times


def align_to_slides(segments, slide_times, *, pages=None):
    """Assign each caption to the slide on screen at its start time; returns {page: text}.

    `slide_times` maps page → start second. Captions before the first slide go to that slide.
    Pages not in `slide_times` receive nothing. `pages` (optional) bounds the result.
    """
    if not slide_times:
        raise ValueError('Slide change times are required to align a transcript')
    starts = sorted((start, page) for page, start in slide_times.items())
    out = {}
    for segment in sorted(segments, key=lambda s: s['start']):
        page = starts[0][1]
        for start, candidate in starts:
            if segment['start'] >= start:
                page = candidate
            else:
                break
        if pages is not None and page not in pages:
            continue
        out[page] = (out.get(page, '') + ' ' + segment['text']).strip()
    return out


def transcript_mapping(transcript_path, slide_times_path=None, *, pages=None):
    """CLI helper: whatever the transcript file is, return the {page: text} mapping for ingestion."""
    loaded = load_transcript(transcript_path)
    if isinstance(loaded, dict):
        if 0 in loaded and pages:
            whole = loaded.pop(0)
            for page in pages:
                loaded.setdefault(page, whole)
        return loaded
    if not slide_times_path:
        raise ValueError('Timed transcripts need --slide-times (page → start second) to be aligned to slides')
    return align_to_slides(loaded, load_slide_times(slide_times_path), pages=pages)


__all__ = ['parse_timestamp', 'parse_captions', 'parse_timed_text', 'load_transcript', 'load_slide_times', 'align_to_slides', 'transcript_mapping']
