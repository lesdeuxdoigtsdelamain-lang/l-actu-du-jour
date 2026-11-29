"""A dated, independently cached portrait from reviewed Arabic scholarly sources.

Daily publication only selects already verified entries. It never requests a
model response or invents dates, anecdotes or achievements to fill a biography.
"""
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit
import argparse
import json
import unicodedata

from pydantic import AwareDatetime, Field, field_validator, model_validator

from .hadith import LONDON, arabic_text, canonical_date, text_only
from .models import Wire, safe_https
from .publish import atomic

ROOT = Path(__file__).resolve().parents[2]
ROTATION_START = date(2026, 11, 29)
LIBRARY_HOSTS = frozenset({'islamweb.net', 'www.islamweb.net'})


class PortraitSource(Wire):
    publisher: str = Field(min_length=2, max_length=90)
    scholar: str = Field(min_length=2, max_length=120)
    url: str
    language: Literal['ar']

    @field_validator('publisher', 'scholar')
    @classmethod
    def names(cls, value):
        return text_only(value)

    @field_validator('url')
    @classmethod
    def authored_arabic_source(cls, value):
        safe_https(value)
        parsed = urlsplit(value)
        # A precise page of a named scholarly book, not an unsigned web article.
        library = (parsed.hostname in LIBRARY_HOSTS and
                   parsed.path.startswith('/ar/library/'))
        official = (parsed.hostname == 'binbaz.org.sa' and
                    parsed.path not in ('', '/'))
        if not (library or official):
            raise ValueError('Reviewed authored Arabic scholarly source required')
        return value


class ReviewedPortrait(Wire):
    id: str = Field(min_length=12, max_length=64, pattern=r'^[a-z0-9_-]+$')
    name_fr: str = Field(min_length=2, max_length=160)
    name_ar: str = Field(min_length=2, max_length=160)
    period_fr: str = Field(min_length=2, max_length=160)
    lines: list[str] = Field(min_length=5, max_length=6)
    sources: list[PortraitSource] = Field(min_length=1, max_length=3)

    @field_validator('name_fr', 'period_fr')
    @classmethod
    def french_text(cls, value):
        return text_only(value)

    @field_validator('name_ar')
    @classmethod
    def original_name(cls, value):
        return arabic_text(value)

    @field_validator('lines')
    @classmethod
    def concise_biography(cls, values):
        if any(not 1 <= len(text_only(line)) <= 260 or line != line.strip()
               for line in values):
            raise ValueError('Portrait lines must be concise plain text')
        if not 40 <= len(' '.join(values).split()) <= 120:
            raise ValueError('Portrait must be a short, developed biography')
        normalized = [unicodedata.normalize('NFKC', line).casefold() for line in values]
        if len(set(normalized)) != len(normalized):
            raise ValueError('Repeated portrait line')
        return values

    @model_validator(mode='after')
    def distinct_sources(self):
        if len({source.url for source in self.sources}) != len(self.sources):
            raise ValueError('Repeated portrait source')
        return self


class PortraitNote(ReviewedPortrait):
    edition_date: date

    @field_validator('edition_date', mode='before')
    @classmethod
    def dated(cls, value):
        return canonical_date(value)


class PortraitCorpus(Wire):
    schema_version: Literal[1] = 1
    reviewed_at: date
    entries: list[ReviewedPortrait] = Field(min_length=14, max_length=1000)

    @field_validator('reviewed_at', mode='before')
    @classmethod
    def dated(cls, value):
        return canonical_date(value)

    @model_validator(mode='after')
    def unique_people(self):
        if len({entry.id for entry in self.entries}) != len(self.entries):
            raise ValueError('Repeated portrait id')
        names = [''.join(c for c in unicodedata.normalize('NFKD', entry.name_ar)
                         if unicodedata.category(c).startswith('L'))
                 for entry in self.entries]
        if len(set(names)) != len(names):
            raise ValueError('Repeated portrait name')
        return self


class PortraitFeed(Wire):
    schema_version: Literal[1] = 1
    updated_at: AwareDatetime
    portraits: list[PortraitNote] = Field(min_length=1, max_length=7)

    @model_validator(mode='after')
    def dated_notes(self):
        today = self.updated_at.astimezone(LONDON).date()
        if len({note.edition_date for note in self.portraits}) != len(self.portraits):
            raise ValueError('Repeated portrait date')
        if len({note.id for note in self.portraits}) != len(self.portraits):
            raise ValueError('Repeated portrait in seven-day window')
        if any(not 0 <= (today - note.edition_date).days <= 6 for note in self.portraits):
            raise ValueError('Portrait cache outside seven-day window')
        return self


def load_corpus(path: Path | None = None) -> PortraitCorpus:
    return PortraitCorpus.model_validate_json(
        (path or ROOT / 'config' / 'portraits-reviewed.json').read_bytes())


def note_for_day(corpus: PortraitCorpus, day: date) -> PortraitNote:
    selected = corpus.entries[(day - ROTATION_START).days % len(corpus.entries)]
    return PortraitNote(**selected.model_dump(), edition_date=day)


def cached_feed(path: Path, now: datetime) -> PortraitFeed | None:
    try:
        feed = PortraitFeed.model_validate_json(path.read_bytes())
        if feed.updated_at > now + timedelta(minutes=5):
            return None
        if any(note.edition_date > now.astimezone(LONDON).date() for note in feed.portraits):
            return None
        return feed
    except (OSError, ValueError):
        return None


def portrait_health(site: Path, now: datetime, state: str, feed: PortraitFeed,
                    corpus_size: int | None = None):
    today = now.astimezone(LONDON).date()
    current = next((note for note in feed.portraits if note.edition_date == today), None)
    data = {'checked_at': now.isoformat(), 'date': str(today), 'state': state,
            'ai_calls': 0, 'corpus_size': corpus_size,
            'selected_id': current.id if current else None,
            'published_at': feed.updated_at.isoformat()}
    atomic(site / 'portraits-health.json',
           (json.dumps(data, ensure_ascii=False, indent=2) + '\n').encode())


def update_portraits(site: Path, now: datetime | None = None, *,
                     corpus_path: Path | None = None) -> PortraitFeed:
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError('Timezone-aware publication time required')
    target = site / 'portraits.json'
    try:
        corpus = load_corpus(corpus_path)
        today = now.astimezone(LONDON).date()
        if corpus.reviewed_at > today:
            raise ValueError('Future portrait review date')
        feed = PortraitFeed(updated_at=now, portraits=[
            note_for_day(corpus, today - timedelta(days=offset)) for offset in range(7)])
    except (OSError, ValueError):
        previous = cached_feed(target, now)
        if previous is None:
            raise
        portrait_health(site, now, 'retained', previous)
        print('::warning::Portrait corpus unavailable or invalid; previous validated file retained.',
              flush=True)
        return previous
    atomic(target, (feed.model_dump_json(indent=2) + '\n').encode())
    portrait_health(site, now, 'ok', feed, len(corpus.entries))
    print(f'Portrait du {today} publié ; {len(corpus.entries)} notices relues ; aucun appel IA.', flush=True)
    return feed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--site', type=Path, default=ROOT / 'site' / 'v2')
    args = parser.parse_args()
    update_portraits(args.site)


if __name__ == '__main__':
    main()
