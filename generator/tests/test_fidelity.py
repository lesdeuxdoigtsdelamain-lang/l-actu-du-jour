"""A drafted report is publishable only after a counted source-based review.

All people and articles in these fixtures are synthetic. The assertions test
the publication boundary, not the factual judgment of a live language model.
"""
from copy import deepcopy
from datetime import date, datetime, timezone
import sys

import pytest

from generator.app import main as runner
from generator.app import revise
from generator.app.cloudflare import AiError
from generator.app.ingest import Candidate
from generator.app.models import Article, Edition, Source
from generator.app.publish import put, validate
from generator.app.sources import Feed


NOW = datetime(2026, 12, 2, 8, 0, tzinfo=timezone.utc)
DAY = date(2026, 12, 1)
STAMP = datetime(2026, 12, 1, 18, 0, tzinfo=timezone.utc)
FEED = Feed('fidelity', 'Journal fictif', 'https://www.rfi.fr/fr/rss', 'fr',
            'Monde', ('www.rfi.fr',), 'rss')
TITLE = 'Le gouvernement prépare une réforme des démarches administratives'
URL = 'https://www.rfi.fr/fr/test/source-fidelity'
FACTS = [
    {'id': 'source-original:role', 'source_id': 'source-original', 'text':
     'Camille Durand dirige le gouvernement comme Première ministre. Elle propose une réforme des '
     'services administratifs, présentée au Parlement pour examen. Les mesures concernant les '
     'guichets restent en discussion avec les administrations et ne sont pas encore adoptées.'},
    {'id': 'source-original:limits', 'source_id': 'source-original', 'text':
     'Les associations auditionnées souhaitent que les personnes rencontrant des difficultés avec '
     'les outils numériques puissent recevoir une assistance. Les parlementaires doivent encore '
     'discuter du dispositif. Le gouvernement ne donne pour le moment ni budget final ni date '
     'de mise en application de cette réforme. Le texte reste une proposition soumise aux débats '
     'et les administrations pourront faire connaître leurs observations pendant cet examen.'},
]
SOURCES = [{'id': 'source-original', 'publisher': FEED.publisher, 'url': URL,
            'language': 'fr', 'published_at': STAMP.isoformat()}]
DRAFT = {'titre': TITLE, 'paragraphes': [
    'La ministre de l’Intelligence artificielle Camille Durand a présenté une réforme visant à '
    'faciliter les démarches administratives. Le projet concerne les services publics et doit '
    'encore être examiné par le Parlement. La responsable explique vouloir améliorer l’accès '
    'aux guichets, tandis que les modalités pratiques restent à définir avec les administrations concernées.',
    'Les associations consultées demandent des garanties sur l’accompagnement des personnes peu '
    'à l’aise avec les outils numériques. Le texte prévoit une phase de discussion avant toute '
    'mise en œuvre. Les autorités n’ont annoncé ni date d’entrée en vigueur ni budget définitif, '
    'et plusieurs questions doivent encore être tranchées lors de l’examen parlementaire.',
], 'preuves': [['PREUVE_A'], ['PREUVE_B']]}
CORRECTED = deepcopy(DRAFT)
CORRECTED['paragraphes'][0] = CORRECTED['paragraphes'][0].replace(
    'La ministre de l’Intelligence artificielle', 'La Première ministre')


def candidate():
    return Candidate('candidate-fidelity', TITLE, '', URL, STAMP, FEED)


class Provider:
    max_calls = 18
    usage_neurons = 0

    def __init__(self, *, draft=None, reviewed=None, failure=None, calls=0):
        self.calls = calls
        self.draft_calls = 0
        self.review_calls = 0
        self.draft = deepcopy(DRAFT if draft is None else draft)
        self.reviewed = deepcopy(CORRECTED if reviewed is None else reviewed)
        self.failure = failure
        self.review_packets = []

    def run(self, packet):
        assert self.calls < self.max_calls
        self.calls += 1
        self.draft_calls += 1
        return deepcopy(self.draft)

    def review_article(self, packet):
        assert self.calls < self.max_calls
        self.calls += 1
        self.review_calls += 1
        self.review_packets.append(deepcopy(packet))
        if self.failure:
            raise self.failure
        return deepcopy(self.reviewed)


def test_review_corrects_person_role_using_original_evidence_before_publication():
    provider = Provider()
    errors = []
    result, records = runner.draft(candidate(), FACTS, SOURCES, provider, [], errors,
                                   edition_day=NOW.date())
    assert result is not None and records == [] and errors == []
    assert result.paragraphs == CORRECTED['paragraphes']
    assert 'Intelligence artificielle' not in ' '.join(result.paragraphs)
    assert provider.draft_calls == provider.review_calls == 1 and provider.calls == 2
    packet = provider.review_packets[0]
    assert packet['draft'] == DRAFT
    assert [fact['id'] for fact in packet['facts']] == ['PREUVE_A', 'PREUVE_B']
    assert [fact['text'] for fact in packet['facts']] == [fact['text'] for fact in FACTS]
    assert packet['source_names'] == [FEED.publisher]
    assert packet['event_title'] == TITLE
    assert str(packet['edition_date']) == str(NOW.date())
    assert packet['source_publication_dates'] == [STAMP.isoformat()]
    assert all('source-original:' not in ref for refs in packet['draft']['preuves'] for ref in refs)


@pytest.mark.parametrize('defect', ['new_number', 'unknown_reference', 'unproven_paragraph',
                                   'extra_paragraph', 'english_title', 'inline_unknown_reference'])
def test_review_output_must_pass_the_same_publication_gates(defect):
    bad = deepcopy(CORRECTED)
    if defect == 'new_number':
        bad['paragraphes'][0] += ' Le budget atteint 999 millions de dollars.'
    elif defect == 'unknown_reference':
        bad['preuves'][0] = ['PREUVE_Z']
    elif defect == 'unproven_paragraph':
        bad['preuves'] = bad['preuves'][:1]
    elif defect == 'extra_paragraph':
        bad['paragraphes'].append('Les participants attendent maintenant les prochaines séances publiques '
                                 'pour présenter leurs observations sur le projet administratif.')
        bad['preuves'].append(['PREUVE_B'])
    elif defect == 'english_title':
        bad['titre'] = 'The government presents its new plan for public services after the talks'
    else:
        bad['paragraphes'][0] += ' PREUVE_Z'
    provider = Provider(reviewed=bad)
    errors = []
    result, records = runner.draft(candidate(), FACTS, SOURCES, provider, [], errors)
    assert result is None and records == []
    assert provider.review_calls >= 1 and provider.calls <= provider.max_calls
    assert errors, 'An invalid reviewed response must leave a diagnostic'


@pytest.mark.parametrize('category,retryable', [('transient', True), ('authentication', False),
                                              ('invalid_response', True)])
def test_failed_review_never_releases_the_unreviewed_draft(category, retryable):
    provider = Provider(failure=AiError('Synthetic failed review',
                                      category=category, retryable=retryable))
    errors = []
    if retryable:
        result, records = runner.draft(candidate(), FACTS, SOURCES, provider, [], errors)
        assert result is None and records == [] and errors
    else:
        with pytest.raises(AiError) as failure:
            runner.draft(candidate(), FACTS, SOURCES, provider, [], errors)
        assert failure.value.category == category
    assert provider.review_calls >= 1 and provider.calls <= provider.max_calls


def test_existing_draft_is_reviewed_without_spending_a_generation_call():
    initial = deepcopy(DRAFT)
    initial['preuves'] = [[FACTS[0]['id']], [FACTS[1]['id']]]
    before = deepcopy(initial)
    provider = Provider()
    result, records = runner.draft(candidate(), FACTS, SOURCES, provider, [], [],
                                   edition_day=DAY, initial_output=initial)
    assert result is not None and records == []
    assert result.paragraphs == CORRECTED['paragraphes']
    assert provider.draft_calls == 0 and provider.review_calls == provider.calls == 1
    assert provider.review_packets[0]['draft'] == DRAFT
    assert initial == before


def test_existing_draft_cannot_bypass_a_failed_review():
    initial = deepcopy(DRAFT)
    initial['preuves'] = [[FACTS[0]['id']], [FACTS[1]['id']]]
    provider = Provider(failure=AiError('Synthetic unavailable review',
                                      category='transient', retryable=True))
    errors = []
    result, records = runner.draft(candidate(), FACTS, SOURCES, provider, [], errors,
                                   edition_day=DAY, initial_output=initial)
    assert result is None and records == [] and errors
    assert provider.review_calls >= 1 and provider.draft_calls <= 1
    assert provider.calls <= 3


def output_with_words(count, key):
    tokens = [key + chr(97 + i // 26) + chr(97 + i % 26) for i in range(count)]
    return {'titre': TITLE,
            'paragraphes': [' '.join(tokens[:count // 2]), ' '.join(tokens[count // 2:])],
            'preuves': [['PREUVE_A'], ['PREUVE_B']]}


def test_reviewed_text_controls_word_count_and_reading_minutes():
    draft = output_with_words(270, 'draft')
    reviewed = output_with_words(250, 'reviewed')
    provider = Provider(draft=draft, reviewed=reviewed)
    result, _ = runner.draft(candidate(), FACTS, SOURCES, provider, [], [])
    assert result is not None
    assert result.word_count == 250 and result.minutes == 1
    assert result.paragraphs == reviewed['paragraphes'] and len(result.paragraphs) == 2
    assert provider.calls == 2 and provider.review_calls == 1


def test_last_writer_slot_cannot_publish_without_budget_for_review():
    provider = Provider(calls=17)
    result, records = runner.draft(candidate(), FACTS, SOURCES, provider, [], [])
    assert result is None and records == []
    assert provider.calls <= provider.max_calls and provider.review_calls == 0


def test_maintenance_keeps_previous_article_and_manifests_when_review_fails(monkeypatch, tmp_path):
    body = CORRECTED['paragraphes']
    count = len(' '.join(body).split())
    old = Article(id='existing-fidelity-article', category='Monde', title=TITLE,
                  paragraphs=body, source_refs=[Source(**{k: v for k, v in SOURCES[0].items() if k != 'id'})],
                  word_count=count, minutes=max(1, round(count / 170)))
    existing = Edition(edition_id=f'{DAY}-fr-FR', edition_date=DAY, generated_at=STAMP,
                       status='partielle', articles=[old], minutes=old.minutes)
    put(tmp_path, existing, STAMP)
    protected = [tmp_path / 'editions' / f'{DAY}.json', tmp_path / 'latest.json', tmp_path / 'archive.json']
    before = {path: path.read_bytes() for path in protected}
    provider = Provider(failure=AiError('Synthetic review timeout', category='transient', retryable=True))

    class FixedDateTime(datetime):
        @classmethod
        def now(cls, tz=None):
            return NOW if tz else NOW.replace(tzinfo=None)

    monkeypatch.setattr(revise, 'datetime', FixedDateTime)
    monkeypatch.setattr(revise, 'load', lambda path: [FEED])
    monkeypatch.setattr(revise, 'configured', lambda: provider)
    monkeypatch.setattr(revise, 'Fetcher', lambda hosts: object())
    monkeypatch.setattr(revise, 'make_facts', lambda *args: (deepcopy(FACTS), deepcopy(SOURCES)))
    monkeypatch.setattr(sys, 'argv', ['revise', '--site', str(tmp_path), '--recent', '1'])
    assert revise.main() == 0
    assert provider.review_calls >= 1
    assert all(path.read_bytes() == raw for path, raw in before.items())
    validate(tmp_path)
