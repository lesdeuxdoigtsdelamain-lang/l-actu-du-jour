"""Revisit recent editions from their real sources, retaining every healthy item.

This explicit maintenance command never treats our previous prose as evidence,
does not create a new dated edition, and does not modify legacy publications.
"""
from dataclasses import replace
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo
import argparse
import json

from .briefing import is_roundup, prepare_roundup
from .depth import bounded_facts, writing_plan
from .evidence import make_facts
from .fetch import Fetcher
from .ingest import Candidate
from .models import Edition, Source
from .providers import configured, AiError
from .publish import atomic, put, validate, health
from .sources import load

ROOT = Path(__file__).resolve().parents[2]
LONDON = ZoneInfo('Europe/London')


def candidates_from_refs(refs, title, category, day, feeds):
    candidates = []
    if not isinstance(refs, (list, tuple)):
        return candidates
    for item in refs:
        try:
            source = item if isinstance(item, Source) else Source.model_validate(item)
        except (ValueError, TypeError):
            continue
        if source.published_at.astimezone(LONDON).date() > day:
            continue
        host = urlsplit(source.url).hostname
        choices = [feed for feed in feeds if host in feed.hosts]
        feed = next((f for f in choices if f.publisher == source.publisher),
                    choices[0] if choices else None)
        if feed is None:
            continue
        # Empty description is deliberate: a prior AI paragraph must never
        # become an apparent RSS quotation supporting its own new version.
        candidates.append(Candidate(sha256(source.url.encode()).hexdigest()[:22],
            title, '', source.url, source.published_at,
            replace(feed, category=category, language=source.language)))
    return candidates


def revise_edition(site, existing, now, provider, feeds, *, review_existing=False):
    from .main import draft, complete, ai_usage, load_memory
    site = Path(site)
    day = existing.edition_date
    memory = load_memory(site)
    source_http = Fetcher({host for feed in feeds for host in feed.hosts})
    revised, errors, diagnostics = [], [], []
    records = None
    exhausted = provider is None
    for old in existing.articles:
        report = {'id': old.id, 'before_words': old.word_count,
                  'after_words': old.word_count, 'state': 'retained'}
        candidate = None
        facts, sources, topics = [], [], []
        try:
            if not exhausted and provider.calls < provider.max_calls:
                if is_roundup(old):
                    seeds = []
                    for topic in memory.get(str(day), []):
                        if not isinstance(topic, dict):
                            continue
                        seeds.extend(candidates_from_refs(topic.get('source_refs', []),
                            topic.get('title', ''), 'France', day, feeds))
                    prepared = prepare_roundup(seeds, source_http, day, make_facts_fn=make_facts,
                                                previous_articles=[])
                    if prepared is not None:
                        candidate, facts, sources, topics = prepared
                else:
                    seeds = candidates_from_refs(old.source_refs, old.title, old.category, day, feeds)
                    if seeds:
                        candidate = seeds[0]
                        facts, sources = make_facts(candidate, seeds[1:], source_http)
                        facts = bounded_facts(facts)
        except Exception as error:
            # Maintenance must isolate a failing publisher or corrupt memory
            # entry. Record only the error type, never source bodies or secrets.
            errors.append(f'revision_source_error:{type(error).__name__}')
            revised.append(old)
            report['reason'] = 'source_retrieval_failed'
            diagnostics.append(report)
            continue
        if candidate is None or len(facts) < 2 or sum(len(f['text'].split()) for f in facts) < 100:
            report['reason'] = ('provider_limit' if exhausted or provider.calls >= provider.max_calls
                                else 'insufficient_retrieved_evidence')
            revised.append(old)
            diagnostics.append(report)
            continue
        mode = 'tour_france' if is_roundup(old) else 'article'
        plan = writing_plan(facts, sources, mode=mode, topics=topics)
        report.update({'format': plan['format'], 'evidence_words': plan['evidence_words']})
        others = [a for a in [*revised, *existing.articles] if a.id != old.id]
        # Existing prose is an untrusted draft for the reviewer, never source
        # evidence. Roundups are rebuilt to keep each topic aligned to its facts.
        initial = None
        if review_existing and mode == 'article':
            initial = {'titre': old.title, 'paragraphes': old.paragraphs,
                       'preuves': [[fact['id'] for fact in facts] for _ in old.paragraphs]}
        try:
            fresh, new_records = draft(candidate, facts, sources, provider, others, errors,
                                       mode=mode, topics=topics, edition_day=day, initial_output=initial)
        except AiError as error:
            errors.append(str(error))
            exhausted = not error.retryable
            fresh = None
        if fresh is None:
            revised.append(old)
            report['reason'] = 'quality_or_provider_rejection'
        else:
            fresh = fresh.model_copy(update={'id': old.id, 'image': old.image, 'category': old.category})
            revised.append(fresh)
            report.update({'state': 'revised', 'after_words': fresh.word_count})
            if is_roundup(old):
                records = new_records
        diagnostics.append(report)
        print(f"Révision {old.id}: {report['state']}, {old.word_count} -> {report['after_words']} mots.", flush=True)
    result = Edition.model_validate(existing.model_copy(update={
        'articles': revised, 'generated_at': now,
        'minutes': sum(a.minutes for a in revised),
    }).model_dump())
    # A failed optional rewrite must not remove a story, a required region, or
    # a valid publication. All writes occur only after this final contract gate.
    if len(result.articles) != len(existing.articles) or (
            existing.status == 'complete' and not complete(result.articles)):
        result, records = existing, None
        for item in diagnostics:
            item.update(state='retained', after_words=item['before_words'], reason='edition_contract')
    if records is not None:
        memory[str(day)] = records
    return result, memory, {**ai_usage(provider, errors), 'revision_details': diagnostics}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--site', type=Path, default=ROOT/'site'/'v2')
    parser.add_argument('--recent', type=int, choices=(1, 2), default=1)
    parser.add_argument('--review-existing', action='store_true',
                        help='Relire les textes existants contre leurs sources, sans les régénérer inutilement')
    args = parser.parse_args()
    validate(args.site)
    now = datetime.now(timezone.utc)
    today = now.astimezone(LONDON).date()
    entries = [Edition.model_validate_json(p.read_bytes())
               for p in (args.site/'editions').glob('*.json')]
    entries = sorted((e for e in entries if 0 <= (today-e.edition_date).days <= 6),
                     key=lambda e: e.edition_date, reverse=True)[:args.recent]
    if not entries:
        parser.error('Aucune édition récente à réviser.')
    feeds = load(ROOT/'config'/'sources.json')
    for index, previous in enumerate(entries):
        # At most two explicitly requested editions, each with the existing
        # 18-call/65k-token safeguards. This command is never a scheduled retry.
        provider = configured()
        result, memory, usage = revise_edition(args.site, previous, now, provider, feeds,
                                              review_existing=args.review_existing)
        changed = result.articles != previous.articles
        if changed:
            put(args.site, result, now, prune=False)
            atomic(args.site/'editorial-memory.json',
                   (json.dumps(memory, ensure_ascii=False, indent=2)+'\n').encode())
        reason = (f'Révision documentée du {previous.edition_date}: '
                  f"{sum(x['state']=='revised' for x in usage['revision_details'])} articles revus, "
                  f'{len(result.articles)} articles conservés au total.')
        diagnostic = {'checked_at': now.isoformat(), 'date': str(previous.edition_date),
                      'state': 'revised' if changed else 'retained', 'ai_usage': usage}
        atomic(args.site/f'revision-health-{previous.edition_date}.json',
               (json.dumps(diagnostic, ensure_ascii=False, indent=2)+'\n').encode())
        if index == 0:
            health(args.site, now, 'success' if result.status == 'complete' else 'partial', reason, {}, usage)
        validate(args.site)
        print(reason + ' AI ' + json.dumps(usage, ensure_ascii=False), flush=True)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
