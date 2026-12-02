"""Offline fixtures exercise publication, expiry, evidence and quota boundaries."""
from datetime import date, datetime, timedelta, timezone
import json

import pytest
from pydantic import ValidationError

from generator.app.extras import (ExtraSource, Extras, HistoricalNote, PreparedHistory, UrgentAlert,
    cached_prepared_history, compact_history, historical_note, history_context, load_history_event,
    reviewed_note, select_alerts, severe_kind, update_extras)
from generator.app.ingest import Candidate
from generator.app.sources import Feed

NOW = datetime(2026, 11, 25, 17, 0, tzinfo=timezone.utc)
SOURCE = ExtraSource(publisher='Source de test', url='https://fr.wikipedia.org/wiki/Laboratoire')
FEED1 = Feed('a', 'Média A', 'https://www.france24.com/fr/rss', 'fr', 'Monde',
             ('www.france24.com',), 'rss')
FEED2 = Feed('b', 'Média B', 'https://www.rfi.fr/fr/rss', 'fr', 'Monde',
             ('www.rfi.fr',), 'rss')
TITLE = 'Un puissant séisme de magnitude 7,1 frappe la ville de Sendai au Japon'
LINES = [
    'Le laboratoire expérimental ouvre ses portes dans la ville fictive de Portville.',
    'Des chercheurs spécialisés rejoignent cette installation pour conduire leurs travaux dans des salles communes.',
    'Les équipes disposent de nouveaux instruments pour examiner ensemble les matériaux et leurs propriétés.',
    'Le projet réunit plusieurs instituts qui partageaient auparavant leurs équipements entre différents bâtiments.',
    'La direction organise ensuite des programmes de formation destinés aux techniciens et aux nouveaux chercheurs.',
    'Cette organisation permet de regrouper les expériences et de mieux coordonner les échanges entre équipes.'
]


def note_packet():
    facts = [{'id': f'H{i + 1}', 'text': line} for i, line in enumerate(LINES)]
    facts[0]['text'] = '25 novembre 1960 : ' + facts[0]['text']
    return {'edition_date': '2026-11-25', 'event_date': '1960-11-25',
            'event_summary': LINES[0], 'facts': facts}


def output():
    return {'lines': list(LINES[:3]), 'evidence': [[f'H{i + 1}'] for i in range(3)]}


def candidate(feed=FEED1, title=TITLE, stamp=None, url=None):
    return Candidate('c' * 22, title, '', url or f'https://{feed.hosts[0]}/news/seisme',
                     stamp or NOW - timedelta(minutes=10), feed)


def alert(stamp=None):
    return UrgentAlert(id='a' * 22, title=TITLE, published_at=stamp or NOW,
        expires_at=(stamp or NOW) + timedelta(hours=3), sources=[SOURCE])


class Writer:
    def __init__(self, fail=False):
        self.calls = 0
        self.fail = fail

    def run_history(self, packet):
        self.calls += 1
        if self.fail:
            raise ValueError('Synthetic failed response')
        return output()

    def usage_stats(self):
        return {'calls': self.calls}


def no_feed(feeds, now):
    return [], {}


def fixture_loader(day):
    packet = note_packet()
    packet['edition_date'] = str(day)
    return packet, [SOURCE]


def test_urgent_requires_distinct_publishers_and_recent_corroboration():
    assert select_alerts([candidate()], NOW) == []
    same_publisher = Feed('a2', 'Média A', FEED1.url, 'fr', 'Monde', FEED1.hosts, 'rss')
    assert select_alerts([candidate(), candidate(same_publisher, url='https://www.france24.com/other')], NOW) == []
    selected = select_alerts([candidate(), candidate(FEED2)], NOW)
    assert len(selected) == 1 and len(selected[0].sources) == 2
    assert selected[0].expires_at == NOW - timedelta(minutes=10) + timedelta(hours=3)
    assert select_alerts([candidate(), candidate(FEED2, stamp=NOW + timedelta(minutes=1))], NOW) == []
    assert select_alerts([candidate(), candidate(FEED2, stamp=NOW - timedelta(hours=4))], NOW) == []


@pytest.mark.parametrize('headline', [
    'Un séisme de magnitude 3,1 frappe la ville de Sendai au Japon',
    'Dix ans après, commémoration de l’attentat à Paris',
    'Le procès des auteurs de la fusillade débute demain',
    'Une attaque terroriste déjouée par les services de police',
    'Tsunami : fausse alerte à Tokyo',
    'Une cyberattaque massive bloque les entreprises de Paris',
    'Un puissant séisme frappe le Japon sans victime',
    'Le risque de tsunami pourrait augmenter selon des chercheurs',
    'Attentat en 2015 : les habitants témoignent',
])
def test_ordinary_retrospective_or_unconfirmed_stories_are_not_red(headline):
    assert severe_kind(headline) is None


@pytest.mark.parametrize('headline', [
    'Une fusillade frappe un centre commercial à Lyon',
    'Un attentat frappe la capitale du pays',
    'Une attaque fait 20 morts dans la capitale',
    'Un séisme de magnitude 7,1 frappe la ville de Sendai',
    'Une alerte au tsunami est déclenchée au Japon',
    'Des inondations font des dizaines de morts au Bangladesh',
])
def test_severe_signals_can_enter_corroboration(headline):
    assert severe_kind(headline)


def test_refreshing_the_same_event_never_extends_its_expiry():
    first = select_alerts([candidate(), candidate(FEED2)], NOW)
    later = NOW + timedelta(hours=2)
    newer = [candidate(stamp=later), candidate(FEED2, stamp=later)]
    refreshed = select_alerts(newer, later, first)
    assert refreshed[0].id == first[0].id
    assert refreshed[0].expires_at == first[0].expires_at
    assert select_alerts(newer, NOW + timedelta(hours=3), first) == []


def test_unrelated_urgent_events_do_not_corroborate_each_other():
    assert not select_alerts([candidate(title='Un attentat frappe le centre de Paris'),
        candidate(FEED2, title='Une fusillade dans un centre commercial à Tokyo')], NOW)


@pytest.mark.parametrize('first,second', [
    ('Un séisme de magnitude 7,2 frappe le Japon', 'Un séisme de magnitude 7,2 frappe le Chili'),
    ('Un attentat fait 10 morts à Paris', 'Un attentat fait 10 morts à Madrid'),
    ('Un attentat fait 10 morts à Paris en France', 'Un attentat fait 10 morts à Lyon en France'),
    ('Un attentat fait 10 morts dans la capitale', 'Un attentat fait 10 morts dans la capitale'),
])
def test_disaster_vocabulary_and_counts_are_not_event_identity(first, second):
    assert select_alerts([candidate(title=first), candidate(FEED2, title=second)], NOW) == []


def test_history_event_is_the_same_day_and_month_in_a_past_year():
    h = HistoricalNote(edition_date='2026-11-25', event_date='1960-11-25', lines=LINES, sources=[SOURCE])
    assert h.event_date.year == 1960
    for invalid in ['1960-11-24', '2026-11-25', '2027-11-25', '1960-1-25', '1960-11-25T00:00:00Z']:
        with pytest.raises(ValidationError):
            HistoricalNote(edition_date='2026-11-25', event_date=invalid, lines=LINES, sources=[SOURCE])


def test_history_contract_keeps_legacy_lines_but_requires_bounded_plain_text():
    assert len(HistoricalNote(edition_date='2026-11-25',event_date='1960-11-25',
        lines=LINES[:2],sources=[SOURCE]).lines)==2
    for lines in [LINES[:1], LINES + LINES, ['x' * 241, *LINES[1:]], ['<script>bad</script>', *LINES[1:]],
                  ['A line\nwith a control', *LINES[1:]], [''] + LINES[1:]]:
        with pytest.raises(ValidationError):
            HistoricalNote(edition_date='2026-11-25', event_date='1960-11-25', lines=lines, sources=[SOURCE])


def test_extra_contract_rejects_future_alerts_bad_sources_and_naive_times():
    with pytest.raises(ValidationError):
        Extras(updated_at=NOW, alerts=[alert(NOW + timedelta(minutes=1))])
    with pytest.raises(ValidationError):
        Extras(updated_at=NOW.replace(tzinfo=None))
    with pytest.raises(ValidationError):
        ExtraSource(publisher='Source', url='http://127.0.0.1/secret')
    with pytest.raises(ValidationError):
        ExtraSource(publisher='Source', url='https://localhost.localdomain/secret')
    with pytest.raises(ValidationError):
        UrgentAlert(id='a' * 12, title=TITLE, published_at=NOW,
                    expires_at=NOW + timedelta(days=1), sources=[SOURCE])
    with pytest.raises(ValidationError):
        Extras(updated_at=NOW, another_unexpected_field='bad')


def test_history_evidence_rejects_unknown_ids_and_invented_numbers():
    assert len(historical_note(output(), note_packet(), [SOURCE]).lines) == 3
    missing = output()
    missing['evidence'][1] = ['H99']
    with pytest.raises(ValueError, match='evidence'):
        historical_note(missing, note_packet(), [SOURCE])
    invented = output()
    invented['lines'][1] += ' Le coût est de 988 millions.'
    with pytest.raises(ValueError, match='number'):
        historical_note(invented, note_packet(), [SOURCE])


def test_daily_history_is_cached_and_never_replaces_articles(tmp_path):
    editions = tmp_path / 'editions'
    editions.mkdir()
    existing = editions / '2026-11-25.json'
    existing.write_text('Existing edition belongs to the daily pipeline')
    writer = Writer()
    first = update_extras(tmp_path, NOW, [], provider=writer, collector=no_feed, history_loader=fixture_loader)
    second = update_extras(tmp_path, NOW + timedelta(hours=1), [], provider=writer,
                           collector=no_feed, history_loader=fixture_loader)
    assert writer.calls == 1
    assert first.history == second.history and len(second.history) == 1
    assert existing.read_text() == 'Existing edition belongs to the daily pipeline'


def test_failed_history_attempt_is_persisted_before_request_and_not_retried(tmp_path):
    class InterruptedWriter(Writer):
        def run_history(self, packet):
            marker = json.loads((tmp_path / 'extras-health.json').read_text())
            assert marker['history_attempted_for'] == '2026-11-25'
            return super().run_history(packet)
    writer = InterruptedWriter(fail=True)
    update_extras(tmp_path, NOW, [], provider=writer, collector=no_feed, history_loader=fixture_loader)
    update_extras(tmp_path, NOW + timedelta(hours=1), [], provider=writer,
                  collector=no_feed, history_loader=fixture_loader)
    assert writer.calls == 1
    assert json.loads((tmp_path / 'extras-health.json').read_text())['history_state'] == 'attempt_already_used'


def test_alert_checks_never_configure_or_call_an_ai_provider(tmp_path, monkeypatch):
    def forbidden():
        raise AssertionError('AI must not be configured for alerts')
    monkeypatch.setattr('generator.app.providers.configured', forbidden)
    writer = Writer()
    result = update_extras(tmp_path, NOW, [], alerts_only=True, provider=writer, collector=no_feed)
    assert writer.calls == 0 and result.history == []


def test_source_failure_preserves_only_unexpired_alerts(tmp_path):
    (tmp_path / 'extras.json').write_text(Extras(updated_at=NOW, alerts=[alert()]).model_dump_json())
    def unavailable(*args):
        raise RuntimeError('Synthetic feed outage')
    first = update_extras(tmp_path, NOW + timedelta(hours=1), [], alerts_only=True, collector=unavailable)
    assert len(first.alerts) == 1
    later = update_extras(tmp_path, NOW + timedelta(hours=4), [], alerts_only=True, collector=unavailable)
    assert later.alerts == []


def test_expired_event_is_not_reissued_when_rss_rewrites_timestamp(tmp_path):
    def feed_at(stamp):
        return lambda feeds, now: ([candidate(stamp=stamp), candidate(FEED2, stamp=stamp)], {})
    first = update_extras(tmp_path, NOW, [], alerts_only=True, collector=feed_at(NOW))
    assert first.alerts
    update_extras(tmp_path, NOW + timedelta(hours=4), [], alerts_only=True, collector=no_feed)
    later = update_extras(tmp_path, NOW + timedelta(hours=5), [], alerts_only=True,
                          collector=feed_at(NOW + timedelta(hours=5)))
    assert not later.alerts


def test_reviewed_november_24_entry_is_sourced_and_needs_no_model():
    note = reviewed_note(date(2026, 11, 24))
    assert note.event_date == date(1969, 11, 24) and 2 <= len(note.lines) <= 3
    assert any(source.publisher == 'NASA' for source in note.sources)
    assert reviewed_note(date(2026, 11, 25)) is None


def test_new_history_cannot_expand_into_a_long_article():
    long_output = {'lines': LINES, 'evidence': [[f'H{i+1}'] for i in range(6)]}
    with pytest.raises(ValueError):
        historical_note(long_output, note_packet(), [SOURCE])


def test_cached_legacy_history_is_compacted_without_spending_another_attempt(tmp_path):
    note = HistoricalNote(edition_date='2026-11-25',event_date='1960-11-25',
        lines=LINES,sources=[SOURCE])
    original = Extras(updated_at=NOW,history=[note])
    (tmp_path/'extras.json').write_text(original.model_dump_json())
    writer = Writer()
    updated = update_extras(tmp_path,NOW,[],provider=writer,collector=no_feed,
        history_loader=lambda day:pytest.fail('Cached history must not fetch another event'))
    compact = updated.history[0]
    assert 2 <= len(compact.lines) <= 3 and compact.lines == LINES[:len(compact.lines)]
    assert compact.event_date == note.event_date and compact.sources == note.sources
    assert writer.calls == 0
    assert compact_history(compact) == compact


def test_calendar_loader_checks_year_sources_and_context_before_generation():
    page = {'title': 'Laboratoire expérimental de Portville',
            'extract': ('En 1960, le laboratoire expérimental de Portville a ouvert ses portes pour réunir '
                        'les chercheurs de plusieurs instituts, avec des salles communes, des instruments '
                        'partagés et un programme de formation destiné aux techniciens des équipes.'),
            'content_urls': {'desktop': {'page': SOURCE.url}}}
    class Calendar:
        def get(self, url, limit):
            assert url.endswith('/events/11/25') and limit <= 2000000
            return json.dumps({'events': [
                {'year': 2030, 'text': LINES[0], 'pages': [page]},
                {'year': 1960, 'text': LINES[0], 'pages': [page]},
                {'year': 1950, 'text': LINES[0], 'pages': [{**page, 'content_urls': None}]},
            ]}).encode()
    packet, sources = load_history_event(date(2026, 11, 25), Calendar())
    assert packet['event_date'] == '1960-11-25'
    assert len(sources) == 2 and all(source.url.startswith('https://fr.wikipedia.org/') for source in sources)


def test_history_prunes_to_seven_days_and_invalid_cache_is_optional(tmp_path):
    (tmp_path / 'extras.json').write_text('{broken')
    result = update_extras(tmp_path, NOW, [], alerts_only=True, collector=no_feed)
    assert result.history == []
    old = HistoricalNote(edition_date='2026-11-18', event_date='1960-11-18', lines=LINES, sources=[SOURCE])
    (tmp_path / 'extras.json').write_text(Extras(updated_at=NOW - timedelta(days=7), history=[old]).model_dump_json())
    result = update_extras(tmp_path, NOW, [], alerts_only=True, collector=no_feed)
    assert result.history == []


@pytest.mark.parametrize('relative', ["l’an précédent", "l'année suivante", 'la veille',
                                     'le lendemain', 'deux ans plus tôt', '3 mois plus tard'])
def test_history_requires_absolute_chronology(relative):
    result = output()
    result['lines'][1] += ' Cela avait eu lieu ' + relative + '.'
    # Include a numeric phrase in the source so chronology, not number presence,
    # is the reason for rejection.
    packet = note_packet()
    packet['facts'][1]['text'] += ' ' + relative
    with pytest.raises(ValueError, match='absolute historical dates'):
        historical_note(result, packet, [SOURCE])


def test_history_context_ignores_generic_entities_and_other_periods():
    summary = 'Le laboratoire expérimental de Portville ouvre ses portes aux chercheurs.'
    relevant = ('En 1960, le laboratoire expérimental de Portville ouvre ses portes aux chercheurs '
                'de plusieurs instituts réunis autour de nouveaux instruments communs.')
    extract = ('Portville est la capitale du pays et possède une rivière. '
               'Le laboratoire expérimental de Portville change de directeur en 1987. ' + relevant)
    assert history_context(extract, summary, 1960) == relevant
    assert history_context(extract, summary, 1961) == ''


def dated_loader(day):
    packet = note_packet()
    packet['edition_date'] = str(day)
    packet['event_date'] = str(day.replace(year=1960))
    packet['facts'][0]['text'] = f'{day.day} {day.month} 1960 : ' + LINES[0]
    return packet, [SOURCE]


def test_next_day_is_prepared_separately_and_activated_without_ai(tmp_path, monkeypatch):
    writer = Writer()
    first = update_extras(tmp_path, NOW, [], provider=writer, collector=no_feed,
                          history_loader=dated_loader, prepare_next_day=True)
    assert writer.calls == 2
    assert [n.edition_date for n in first.history] == [NOW.date()]
    ready = PreparedHistory.model_validate_json((tmp_path/'history-ready.json').read_bytes())
    assert [n.edition_date for n in ready.history] == [NOW.date(), NOW.date()+timedelta(days=1)]
    # Repeating the evening publication spends no additional request for either
    # date, even though the most recent persisted marker belongs to tomorrow.
    update_extras(tmp_path, NOW+timedelta(hours=1), [], provider=writer,
                  collector=no_feed, history_loader=dated_loader, prepare_next_day=True)
    assert writer.calls == 2
    health = json.loads((tmp_path/'extras-health.json').read_text())
    assert health['history_ai_requests_this_run'] == 0
    assert {d:r['count'] for d,r in health['history_attempts'].items()} == {
        '2026-11-25':1, '2026-11-26':1}
    monkeypatch.setattr('generator.app.providers.configured', lambda:pytest.fail('No AI on promotion'))
    midnight = NOW.replace(hour=0)+timedelta(days=1)
    promoted = update_extras(tmp_path, midnight, [], alerts_only=True, collector=no_feed,
                             history_loader=lambda d:pytest.fail('Prepared data needs no source request'))
    assert promoted.history[0].edition_date == midnight.date()
    assert all(n.edition_date <= midnight.date() for n in promoted.history)
    health = json.loads((tmp_path/'extras-health.json').read_text())
    assert health['history_state'] == 'prepared' and health['history_ai_requests_this_run'] == 0


def test_prepared_contract_rejects_bad_dates_and_future_publication_time(tmp_path):
    note = HistoricalNote(edition_date=NOW.date()+timedelta(days=1), event_date='1960-11-26',
                           lines=LINES[:3], sources=[SOURCE])
    feed = PreparedHistory(updated_at=NOW, history=[note])
    path = tmp_path/'history-ready.json'
    path.write_text(feed.model_dump_json())
    assert cached_prepared_history(path,NOW) == feed
    with pytest.raises(ValidationError):
        PreparedHistory(updated_at=NOW-timedelta(days=1),history=[note])
    with pytest.raises(ValidationError):
        PreparedHistory(updated_at=NOW,history=[note,note])
    with pytest.raises(ValidationError):
        PreparedHistory(updated_at=NOW,history=[])
    future = feed.model_copy(update={'updated_at': NOW+timedelta(minutes=6)})
    path.write_text(future.model_dump_json())
    assert cached_prepared_history(path,NOW) is None
    with pytest.raises(ValueError):
        update_extras(tmp_path,NOW,[],alerts_only=True,prepare_next_day=True,collector=no_feed)


def test_failed_preparation_keeps_previous_healthy_file(tmp_path):
    writer = Writer()
    update_extras(tmp_path,NOW,[],provider=writer,collector=no_feed,
                  history_loader=dated_loader,prepare_next_day=True)
    path = tmp_path/'history-ready.json'
    before = path.read_bytes()
    # Tomorrow's note becomes today's cached content; another day is prepared,
    # but a failed generation must not erase that healthy download.
    later = NOW+timedelta(days=1)
    failed = Writer(fail=True)
    result = update_extras(tmp_path,later,[],provider=failed,collector=no_feed,
                           history_loader=dated_loader,prepare_next_day=True)
    assert result.history[0].edition_date == later.date()
    assert failed.calls == 1 and path.read_bytes() == before
    assert json.loads((tmp_path/'extras-health.json').read_text())['history_ready_state'] == 'unavailable'


def test_only_transient_history_failure_gets_one_delayed_retry(tmp_path):
    from generator.app.cloudflare import AiError
    class TransientWriter(Writer):
        def run_history(self,packet):
            self.calls += 1
            if self.calls == 1:
                raise AiError('Synthetic network outage',category='transient',retryable=True)
            return output()
    writer=TransientWriter()
    update_extras(tmp_path,NOW,[],provider=writer,collector=no_feed,history_loader=fixture_loader)
    update_extras(tmp_path,NOW+timedelta(minutes=10),[],provider=writer,collector=no_feed,history_loader=fixture_loader)
    assert writer.calls == 1
    assert json.loads((tmp_path/'extras-health.json').read_text())['history_state']=='retry_deferred'
    result=update_extras(tmp_path,NOW+timedelta(minutes=31),[],provider=writer,collector=no_feed,history_loader=fixture_loader)
    assert writer.calls == 2 and len(result.history) == 1
    update_extras(tmp_path,NOW+timedelta(hours=1),[],provider=writer,collector=no_feed,history_loader=fixture_loader)
    assert writer.calls == 2


def test_transient_history_retry_is_bounded_even_if_provider_stays_down(tmp_path):
    from generator.app.cloudflare import AiError
    class Down(Writer):
        def run_history(self,packet):
            self.calls+=1
            raise AiError('Synthetic upstream outage',category='transient',retryable=True,http_status=503)
    writer=Down()
    for minutes in (0,31,62,93):
        update_extras(tmp_path,NOW+timedelta(minutes=minutes),[],provider=writer,
                      collector=no_feed,history_loader=fixture_loader)
    assert writer.calls == 2
    assert json.loads((tmp_path/'extras-health.json').read_text())['history_state']=='attempt_already_used'


def test_reviewed_december_notes_replace_cached_mistake_without_ai(tmp_path,monkeypatch):
    day=datetime(2026,12,2,0,5,tzinfo=timezone.utc)
    wrong=HistoricalNote(edition_date='2026-12-01',event_date='0800-12-01',
                          lines=['Un ancien événement est décrit ici avec une chronologie insuffisante.',
                                 'Ce texte provisoire doit être remplacé par la notice relue.'],sources=[SOURCE])
    (tmp_path/'extras.json').write_text(Extras(updated_at=day-timedelta(hours=1),history=[wrong]).model_dump_json())
    monkeypatch.setattr('generator.app.providers.configured',lambda:pytest.fail('Reviewed notes require no AI'))
    result=update_extras(tmp_path,day,[],alerts_only=True,collector=no_feed)
    assert [note.event_date for note in result.history] == [date(1942,12,2),date(1955,12,1)]
    assert all(2<=len(note.lines)<=3 for note in result.history)
    assert all(source.publisher!='Source de test' for note in result.history for source in note.sources)


def test_prepared_history_uses_london_calendar_across_summer_time(tmp_path):
    summer = datetime(2026,7,1,23,30,tzinfo=timezone.utc)
    writer = Writer()
    current = update_extras(tmp_path,summer,[],provider=writer,collector=no_feed,
                            history_loader=dated_loader,prepare_next_day=True)
    assert current.history[0].edition_date == date(2026,7,2)
    ready = PreparedHistory.model_validate_json((tmp_path/'history-ready.json').read_bytes())
    assert [n.edition_date for n in ready.history] == [date(2026,7,2),date(2026,7,3)]
    before_midnight = datetime(2026,7,2,22,59,tzinfo=timezone.utc)
    before = update_extras(tmp_path,before_midnight,[],alerts_only=True,collector=no_feed)
    assert all(n.edition_date <= date(2026,7,2) for n in before.history)
    after = update_extras(tmp_path,datetime(2026,7,2,23,0,tzinfo=timezone.utc),[],
                          alerts_only=True,collector=no_feed)
    assert after.history[0].edition_date == date(2026,7,3)


def test_site_validation_checks_the_optional_prepared_file(tmp_path):
    from generator.app.publish import validate
    day=NOW.date()+timedelta(days=1)
    note=HistoricalNote(edition_date=day,event_date=day.replace(year=1960),lines=LINES[:3],sources=[SOURCE])
    ready=PreparedHistory(updated_at=NOW,history=[note])
    target=tmp_path/'history-ready.json'
    target.write_text(ready.model_dump_json())
    validate(tmp_path)
    target.write_text('{malformed')
    with pytest.raises(ValidationError):
        validate(tmp_path)
