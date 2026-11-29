"""Technical fictional fixtures test portrait rotation and publication integrity."""
from datetime import date, datetime, timedelta, timezone
import json
from pathlib import Path

import httpx
import pytest
from pydantic import ValidationError

from generator.app.portraits import (PortraitCorpus, PortraitFeed, PortraitNote,
    PortraitSource, ReviewedPortrait, cached_feed, load_corpus, note_for_day,
    update_portraits)
from generator.app.publish import validate

ROOT = Path(__file__).resolve().parents[2]
NOW = datetime(2026, 11, 29, 19, 0, tzinfo=timezone.utc)
LETTERS = 'ابتثجحخدذرزسشصضط'
LINES = [
    'Cette première phrase synthétique présente uniquement un personnage fictif pour les tests.',
    'La seconde phrase contient des mots différents sans prétendre décrire un événement historique.',
    'La troisième ligne contrôle la lecture des caractères français dans ce fichier technique.',
    'La quatrième ligne complète cette notice artificielle afin de vérifier ses dimensions attendues.',
    'La dernière phrase précise que cette fixture ne doit jamais devenir un véritable portrait.',
]


def fixture_entry(index=0):
    return {'id': f'fictional-person-{index}', 'name_fr': f'Personnage fictif {index}',
            'name_ar': 'شخصية اختبارية ' + LETTERS[index],
            'period_fr': 'Période artificielle réservée aux tests', 'lines': list(LINES),
            'sources': [{'publisher': 'Bibliothèque de test', 'scholar': 'Auteur fictif de test',
                'language': 'ar', 'url': f'https://www.islamweb.net/ar/library/test/{index}'}]}


def fixture_corpus():
    return {'schema_version': 1, 'reviewed_at': '2026-01-01',
            'entries': [fixture_entry(index) for index in range(14)]}


def corpus_file(tmp_path):
    path = tmp_path / 'fictional-portraits.json'
    path.write_text(json.dumps(fixture_corpus(), ensure_ascii=False), encoding='utf-8')
    return path


def test_rotation_starts_with_first_entry_and_visits_every_person_once():
    corpus = PortraitCorpus.model_validate(fixture_corpus())
    day = date(2026, 11, 29)
    assert note_for_day(corpus, day).id == corpus.entries[0].id
    cycle = [note_for_day(corpus, day + timedelta(days=n)) for n in range(14)]
    assert len({note.id for note in cycle}) == 14
    assert note_for_day(corpus, day + timedelta(days=14)).id == cycle[0].id
    assert note_for_day(corpus, day) == cycle[0]


def test_portraits_have_seven_dated_notes_and_never_request_an_api(tmp_path, monkeypatch):
    def reject_network(*args, **kwargs):
        raise AssertionError('Reviewed portraits require no network request')
    monkeypatch.setattr(httpx.Client, 'send', reject_network)
    site = tmp_path / 'site'
    feed = update_portraits(site, NOW, corpus_path=corpus_file(tmp_path))
    assert [note.edition_date for note in feed.portraits] == [
        NOW.date() - timedelta(days=n) for n in range(7)]
    assert len({note.id for note in feed.portraits}) == 7
    assert PortraitFeed.model_validate_json((site/'portraits.json').read_bytes()) == feed
    health = json.loads((site/'portraits-health.json').read_bytes())
    assert health['ai_calls'] == 0 and health['corpus_size'] == 14
    assert health['selected_id'] == feed.portraits[0].id
    validate(site)


def test_london_summer_midnight_rotates_portrait_before_utc_date_changes(tmp_path):
    stamp = datetime(2026, 7, 1, 23, 30, tzinfo=timezone.utc)
    feed = update_portraits(tmp_path/'site', stamp, corpus_path=corpus_file(tmp_path))
    assert feed.portraits[0].edition_date == date(2026, 7, 2)


def test_missing_or_invalid_corpus_preserves_exact_healthy_cache(tmp_path):
    corpus = corpus_file(tmp_path)
    site = tmp_path/'site'
    first = update_portraits(site, NOW, corpus_path=corpus)
    before = (site/'portraits.json').read_bytes()
    corpus.write_text('{invalid json', encoding='utf-8')
    after = update_portraits(site, NOW + timedelta(days=1), corpus_path=corpus)
    assert after == first and (site/'portraits.json').read_bytes() == before
    health = json.loads((site/'portraits-health.json').read_bytes())
    assert health['state'] == 'retained' and health['selected_id'] is None
    assert health['ai_calls'] == 0


def test_invalid_first_publication_writes_no_portrait(tmp_path):
    with pytest.raises(OSError):
        update_portraits(tmp_path/'site', NOW, corpus_path=tmp_path/'missing.json')
    assert not (tmp_path/'site'/'portraits.json').exists()


@pytest.mark.parametrize('url', [
    'http://www.islamweb.net/ar/library/content/60/1',
    'https://www.islamweb.net/ar/article/123',
    'https://www.islamweb.net/ar/fatwa/123',
    'https://islamweb.net.example.com/ar/library/content/60/1',
    'https://other.islamweb.net/ar/library/content/60/1',
    'https://www.islamweb.net@evil.example/ar/library/content/60/1',
    'https://www.islamweb.net:444/ar/library/content/60/1',
    'https://binbaz.org.sa/',
])
def test_sources_are_explicitly_authored_arabic_book_pages_or_official_scholar_pages(url):
    source = fixture_entry()['sources'][0]
    with pytest.raises(ValidationError):
        PortraitSource.model_validate({**source, 'url': url})


@pytest.mark.parametrize('key,value', [
    ('name_ar', 'A Latin name'),
    ('name_fr', '<b>Nom de test</b>'),
    ('period_fr', 'Une date\u202e dissimulée'),
    ('lines', LINES[:4]),
    ('lines', LINES + LINES[:2]),
    ('lines', [LINES[0]]*5),
    ('lines', ['<b>Une phrase invalide</b>', *LINES[1:]]),
    ('lines', ['Une phrase\navec contrôle', *LINES[1:]]),
    ('lines', ['x'*261, *LINES[1:]]),
])
def test_portrait_text_is_short_readable_and_distinct(key, value):
    with pytest.raises(ValidationError):
        ReviewedPortrait.model_validate({**fixture_entry(), key:value})


def test_duplicate_people_dates_and_future_notes_are_rejected():
    data = fixture_corpus()
    data['entries'][1]['name_ar'] = data['entries'][0]['name_ar'] + '\u064e'
    with pytest.raises(ValidationError, match='Repeated portrait name'):
        PortraitCorpus.model_validate(data)
    corpus = PortraitCorpus.model_validate(fixture_corpus())
    current = note_for_day(corpus, NOW.date())
    for notes in [[current, current], [note_for_day(corpus, NOW.date()+timedelta(days=1))],
                  [note_for_day(corpus, NOW.date()-timedelta(days=7))]]:
        with pytest.raises(ValidationError):
            PortraitFeed(updated_at=NOW, portraits=notes)
    with pytest.raises(ValidationError):
        PortraitNote(**fixture_entry(), edition_date='2026-1-29')


def test_future_cached_feed_is_not_used_as_fallback(tmp_path):
    corpus = PortraitCorpus.model_validate(fixture_corpus())
    tomorrow = NOW + timedelta(days=1)
    path = tmp_path/'portraits.json'
    path.write_text(PortraitFeed(updated_at=tomorrow,
        portraits=[note_for_day(corpus, tomorrow.date())]).model_dump_json())
    assert cached_feed(path, NOW) is None


def test_outer_site_validation_also_checks_versioned_portraits(tmp_path):
    site = tmp_path/'site'
    update_portraits(site/'v2', NOW, corpus_path=corpus_file(tmp_path))
    validate(site)
    (site/'v2'/'portraits.json').write_text('{broken')
    with pytest.raises(ValidationError):
        validate(site)


def test_portrait_schema_matches_public_contract():
    assert json.loads((ROOT/'schema'/'portraits.schema.json').read_text()) == PortraitFeed.model_json_schema()


def test_checked_in_portrait_corpus_is_reviewed_and_starts_with_a_companion():
    corpus = load_corpus()
    assert len(corpus.entries) >= 14
    assert all(source.language == 'ar' for item in corpus.entries for source in item.sources)
    assert corpus.entries[0].name_ar
