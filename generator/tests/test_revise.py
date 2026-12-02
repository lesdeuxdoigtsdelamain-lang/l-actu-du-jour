"""Explicit archive maintenance must keep good publications when repair fails."""
from datetime import date, datetime, timedelta, timezone
import json
import sys

import pytest

from generator.app import main as writer
from generator.app import revise
from generator.app.cloudflare import AiError
from generator.app.fetch import FetchError
from generator.app.models import Article, Edition, Image, Source
from generator.app.publish import atomic, put, validate
from generator.app.sources import Feed


NOW = datetime(2026, 12, 2, 1, 0, tzinfo=timezone.utc)
DAY = date(2026, 12, 1)
FEED = Feed('test', 'Source fictive', 'https://www.rfi.fr/fr/rss', 'fr',
            'Monde', ('www.rfi.fr',), 'rss')


def words(key, count):
    return [key + chr(97 + (i // 26) % 26) + chr(97 + i % 26) for i in range(count)]


def source(key, day=DAY):
    return Source(publisher=FEED.publisher, url=f'https://www.rfi.fr/fr/test/{key}',
                  language='fr', published_at=datetime.combine(day, NOW.timetz()))


def article(key, day=DAY, *, title=None, category='Monde', count=160):
    title = title or f'Un compte rendu documente le dossier fictif {key}'
    body = words('oldprose' + key, count)
    return Article(id=f'fixture-{key}-article', category=category, title=title,
                   paragraphs=[' '.join(body[:count // 2]), ' '.join(body[count // 2:])],
                   source_refs=[source(key, day)], word_count=count,
                   minutes=max(1, min(7, round(count / 170))))


def edition(day=DAY, *, complete=False):
    items = ([article('roundup', day, title='Tour de l’actu en France — actualités du jour',
                      category='France', count=240),
              article('british', day, title='Le Royaume-Uni présente un accord commercial',
                      category='Royaume-Uni'),
              *[article(key, day) for key in ('asteroid', 'forest', 'energy', 'medicine')]]
             if complete else [article('report', day)])
    return Edition(edition_id=f'{day}-fr-FR', edition_date=day,
                   generated_at=datetime.combine(day, NOW.timetz()),
                   status='complete' if complete else 'partielle', articles=items,
                   minutes=sum(item.minutes for item in items))


class Provider:
    max_calls = 18
    usage_neurons = 0

    def __init__(self):
        self.calls = 0


def retrieved(candidate, others, http):
    facts = [{'id': f'{candidate.id}:{i}', 'source_id': candidate.id,
              'text': ' '.join(words('retrieved' + chr(97 + i), 65))}
             for i in range(3)]
    refs = [{'id': candidate.id, 'publisher': candidate.feed.publisher,
             'url': candidate.url, 'language': candidate.feed.language,
             'published_at': candidate.published_at.isoformat()}]
    return facts, refs


def revised_article(old, count=220):
    fresh = article('new' + old.id, old.source_refs[0].published_at.date(),
                    title=old.title, category=old.category, count=count)
    return fresh.model_copy(update={'source_refs': old.source_refs})


@pytest.fixture(autouse=True)
def no_real_http(monkeypatch):
    # Individual extraction tests replace this with an in-memory HTTP response.
    monkeypatch.setattr(revise, 'Fetcher', lambda hosts: object())


def test_candidates_only_reuse_allowed_original_urls_and_nonfuture_source_dates():
    valid = source('allowed')
    future = source('future', DAY + timedelta(days=1))
    unknown = valid.model_copy(update={'url': 'https://www.reuters.com/world/unknown'})
    found = revise.candidates_from_refs([valid, future, unknown],
        'Ancien titre utilisé uniquement comme repère', 'Science et technologie', DAY, [FEED])
    assert [item.url for item in found] == [valid.url]
    assert found[0].description == ''
    assert found[0].feed.category == 'Science et technologie'


def test_future_source_filter_uses_london_calendar_in_summer():
    day = date(2026, 6, 1)
    valid = source('valid', day).model_copy(update={
        'published_at': datetime(2026, 6, 1, 22, 59, tzinfo=timezone.utc)})
    future = source('future', day).model_copy(update={
        'published_at': datetime(2026, 6, 1, 23, 0, tzinfo=timezone.utc)})
    found = revise.candidates_from_refs([valid, future], 'Un sujet fictif documenté',
                                        'Monde', day, [FEED])
    assert [item.url for item in found] == [valid.url]


def test_only_fetched_page_text_reaches_the_writer(monkeypatch, tmp_path):
    existing = edition()
    old = existing.articles[0]
    paragraphs = [' '.join(words('pageproof' + key, 90)) for key in ('a', 'b')]
    page = ('<article>' + ''.join(f'<p>{text}</p>' for text in paragraphs) + '</article>').encode()
    fetched, seen = [], []

    class Http:
        def can_read_article(self, url):
            return True

        def get(self, url, **kwargs):
            fetched.append(url)
            return page

    monkeypatch.setattr(revise, 'Fetcher', lambda hosts: Http())

    def draft(candidate, facts, sources, provider, *args, **kwargs):
        provider.calls += 1
        assert candidate.description == ''
        seen.extend(facts)
        assert [item['url'] for item in sources] == [old.source_refs[0].url]
        return revised_article(old), []

    monkeypatch.setattr(writer, 'draft', draft)
    result, _, usage = revise.revise_edition(tmp_path, existing, NOW, Provider(), [FEED])
    assert fetched == [old.source_refs[0].url]
    proof = ' '.join(item['text'] for item in seen)
    assert set(proof.split()) == set(' '.join(paragraphs).split())
    assert 'oldprose' not in proof and old.title not in proof
    assert result.articles[0].id == old.id
    assert usage['revision_details'][0]['state'] == 'revised'


def test_unavailable_source_retains_article_without_using_its_old_text(monkeypatch, tmp_path):
    existing = edition()

    class Http:
        def can_read_article(self, url):
            return True

        def get(self, url, **kwargs):
            raise FetchError('Synthetic outage')

    monkeypatch.setattr(revise, 'Fetcher', lambda hosts: Http())
    monkeypatch.setattr(writer, 'draft', lambda *a, **k: pytest.fail('No retrieved evidence'))
    provider = Provider()
    result, _, usage = revise.revise_edition(tmp_path, existing, NOW, provider, [FEED])
    assert result.articles == existing.articles and provider.calls == 0
    assert usage['revision_details'][0]['state'] == 'retained'


def test_retrieval_exception_is_isolated_to_its_article(monkeypatch, tmp_path):
    existing = edition(complete=True)
    monkeypatch.setattr(revise, 'prepare_roundup', lambda *a, **k: None)

    def failing_fetch(candidate, *args):
        if candidate.url.endswith('/british'):
            raise FetchError('Synthetic failed extraction')
        return retrieved(candidate, *args)

    def draft(candidate, facts, sources, provider, *args, **kwargs):
        provider.calls += 1
        old = next(item for item in existing.articles if item.source_refs[0].url == candidate.url)
        return revised_article(old), []

    monkeypatch.setattr(revise, 'make_facts', failing_fetch)
    monkeypatch.setattr(writer, 'draft', draft)
    result, _, usage = revise.revise_edition(tmp_path, existing, NOW, Provider(), [FEED])
    assert result.articles[1] == existing.articles[1]
    assert len(result.articles) == len(existing.articles)
    assert sum(item['state'] == 'revised' for item in usage['revision_details']) == 4


def test_permanent_provider_error_retains_all_remaining_articles(monkeypatch, tmp_path):
    existing = edition(complete=True)
    monkeypatch.setattr(revise, 'prepare_roundup', lambda *a, **k: None)
    monkeypatch.setattr(revise, 'make_facts', retrieved)

    def reject(candidate, facts, sources, provider, *args, **kwargs):
        provider.calls += 1
        raise AiError('Synthetic unavailable account', category='authentication')

    monkeypatch.setattr(writer, 'draft', reject)
    provider = Provider()
    result, _, usage = revise.revise_edition(tmp_path, existing, NOW, provider, [FEED])
    assert result.articles == existing.articles and provider.calls == 1
    assert all(item['state'] == 'retained' for item in usage['revision_details'])


def test_mixed_revision_preserves_complete_edition_identity_images_and_failed_items(monkeypatch, tmp_path):
    existing = edition(complete=True)
    image = Image(url='https://upload.wikimedia.org/wikipedia/commons/a/ab/Test.jpg',
                  alt='Illustration de test', credit='Auteur fictif', license='CC BY-SA',
                  page='https://commons.wikimedia.org/wiki/File:Test.jpg')
    existing.articles[2] = existing.articles[2].model_copy(update={'image': image})
    monkeypatch.setattr(revise, 'prepare_roundup', lambda *a, **k: None)
    monkeypatch.setattr(revise, 'make_facts', retrieved)

    def draft(candidate, facts, sources, provider, *args, **kwargs):
        provider.calls += 1
        old = next(item for item in existing.articles if item.source_refs[0].url == candidate.url)
        if candidate.url.endswith('/forest'):
            return None, []
        if candidate.url.endswith('/energy'):
            raise AiError('Synthetic transient outage', category='transient', retryable=True)
        return revised_article(old), []

    monkeypatch.setattr(writer, 'draft', draft)
    result, _, usage = revise.revise_edition(tmp_path, existing, NOW, Provider(), [FEED])
    assert writer.complete(result.articles) and result.status == 'complete'
    assert [item.id for item in result.articles] == [item.id for item in existing.articles]
    assert [item.image for item in result.articles] == [item.image for item in existing.articles]
    assert [item.category for item in result.articles] == [item.category for item in existing.articles]
    assert result.articles[0] == existing.articles[0]
    assert result.articles[3:5] == existing.articles[3:5]
    assert result.minutes == sum(item.minutes for item in result.articles)
    assert [item['state'] for item in usage['revision_details']] == [
        'retained', 'revised', 'revised', 'retained', 'retained', 'revised']


def test_required_region_cannot_be_lost_from_a_complete_edition(monkeypatch, tmp_path):
    existing = edition(complete=True)
    monkeypatch.setattr(revise, 'prepare_roundup', lambda *a, **k: None)
    monkeypatch.setattr(revise, 'make_facts', retrieved)

    def draft(candidate, facts, sources, provider, *args, **kwargs):
        provider.calls += 1
        if candidate.url.endswith('/british'):
            return article('unrelated', title='Des chercheurs documentent une forêt tropicale'), []
        return None, []

    monkeypatch.setattr(writer, 'draft', draft)
    result, _, usage = revise.revise_edition(tmp_path, existing, NOW, Provider(), [FEED])
    assert result == existing
    assert all(item['state'] == 'retained' for item in usage['revision_details'])
    assert all(item['reason'] == 'edition_contract' for item in usage['revision_details'])


def test_roundup_retrieves_only_dated_memory_refs_and_updates_only_its_date(monkeypatch, tmp_path):
    existing = edition(complete=True)
    earlier = str(DAY - timedelta(days=1))
    memory = {earlier: [{'title': 'Mémoire ancienne à préserver'}], str(DAY): [
        {'title': f'Un sujet français fictif {key}', 'paragraphs': ['OLD_MEMORY_IS_NOT_EVIDENCE'],
         'source_refs': [source(key).model_dump(mode='json')]}
        for key in ('railway', 'schools', 'harbour')]}
    memory[str(DAY)].append({'title': 'Un futur sujet français exclu',
        'source_refs': [source('future', DAY + timedelta(days=1)).model_dump(mode='json')]})
    atomic(tmp_path / 'editorial-memory.json', json.dumps(memory).encode())
    monkeypatch.setattr(revise, 'make_facts', lambda *a, **k: ([], []))
    new_records = [{'title': 'Nouvelle mémoire française vérifiée'}]

    def prepare(seeds, http, day, **kwargs):
        assert day == DAY and len(seeds) == 3
        assert all(item.description == '' for item in seeds)
        assert all(item.published_at.date() == DAY for item in seeds)
        assert all('/future' not in item.url for item in seeds)
        facts, refs = retrieved(seeds[0], [], http)
        return seeds[0], facts, refs, []

    def draft(candidate, facts, sources, provider, *args, **kwargs):
        provider.calls += 1
        assert kwargs['mode'] == 'tour_france'
        assert 'OLD_MEMORY_IS_NOT_EVIDENCE' not in json.dumps(facts)
        return revised_article(existing.articles[0], count=260), new_records

    monkeypatch.setattr(revise, 'prepare_roundup', prepare)
    monkeypatch.setattr(writer, 'draft', draft)
    result, updated, usage = revise.revise_edition(tmp_path, existing, NOW, Provider(), [FEED])
    assert writer.complete(result.articles)
    assert updated == {earlier: memory[earlier], str(DAY): new_records}
    assert result.articles[1:] == existing.articles[1:]
    assert usage['revision_details'][0]['state'] == 'revised'


def configure_cli(monkeypatch, site, recent, revisions, *, review_existing=False):
    class FixedDateTime(datetime):
        @classmethod
        def now(cls, tz=None):
            return NOW if tz else NOW.replace(tzinfo=None)

    monkeypatch.setattr(revise, 'datetime', FixedDateTime)
    monkeypatch.setattr(sys, 'argv', ['revise', '--site', str(site), '--recent', str(recent)]
                        + (['--review-existing'] if review_existing else []))
    monkeypatch.setattr(revise, 'load', lambda path: [FEED])
    monkeypatch.setattr(revise, 'configured', Provider)

    def repair(site, old, now, provider, feeds, **options):
        assert options['review_existing'] is review_existing
        revisions.append(old.edition_date)
        fresh = revised_article(old.articles[0]).model_copy(update={'id': old.articles[0].id})
        items = [fresh, *old.articles[1:]]
        result = old.model_copy(update={'articles': items, 'generated_at': now,
                                        'minutes': sum(item.minutes for item in items)})
        return result, {}, {'calls': 1, 'revision_details': [{'state': 'revised'}]}

    monkeypatch.setattr(revise, 'revise_edition', repair)


def test_command_revises_only_requested_recent_dates_and_leaves_legacy_untouched(monkeypatch, tmp_path):
    site = tmp_path / 'v2'
    days = [DAY - timedelta(days=i) for i in range(4)]
    for day in reversed(days):
        put(site, edition(day), NOW)
    put(tmp_path, edition(DAY), NOW)
    unchanged = [site / 'editions' / f'{day}.json' for day in days[2:]]
    unchanged += [tmp_path / 'editions' / f'{DAY}.json', tmp_path / 'latest.json', tmp_path / 'archive.json']
    before = {path: path.read_bytes() for path in unchanged}
    revisions = []
    configure_cli(monkeypatch, site, 2, revisions)
    assert revise.main() == 0
    assert revisions == days[:2]
    assert all(path.read_bytes() == raw for path, raw in before.items())
    assert {path.stem for path in (site / 'editions').glob('*.json')} == {str(day) for day in days}
    validate(tmp_path)


def test_maintenance_does_not_prune_a_preexisting_older_edition(monkeypatch, tmp_path):
    put(tmp_path, edition(), NOW)
    older = edition(DAY - timedelta(days=12))
    path = tmp_path / 'editions' / f'{older.edition_date}.json'
    raw = (older.model_dump_json(indent=2) + '\n').encode()
    atomic(path, raw)
    revisions = []
    configure_cli(monkeypatch, tmp_path, 1, revisions)
    assert revise.main() == 0
    assert revisions == [DAY]
    assert path.exists(), 'Explicit repair must not prune another dated edition'
    assert path.read_bytes() == raw


def test_command_skips_future_editions_without_creating_today(monkeypatch, tmp_path):
    put(tmp_path, edition(), NOW)
    tomorrow = NOW.date() + timedelta(days=1)
    put(tmp_path, edition(tomorrow), NOW)
    future_path = tmp_path / 'editions' / f'{tomorrow}.json'
    future_raw = future_path.read_bytes()
    revisions = []
    configure_cli(monkeypatch, tmp_path, 2, revisions)
    assert revise.main() == 0
    assert revisions == [DAY]
    assert future_path.read_bytes() == future_raw
    assert not (tmp_path / 'editions' / f'{NOW.date()}.json').exists()


@pytest.mark.parametrize('count', [0, 3])
def test_command_rejects_more_than_two_dates_before_any_provider_call(monkeypatch, tmp_path, count):
    monkeypatch.setattr(sys, 'argv', ['revise', '--site', str(tmp_path), '--recent', str(count)])
    monkeypatch.setattr(revise, 'configured', lambda: pytest.fail('Invalid maintenance scope'))
    with pytest.raises(SystemExit) as exc:
        revise.main()
    assert exc.value.code == 2


def test_existing_review_keeps_old_prose_only_in_draft_not_evidence(monkeypatch, tmp_path):
    existing = edition()
    old = existing.articles[0]
    monkeypatch.setattr(revise, 'make_facts', retrieved)

    def check(candidate, facts, sources, provider, *args, **kwargs):
        assert kwargs['edition_day'] == DAY
        assert kwargs['initial_output']['paragraphes'] == old.paragraphs
        assert kwargs['initial_output']['titre'] == old.title
        assert 'oldprose' not in ' '.join(fact['text'] for fact in facts)
        assert all(ref in {fact['id'] for fact in facts}
                   for refs in kwargs['initial_output']['preuves'] for ref in refs)
        provider.calls += 1
        return revised_article(old), []

    monkeypatch.setattr(writer, 'draft', check)
    result, _, usage = revise.revise_edition(tmp_path, existing, NOW, Provider(), [FEED],
                                            review_existing=True)
    assert result.articles[0].id == old.id
    assert usage['revision_details'][0]['state'] == 'revised'


def test_command_explicitly_selects_existing_review(monkeypatch, tmp_path):
    put(tmp_path, edition(), NOW)
    revisions = []
    configure_cli(monkeypatch, tmp_path, 1, revisions, review_existing=True)
    assert revise.main() == 0
    assert revisions == [DAY]
