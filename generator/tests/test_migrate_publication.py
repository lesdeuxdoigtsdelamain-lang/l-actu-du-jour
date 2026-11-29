"""Versioned publication migration preserves installed-reader data exactly."""
from datetime import date, datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from generator.app import migrate_publication
from generator.app.models import Article, Edition, Source
from generator.app.publish import put, validate

NOW = datetime(2026, 11, 29, 19, 0, tzinfo=timezone.utc)


def edition(day):
    # Deliberately synthetic fixture; legacy length and paragraph limits apply.
    paragraph = ' '.join(['Ce texte fictif sert uniquement à vérifier la migration des fichiers publics.'] * 6)
    paragraphs = [paragraph] * 6
    count = len(' '.join(paragraphs).split())
    article = Article(id='fictional-migration-article', category='Monde',
        title='Une publication fictive vérifie la migration des archives',
        paragraphs=paragraphs, word_count=count, minutes=round(count / 170),
        source_refs=[Source(publisher='Source technique de test',
            url='https://www.francetvinfo.fr/test-migration', language='fr', published_at=NOW)])
    return Edition(edition_id=f'{day}-fr-FR', edition_date=day, generated_at=NOW,
        status='partielle', articles=[article], minutes=article.minutes)


def snapshot(path):
    return {str(item.relative_to(path)): item.read_bytes()
            for item in path.rglob('*') if item.is_file()}


def legacy_site(path):
    put(path, edition(date(2026, 11, 28)), NOW)
    put(path, edition(date(2026, 11, 29)), NOW)
    # Include the optional public state copied by the bootstrap. These simple
    # payloads are valid legacy JSON, not live news or religious fixtures.
    (path/'extras.json').write_text(json.dumps({
        'schema_version': 1, 'updated_at': NOW.isoformat(), 'alerts': [], 'history': []}))
    for name in ('editorial-memory.json', 'health.json', 'extras-health.json', 'hadith-health.json'):
        (path/name).write_bytes(b'{"synthetic_state": true}\n')
    (path/'index.html').write_bytes(b'<p>Static download page remains at the root.</p>')
    validate(path)
    return path


def test_bootstrap_preserves_legacy_bytes_and_manifest_hashes(tmp_path):
    site = legacy_site(tmp_path/'site')
    before = snapshot(site)
    assert migrate_publication.bootstrap(site)
    expected = {name: raw for name, raw in before.items()
                if Path(name).parts[0] in migrate_publication.COPY_NAMES}
    assert snapshot(site/'v2') == expected
    assert {name: raw for name, raw in snapshot(site).items()
            if not name.startswith('v2/')} == before
    assert not (site/'v2'/'index.html').exists()
    manifest = json.loads((site/'v2'/'latest.json').read_bytes())
    assert manifest['sha256'] == sha256((site/'v2'/manifest['path']).read_bytes()).hexdigest()
    validate(site)


def test_existing_versioned_publication_is_never_overwritten(tmp_path):
    site = legacy_site(tmp_path/'site')
    migrate_publication.bootstrap(site)
    put(site/'v2', edition(date(2026, 11, 30)), NOW)
    before = snapshot(site/'v2')
    (site/'health.json').write_bytes(b'{"different_legacy_state": true}\n')
    assert migrate_publication.bootstrap(site) is False
    assert snapshot(site/'v2') == before
    assert (site/'health.json').read_bytes() == b'{"different_legacy_state": true}\n'


def test_invalid_source_hash_stops_before_creating_any_versioned_directory(tmp_path):
    site = legacy_site(tmp_path/'site')
    old = site/'editions'/'2026-11-29.json'
    old.write_bytes(old.read_bytes() + b'\n')  # JSON is valid but its hash changed.
    before = snapshot(site)
    with pytest.raises(ValueError, match='hash mismatch'):
        migrate_publication.bootstrap(site)
    assert snapshot(site) == before
    assert not (site/'v2').exists()
    assert not list(site.glob('.v2-bootstrap-*'))


def test_failed_copy_cleans_staging_and_never_presents_a_partial_v2(tmp_path, monkeypatch):
    site = legacy_site(tmp_path/'site')
    before = snapshot(site)
    real_copy = migrate_publication.shutil.copy2

    def interrupted_copy(source, destination, *args, **kwargs):
        if Path(source).name == 'archive.json':
            raise OSError('Synthetic interrupted copy')
        return real_copy(source, destination, *args, **kwargs)

    monkeypatch.setattr(migrate_publication.shutil, 'copy2', interrupted_copy)
    with pytest.raises(OSError, match='interrupted copy'):
        migrate_publication.bootstrap(site)
    assert snapshot(site) == before
    assert not (site/'v2').exists()
    assert not list(site.glob('.v2-bootstrap-*'))


def test_invalid_existing_v2_is_reported_without_replacing_it(tmp_path):
    site = legacy_site(tmp_path/'site')
    migrate_publication.bootstrap(site)
    (site/'v2'/'latest.json').write_bytes(b'{broken')
    before = snapshot(site)
    with pytest.raises(ValueError):
        migrate_publication.bootstrap(site)
    assert snapshot(site) == before


def test_first_checkout_can_initialize_before_first_news_publication(tmp_path):
    site = tmp_path/'site'
    site.mkdir()
    (site/'index.html').write_bytes(b'<p>Download page</p>')
    assert migrate_publication.bootstrap(site)
    assert (site/'v2').is_dir() and snapshot(site/'v2') == {}
    assert migrate_publication.bootstrap(site) is False


def test_ci_restore_includes_complete_versioned_state(tmp_path, monkeypatch):
    from generator.app import ci_state

    runner_temp = tmp_path/'runner'
    previous = legacy_site(runner_temp/'ladj-public-state'/'site')
    migrate_publication.bootstrap(previous)
    (previous/'v2'/'portraits-health.json').write_bytes(b'{"ai_calls": 0}\n')
    root = tmp_path/'checkout'
    (root/'site').mkdir(parents=True)
    (root/'site'/'index.html').write_bytes(b'<p>Current application download</p>')
    monkeypatch.setenv('GITHUB_ACTIONS', 'true')
    monkeypatch.setenv('RUNNER_TEMP', str(runner_temp))
    monkeypatch.setattr(ci_state, 'ROOT', root)
    monkeypatch.setattr(ci_state.sys, 'argv', ['ci_state', 'restore'])
    monkeypatch.setattr(ci_state, 'git', lambda *args, **kwargs: SimpleNamespace(returncode=0))
    ci_state.main()
    assert snapshot(root/'site'/'v2') == snapshot(previous/'v2')
    assert (root/'site'/'index.html').read_bytes() == b'<p>Current application download</p>'
    validate(root/'site')
