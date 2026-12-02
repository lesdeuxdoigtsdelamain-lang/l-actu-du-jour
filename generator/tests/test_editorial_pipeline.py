"""Editorial contract regressions with synthetic articles and no external calls."""
from copy import deepcopy
from dataclasses import replace
from datetime import date, datetime, timezone
from hashlib import sha256
import json
import sys

import pytest

from generator.app import main as runner
from generator.app.briefing import is_roundup
from generator.app.diversity import article_region, is_morocco_article
from generator.app.ingest import Candidate
from generator.app.models import Article, Edition, Source
from generator.app.publish import put, validate
from generator.app.sources import Feed


NOW=datetime(2026,11,20,21,0,tzinfo=timezone.utc)
TODAY=NOW.date()
FEED=Feed('test','Source fictive','https://www.rfi.fr/fr/rss','fr','Monde',('www.rfi.fr',),'rss')


def words(key,count):
    # Separate synthetic vocabularies prevent accidental lexical duplicates.
    return [key+chr(97+(i//26)%26)+chr(97+i%26) for i in range(count)]


def article(key,title=None,category='Monde',count=500,day=TODAY,paragraph_count=6):
    title=title or f'Des observations détaillées concernent le dossier {key}'
    body=title.split()+words(key,count-len(title.split()))
    paragraphs=[]
    for i in range(paragraph_count):
        left=i*count//paragraph_count
        right=(i+1)*count//paragraph_count
        paragraphs.append(' '.join(body[left:right]))
    return Article(id=f'fixture-{key}-article',category=category,title=title,paragraphs=paragraphs,
                   source_refs=[Source(publisher='Source fictive',url=f'https://www.rfi.fr/fr/test/{key}',
                                       language='fr',published_at=datetime.combine(day,NOW.timetz()))],
                   word_count=count,minutes=max(1,min(7,round(count/170))))


def france(key='francebrief',day=TODAY,count=240,paragraph_count=4):
    return article(key,'Tour de l’actu en France — actualités du jour','France',count,day,paragraph_count)


def uk(key='britishnews',day=TODAY,count=500):
    return article(key,'Le Royaume-Uni annonce un accord pour les échanges commerciaux','Royaume-Uni',count=count,day=day)


def edition(articles,day=TODAY):
    return Edition(edition_id=f'{day}-fr-FR',edition_date=day,generated_at=NOW,
                   status='complete' if len(articles)>=5 else 'partielle',articles=articles,
                   minutes=sum(a.minutes for a in articles))


def candidate(key,title,category='Monde'):
    return Candidate(f'candidate-{key}-news',title,'Une description technique fictive sans aucune actualité réelle.',
                     f'https://www.rfi.fr/fr/test/candidate-{key}',NOW,replace(FEED,category=category))


def facts_for(c,*_):
    facts=[{'id':f'{c.id}:{i}','source_id':c.id,'text':' '.join(words('evidence'+chr(97+i),80))}
           for i in range(6)]
    sources=[{'id':c.id,'publisher':FEED.publisher,'url':c.url,'language':'fr','published_at':NOW.isoformat()}]
    return facts,sources


class Provider:
    max_calls=18
    usage_neurons=0
    def __init__(self,outputs=()):
        self.calls=0;self.review_calls=0;self.outputs=list(outputs)
    def run(self,packet):
        self.calls+=1
        return self.outputs.pop(0)
    def review_article(self,packet):
        self.calls+=1
        self.review_calls+=1
        return deepcopy(packet['draft'])
    @property
    def draft_calls(self):
        return self.calls-self.review_calls


def complete_articles(prefix='',day=TODAY):
    return [france(prefix+'brief',day),uk(prefix+'british',day),
            *[article(prefix+key,day=day) for key in ('asteroid','energy','forest','medicine')]]


def freeze_now(monkeypatch):
    class FixedDateTime(datetime):
        @classmethod
        def now(cls,tz=None):return NOW if tz else NOW.replace(tzinfo=None)
    monkeypatch.setattr(runner,'datetime',FixedDateTime)


def test_repair_removes_same_day_and_previous_day_repetitions_and_hidden_morocco():
    earlier=article('oldstory','Le classement de cette université progresse dans une étude internationale')
    repeated=earlier.model_copy(update={'id':'fixture-repeated-prior',
        'source_refs':[earlier.source_refs[0].model_copy(update={'url':'https://www.rfi.fr/fr/test/another-source'})]})
    first=article('distinct','Des astronomes détectent des pulsars dans une autre galaxie')
    repeated_today=first.model_copy(update={'id':'fixture-repeated-today',
        'source_refs':[first.source_refs[0].model_copy(update={'url':'https://www.rfi.fr/fr/test/other-report'})]})
    morocco=article('hospital','Laâyoune : les travaux du nouvel hôpital avancent','Santé')
    hidden=article('troops','Le Maroc propose une participation à la mission de Gaza','Monde musulman')
    existing=edition([morocco,hidden,repeated,first,repeated_today,uk(),france(),article('volcano')])
    kept,reasons=runner.seed_articles(existing,[earlier])
    ids={a.id for a in kept}
    assert morocco.id in ids and first.id in ids
    assert not ids & {hidden.id,repeated.id,repeated_today.id}
    assert sum(is_morocco_article(a) for a in kept)==1
    assert next(a for a in kept if a.id==morocco.id).category=='Maroc'
    assert any('déjà traité' in reason for reason in reasons)


def test_edition_can_be_complete_without_any_morocco_article():
    articles=complete_articles()
    assert runner.complete(articles)
    assert sum(is_morocco_article(a) for a in articles)==0
    assert len(articles)==6


def test_full_old_edition_reserves_and_fills_france_and_uk_slots(monkeypatch,tmp_path):
    old=[article('older'+chr(97+i),count=450) for i in range(8)]
    put(tmp_path,edition(old),NOW)
    uk_candidate=candidate('british','Le Royaume-Uni présente un accord commercial','Royaume-Uni')
    round_candidate=candidate('french','Tour de l’actu en France — actualités du jour','France')
    monkeypatch.setattr(runner,'collect',lambda feeds,now:([uk_candidate],{}))
    monkeypatch.setattr(runner,'make_facts',facts_for)
    monkeypatch.setattr(runner,'find',lambda *args:None)
    monkeypatch.setattr(runner,'prepare_roundup',lambda *args,**kwargs:(round_candidate,[],[],[]))
    def draft(c,facts,sources,provider,seen,errors,**kwargs):
        provider.calls+=1
        return (france() if kwargs.get('mode')=='tour_france' else uk()),[]
    monkeypatch.setattr(runner,'draft',draft)
    result,_,_,_=runner.generate(tmp_path,NOW,Provider(),[FEED])
    assert result is not None and len(result.articles)<=7
    assert sum(is_roundup(a) for a in result.articles)==1
    assert sum(article_region(a)=='Royaume-Uni' for a in result.articles)==1
    assert len({a.id for a in result.articles})==len(result.articles)
    assert {a.id for a in result.articles} & {a.id for a in old}


def test_generated_morocco_story_cannot_bypass_cap_with_foreign_rss_category(monkeypatch,tmp_path):
    morocco=article('moroccoseed','Laâyoune : les travaux du nouvel hôpital avancent','Santé')
    put(tmp_path,edition([france(),uk(),morocco,article('seedastronomy')]),NOW)
    candidates=[candidate('hidden','Une réforme du financement sanitaire est présentée'),
                candidate('space','Des satellites observent la surface de Vénus'),
                candidate('agreement','Un accord diplomatique facilite les échanges régionaux'),
                candidate('birds','Des chercheurs étudient les migrations des oiseaux')]
    generated={candidates[0].id:article('hiddenmorocco','Dakhla : le ministre présente la réforme des soins','Santé'),
               candidates[1].id:article('distinctspace'),candidates[2].id:article('distinctagreement'),
               candidates[3].id:article('distinctbirds')}
    monkeypatch.setattr(runner,'collect',lambda feeds,now:(candidates,{}))
    monkeypatch.setattr(runner,'make_facts',facts_for)
    monkeypatch.setattr(runner,'find',lambda *args:None)
    def draft(c,facts,sources,provider,seen,errors,**kwargs):
        provider.calls+=1
        return generated[c.id],[]
    monkeypatch.setattr(runner,'draft',draft)
    result,_,_,_=runner.generate(tmp_path,NOW,Provider(),[FEED])
    assert result is not None
    assert sum(is_morocco_article(a) for a in result.articles)==1
    assert generated[candidates[0].id].id not in {a.id for a in result.articles}
    assert len(result.articles)==6


def roundup_inputs(count,topic_count=4):
    c=candidate('roundup','Tour de l’actu en France — actualités du jour','France')
    facts=[];sources=[];topics=[]
    for i in range(topic_count):
        source_id=f'topic-{i}'
        fact_id=f'{source_id}:0'
        facts.append({'id':fact_id,'source_id':source_id,'text':' '.join(words('source'+chr(97+i),80))})
        sources.append({'id':source_id,'publisher':'Source fictive','url':f'https://www.rfi.fr/fr/topic/{i}',
                        'language':'fr','published_at':NOW.isoformat()})
        topics.append({'id':source_id,'title':f'Sujet fictif {i}','fact_ids':[fact_id],'source_ids':[source_id]})
    output_article=france(count=count,paragraph_count=topic_count)
    output={'titre':c.title,'paragraphes':output_article.paragraphs,
            'preuves':[[f'topic-{i}:0'] for i in range(topic_count)]}
    return c,facts,sources,topics,output


def test_france_roundup_over_400_words_is_revised_and_never_published_oversized():
    c,facts,sources,topics,too_long=roundup_inputs(401)
    _,_,_,_,corrected=roundup_inputs(400)
    provider=Provider([too_long,corrected])
    result,records=runner.draft(c,facts,sources,provider,[],[],mode='tour_france',topics=topics)
    assert provider.draft_calls==2
    assert result is not None and result.word_count==400 and len(records)==4


@pytest.mark.parametrize('topic_count',[3,4])
def test_france_roundup_uses_one_paragraph_per_available_topic_without_padding(topic_count):
    c,facts,sources,topics,output=roundup_inputs(400,topic_count)
    packets=[]
    class CapturingProvider(Provider):
        def run(self,packet):
            packets.append(dict(packet))
            return super().run(packet)
    provider=CapturingProvider([output])
    result,records=runner.draft(c,facts,sources,provider,[],[],mode='tour_france',topics=topics)
    assert result is not None and result.word_count==400 and provider.draft_calls==1
    assert len(result.paragraphs)==len(records)==topic_count
    assert {record['id'] for record in records}=={topic['id'] for topic in topics}
    assert packets[0]['paragraph_min']==packets[0]['paragraph_max']==topic_count
    assert packets[0]['format_editorial']=='tour_france'


@pytest.mark.parametrize('topic_count',[3,4])
def test_france_roundup_rejects_a_paragraph_that_mixes_two_distinct_topics(topic_count):
    c,facts,sources,topics,output=roundup_inputs(240,topic_count)
    mixed={**output,'preuves':[[facts[0]['id'],facts[1]['id']],*output['preuves'][1:]]}
    errors=[]
    provider=Provider([mixed,mixed])
    result,records=runner.draft(c,facts,sources,provider,[],errors,mode='tour_france',topics=topics)
    assert result is None and records==[] and provider.draft_calls==2
    assert all('chaque sujet distinct' in error for error in errors)


def test_model_packet_uses_readable_fact_refs_and_restores_canonical_roundup_memory():
    c,facts,sources,topics,output=roundup_inputs(240)
    class AliasedProvider(Provider):
        def run(self,packet):
            self.calls+=1
            assert [f['id'] for f in packet['facts']]==['PREUVE_A','PREUVE_B','PREUVE_C','PREUVE_D']
            assert all('source_id' not in f and f['source']=='Source fictive' for f in packet['facts'])
            assert all(set(t)=={'title','fact_ids'} for t in packet['sujets'])
            refs=[[f['id']] for f in packet['facts']]
            assert [t['fact_ids'] for t in packet['sujets']]==refs
            paragraphs=[p+' ['+ref[0]+']' for p,ref in zip(output['paragraphes'],refs)]
            return {**output,'paragraphes':paragraphs,'preuves':refs}
    provider=AliasedProvider()
    result,records=runner.draft(c,facts,sources,provider,[],[],mode='tour_france',topics=topics)
    assert result is not None and result.word_count==240 and provider.draft_calls==1
    assert len(records)==4 and {record['id'] for record in records}=={topic['id'] for topic in topics}
    assert all('PREUVE_' not in p for p in result.paragraphs)


@pytest.mark.parametrize('marker',[' PREUVE_Z',' [PREUVE_Z]',' (PREUVE_Z)'])
def test_unknown_model_evidence_metadata_cannot_leak_to_published_prose(marker):
    c,facts,sources,topics,output=roundup_inputs(240)
    output={**output,'paragraphes':[p+marker for p in output['paragraphes']]}
    provider=Provider([output,output])
    errors=[]
    result,_=runner.draft(c,facts,sources,provider,[],errors,mode='tour_france',topics=topics)
    assert result is None and provider.draft_calls==2
    assert any('références techniques' in error for error in errors)


@pytest.mark.parametrize('marker',[' [{ref}]',' ({ref})',' {ref}',' preuves: {ref}'])
def test_trailing_known_proof_metadata_is_removed_without_changing_report_or_retrying(marker):
    c,facts,sources,topics,output=roundup_inputs(240)
    proofs=[[f'PREUVE_{chr(65+i)}'] for i in range(4)]
    generated={**output,'preuves':proofs,
               'paragraphes':[p+marker.format(ref=refs[0])
                              for p,refs in zip(output['paragraphes'],proofs)]}
    provider=Provider([generated])
    result,records=runner.draft(c,facts,sources,provider,[],[],mode='tour_france',topics=topics)
    assert result is not None and provider.draft_calls==1 and result.word_count==240
    assert result.paragraphs==output['paragraphes'] and len(records)==4


def test_known_reference_without_a_matching_paragraph_proof_is_rejected():
    c,facts,sources,topics,output=roundup_inputs(240)
    generated={**output,'preuves':[[f'PREUVE_{chr(65+i)}'] for i in range(4)],
               'paragraphes':[output['paragraphes'][0]+' PREUVE_B',*output['paragraphes'][1:]]}
    provider=Provider([generated,generated])
    errors=[]
    result,_=runner.draft(c,facts,sources,provider,[],errors,mode='tour_france',topics=topics)
    assert result is None and provider.draft_calls==2
    assert any('références techniques' in error for error in errors)


@pytest.mark.parametrize('count,paragraph_count',[(80,2),(120,2),(260,3),(420,4),(550,6),(700,7)])
def test_documented_ordinary_report_is_accepted_without_padding_retry(count,paragraph_count):
    c=candidate('concise','Une découverte scientifique fait avancer les observations astronomiques')
    facts,sources=facts_for(c)
    report=article('concisedraft',count=count,paragraph_count=paragraph_count)
    output={'titre':report.title,'paragraphes':report.paragraphs,
            'preuves':[[facts[i%len(facts)]['id']] for i in range(paragraph_count)]}
    provider=Provider([output])
    errors=[]
    result,_=runner.draft(c,facts,sources,provider,[],errors)
    assert result is not None and provider.draft_calls==1 and errors==[]
    assert result.paragraphs==report.paragraphs and result.word_count==count
    assert result.minutes==max(1,round(count/170))


@pytest.mark.parametrize('block_count,block_words,shape,count,paragraphs',[
    (2,60,'bref',120,2),
    (4,100,'synthese',270,3),
    (6,160,'analyse',80,2),
])
def test_draft_passes_its_evidence_plan_without_enforcing_the_indicated_length(
        block_count,block_words,shape,count,paragraphs):
    c=candidate('scopeplan','Une équipe publie des observations scientifiques documentées')
    facts,sources=facts_for(c)
    facts=[{**fact,'text':'Depuis '+ ' '.join(words('document'+chr(97+i),block_words-1))}
           for i,fact in enumerate(facts[:block_count])]
    report=article('plannedoutput',count=count,paragraph_count=paragraphs)
    output={'titre':report.title,'paragraphes':report.paragraphs,
            'preuves':[[facts[i%block_count]['id']] for i in range(paragraphs)]}
    packets=[]
    class CapturingProvider(Provider):
        def run(self,packet):
            packets.append(dict(packet))
            return super().run(packet)
    provider=CapturingProvider([output])
    errors=[]
    result,_=runner.draft(c,facts,sources,provider,[],errors)
    assert result is not None and result.word_count==count and provider.draft_calls==1 and errors==[]
    packet=packets[0]
    assert packet['format_editorial']==shape
    assert packet['evidence_words']==block_count*block_words
    assert packet['source_names']==[FEED.publisher]  # A single rich newsroom source is sufficient.
    assert packet['paragraph_min']==2
    assert 'ni un minimum ni un quota' in packet['objectif_editorial']
    assert packet['pistes_documentees']['contexte et chronologie']
    assert all(ref.startswith('PREUVE_') for refs in packet['pistes_documentees'].values() for ref in refs)
    if shape=='analyse':
        # A short but useful result remains valid even when more source material exists.
        assert packet['longueur_indicative_propre_au_sujet']>count


@pytest.mark.parametrize('count',[79,701])
def test_ordinary_draft_keeps_absolute_word_limits_independent_of_its_writing_plan(count):
    c=candidate('hardlimit','Des chercheurs présentent une observation scientifique étayée')
    facts,sources=facts_for(c)
    report=article('boundedoutput',count=max(80,count),paragraph_count=2 if count<100 else 7)
    paragraphs=report.paragraphs
    if count==79:
        paragraphs=[' '.join(paragraphs[0].split()[:-1]),*paragraphs[1:]]
    output={'titre':report.title,'paragraphes':paragraphs,
            'preuves':[[facts[i%len(facts)]['id']] for i in range(len(paragraphs))]}
    provider=Provider([output,output])
    result,records=runner.draft(c,facts,sources,provider,[],[])
    assert result is None and records==[] and provider.draft_calls==2


def test_live_draft_rejects_repeated_sentences_instead_of_accepting_padding():
    c=candidate('padding','Une observation scientifique est présentée par une équipe de chercheurs')
    facts,sources=facts_for(c)
    sentence='Les chercheurs présentent des observations précises concernant la structure des galaxies et leurs nombreuses étoiles lointaines.'
    output={'titre':'Des observations scientifiques éclairent la structure des galaxies',
            'paragraphes':[' '.join([sentence]*3)]*2,'preuves':[[facts[0]['id']],[facts[1]['id']]]}
    provider=Provider([output,output])
    errors=[]
    result,_=runner.draft(c,facts,sources,provider,[],errors)
    assert result is None and provider.draft_calls==2
    assert all('répétition' in error for error in errors) and len(errors)==2


def test_transient_provider_response_uses_existing_editorial_attempt_without_aborting_edition():
    c,facts,sources,topics,output=roundup_inputs(240)
    class RecoveringProvider(Provider):
        def run(self,packet):
            self.calls+=1
            if self.calls==1:
                raise runner.AiError('Groq HTTP 400 (json_validate_failed)',retryable=True)
            return output
    provider=RecoveringProvider()
    result,_=runner.draft(c,facts,sources,provider,[],[],mode='tour_france',topics=topics)
    assert result is not None and provider.draft_calls==2


def test_repeated_recoverable_response_failure_never_exceeds_two_editorial_attempts():
    c,facts,sources,topics,_=roundup_inputs(240)
    class FailingProvider(Provider):
        def run(self,packet):
            self.calls+=1
            raise runner.AiError('Groq HTTP 400 (json_validate_failed)',retryable=True)
    provider=FailingProvider()
    result,_=runner.draft(c,facts,sources,provider,[],[],mode='tour_france',topics=topics)
    assert result is None and provider.draft_calls==2


@pytest.mark.parametrize('count',[139,401])
def test_france_roundup_outside_real_word_limits_is_rejected_after_bounded_retries(count):
    c,facts,sources,topics,output=roundup_inputs(count)
    provider=Provider([output,output])
    result,records=runner.draft(c,facts,sources,provider,[],[],mode='tour_france',topics=topics)
    assert result is None and records==[] and provider.draft_calls==2


def test_new_source_url_does_not_make_repeated_generated_content_new():
    previous=article('repeated','Des astronomes détectent des pulsars dans une autre galaxie')
    c=candidate('newurl','Une nouvelle source décrit une observation scientifique')
    facts,sources=facts_for(c)
    output={'titre':previous.title,'paragraphes':previous.paragraphs,'preuves':[[facts[0]['id']]]*6}
    provider=Provider([output,output])
    errors=[]
    result,_=runner.draft(c,facts,sources,provider,[previous],errors)
    # Rewording an already covered event cannot make it a new news item.
    assert result is None and provider.draft_calls==1
    assert any('déjà traité' in message for message in errors)


def test_repairing_older_day_updates_archive_without_rolling_latest_back(tmp_path):
    yesterday=date(2026,11,19)
    put(tmp_path,edition([article('nineteen',day=yesterday)],yesterday),NOW)
    put(tmp_path,edition([article('twenty')]),NOW)
    latest_before=(tmp_path/'latest.json').read_bytes()
    old_hash=sha256((tmp_path/'editions/2026-11-19.json').read_bytes()).hexdigest()
    correction=edition([article('correctednineteen',day=yesterday)],yesterday)
    put(tmp_path,correction,NOW)
    assert (tmp_path/'latest.json').read_bytes()==latest_before
    assert json.loads(latest_before)['date']=='2026-11-20'
    entries={m['date']:m for m in json.loads((tmp_path/'archive.json').read_text())['editions']}
    new_raw=(tmp_path/'editions/2026-11-19.json').read_bytes()
    assert entries['2026-11-19']['sha256']==sha256(new_raw).hexdigest()!=old_hash
    validate(tmp_path)


def test_two_date_repair_publishes_each_correction_and_keeps_newest_manifest(monkeypatch,tmp_path):
    yesterday=date(2026,11,19)
    for day,key in ((yesterday,'oldnineteen'),(TODAY,'oldtwenty')):
        put(tmp_path,edition([article(key,day=day)],day),NOW)
    calls=[]
    def generate(site,now,provider,feeds,*,target_day,memory_sink):
        calls.append(target_day)
        memory_sink[str(target_day)]=[]
        prefix='nineteen' if target_day==yesterday else 'twenty'
        return edition(complete_articles(prefix,target_day),target_day),{}, {'calls':0},'Corrected fixture'
    freeze_now(monkeypatch)
    monkeypatch.setattr(sys,'argv',['journal','--output',str(tmp_path),'--repair-dates','2026-11-19,2026-11-20'])
    monkeypatch.setattr(runner,'generate',generate)
    monkeypatch.setattr(runner,'configured',lambda:Provider())
    monkeypatch.setattr(runner,'load',lambda path:[FEED])
    assert runner.main()==0
    assert calls==[yesterday,TODAY]
    assert json.loads((tmp_path/'latest.json').read_text())['date']=='2026-11-20'
    assert all(len(Edition.model_validate_json(p.read_bytes()).articles)==6
               for p in (tmp_path/'editions').glob('*.json'))
    validate(tmp_path)


def test_complete_edition_rerun_is_idempotent_and_does_not_call_ai(monkeypatch,tmp_path):
    put(tmp_path,edition(complete_articles()),NOW)
    before={p.name:p.read_bytes() for p in [tmp_path/'latest.json',tmp_path/'archive.json',
                                          tmp_path/'editions/2026-11-20.json']}
    freeze_now(monkeypatch)
    monkeypatch.setattr(sys,'argv',['journal','--output',str(tmp_path)])
    monkeypatch.setattr(runner,'load',lambda path:[FEED])
    monkeypatch.setattr(runner,'configured',lambda:pytest.fail('A conforming edition must not consume another AI call'))
    monkeypatch.setattr(runner,'generate',lambda *args,**kwargs:pytest.fail('A conforming edition must remain unchanged'))
    assert runner.main()==0
    after={p.name:p.read_bytes() for p in [tmp_path/'latest.json',tmp_path/'archive.json',
                                         tmp_path/'editions/2026-11-20.json']}
    assert after==before


def test_rewrite_today_regenerates_current_sources_while_preserving_earlier_deduplication(monkeypatch,tmp_path):
    yesterday=date(2026,11,19)
    old=article('olderarchive',day=yesterday)
    put(tmp_path,edition([old],yesterday),NOW)
    current=complete_articles()
    put(tmp_path,edition(current),NOW)
    c=candidate('rewritebritish',current[1].title,'Royaume-Uni')
    c.url=current[1].source_refs[0].url
    monkeypatch.setattr(runner,'collect',lambda feeds,now:([c],{}))
    monkeypatch.setattr(runner,'make_facts',facts_for)
    monkeypatch.setattr(runner,'find',lambda *args:None)
    observed=[]
    def draft(c,facts,sources,provider,seen,errors,**kwargs):
        provider.calls+=1
        observed.extend(seen)
        return uk('rewrittenbritish',count=160),[]
    monkeypatch.setattr(runner,'draft',draft)
    provider=Provider()
    result,_,_,_=runner.generate(tmp_path,NOW,provider,[FEED],rewrite=True)
    assert result is not None and provider.draft_calls==1 and len(result.articles)==1
    assert result.articles[0].id=='fixture-rewrittenbritish-article'
    assert old.id in {a.id for a in observed}
    assert not {a.id for a in current}&{a.id for a in observed}


@pytest.mark.parametrize('replacement_kind',['failed','fewer_articles','missing_required_region'])
def test_rewrite_today_preserves_healthy_publication_byte_for_byte_when_replacement_is_worse(
        monkeypatch,tmp_path,replacement_kind):
    yesterday=date(2026,11,19)
    put(tmp_path,edition([article('archived',day=yesterday)],yesterday),NOW)
    put(tmp_path,edition(complete_articles()),NOW)
    (tmp_path/'editorial-memory.json').write_text('{}\n')
    protected=[tmp_path/'latest.json',tmp_path/'archive.json',tmp_path/'editorial-memory.json',
               *sorted((tmp_path/'editions').glob('*.json'))]
    before={p:p.read_bytes() for p in protected}
    replacement=None
    if replacement_kind=='fewer_articles':
        replacement=edition(complete_articles('new')[:5])
    elif replacement_kind=='missing_required_region':
        replacement=edition([article('newworld'+chr(97+i)) for i in range(6)])
    calls=[]
    def generate(site,now,provider,feeds,*,target_day,memory_sink,rewrite):
        calls.append((target_day,rewrite))
        memory_sink[str(TODAY)]=[]
        return replacement,{}, {'calls':2},'Synthetic replacement outcome'
    freeze_now(monkeypatch)
    monkeypatch.setattr(sys,'argv',['journal','--output',str(tmp_path),'--rewrite-today'])
    monkeypatch.setattr(runner,'generate',generate)
    monkeypatch.setattr(runner,'configured',lambda:Provider())
    monkeypatch.setattr(runner,'load',lambda path:[FEED])
    assert runner.main()==2
    assert calls==[(None,True)]
    assert {p:p.read_bytes() for p in protected}==before
    assert json.loads((tmp_path/'health.json').read_text())['state']=='retained'
    validate(tmp_path)


def test_rewrite_today_publishes_a_complete_replacement_without_rewriting_archives(monkeypatch,tmp_path):
    yesterday=date(2026,11,19)
    put(tmp_path,edition([article('yesterday',day=yesterday)],yesterday),NOW)
    put(tmp_path,edition(complete_articles()),NOW)
    archived=tmp_path/'editions/2026-11-19.json'
    prior_archive=archived.read_bytes()
    replacement=edition(complete_articles('new'))
    def generate(site,now,provider,feeds,*,target_day,memory_sink,rewrite):
        assert target_day is None and rewrite is True
        memory_sink[str(TODAY)]=[]
        return replacement,{}, {'calls':6},'Synthetic replacement ready'
    freeze_now(monkeypatch)
    monkeypatch.setattr(sys,'argv',['journal','--output',str(tmp_path),'--rewrite-today'])
    monkeypatch.setattr(runner,'generate',generate)
    monkeypatch.setattr(runner,'configured',lambda:Provider())
    monkeypatch.setattr(runner,'load',lambda path:[FEED])
    assert runner.main()==0
    published=Edition.model_validate_json((tmp_path/'editions/2026-11-20.json').read_bytes())
    assert published==replacement and archived.read_bytes()==prior_archive
    assert json.loads((tmp_path/'latest.json').read_text())['date']==str(TODAY)
    assert json.loads((tmp_path/'health.json').read_text())['state']=='success'
    validate(tmp_path)


def test_rewrite_today_cannot_be_combined_with_archive_repair(monkeypatch,tmp_path):
    monkeypatch.setattr(sys,'argv',['journal','--output',str(tmp_path),'--rewrite-today',
                                   '--repair-dates','2026-11-19'])
    monkeypatch.setattr(runner,'configured',lambda:pytest.fail('Invalid options must never call AI'))
    with pytest.raises(SystemExit) as error:
        runner.main()
    assert error.value.code==2


@pytest.mark.parametrize('future_time',['00:00:00','00:08:00','00:13:00'])
def test_historical_repair_never_includes_next_day_news_even_inside_feed_clock_tolerance(
        monkeypatch,tmp_path,future_time):
    yesterday=date(2026,11,19)
    put(tmp_path,edition([france(day=yesterday),uk(day=yesterday),article('historicseed',day=yesterday)],yesterday),NOW)
    allowed=candidate('beforemidnight','Des chercheurs observent les étoiles dans une galaxie lointaine')
    allowed.published_at=datetime.fromisoformat('2026-11-19T23:59:59+00:00')
    future=candidate('aftermidnight','Une étude teste de nouveaux soins contre le cancer du pancréas')
    future.published_at=datetime.fromisoformat(f'2026-11-20T{future_time}+00:00')
    requested=[]
    monkeypatch.setattr(runner,'collect',lambda feeds,now:([future,allowed],{}))
    monkeypatch.setattr(runner,'repair_candidates',lambda feeds,day:[])
    monkeypatch.setattr(runner,'find',lambda *args:None)
    def make_facts(c,*args):
        requested.append(c.id)
        facts,sources=facts_for(c)
        sources[0]['published_at']=c.published_at.isoformat()
        return facts,sources
    def draft(c,facts,sources,provider,seen,errors,**kwargs):
        provider.calls+=1
        return article('accepted'+('late' if c.id==future.id else 'earlier'),day=yesterday),[]
    monkeypatch.setattr(runner,'make_facts',make_facts)
    monkeypatch.setattr(runner,'draft',draft)
    result,_,_,_=runner.generate(tmp_path,NOW,Provider(),[FEED],target_day=yesterday)
    assert result is not None and result.edition_date==yesterday
    assert allowed.id in requested
    assert future.id not in requested
    assert 'fixture-acceptedlate-article' not in {a.id for a in result.articles}


def test_regular_article_prompt_does_not_require_copying_an_english_source_title():
    c=candidate('englishsource','UK agrees new trade measures after talks with European leaders','Royaume-Uni')
    c.feed=replace(c.feed,language='en')
    facts,sources=facts_for(c)
    sources[0]['language']='en'
    french=uk('frenchoutput')
    output={'titre':french.title,'paragraphes':french.paragraphs,'preuves':[[facts[0]['id']]]*6}
    packets=[]
    class CapturingProvider(Provider):
        def run(self,packet):
            packets.append(dict(packet))
            return super().run(packet)
    result,_=runner.draft(c,facts,sources,CapturingProvider([output]),[],[])
    assert result is not None and result.title==french.title
    assert packets[0]['event_title']==c.title
    assert 'titre_attendu' not in packets[0]


def test_france_roundup_keeps_its_explicit_french_expected_title():
    c,facts,sources,topics,output=roundup_inputs(240)
    packets=[]
    class CapturingProvider(Provider):
        def run(self,packet):
            packets.append(dict(packet))
            return super().run(packet)
    result,_=runner.draft(c,facts,sources,CapturingProvider([output]),[],[],mode='tour_france',topics=topics)
    assert result is not None and result.title==c.title
    assert packets[0]['titre_attendu']==c.title


def test_obviously_english_generated_title_gets_one_french_revision():
    c=candidate('englishtitle','UK agrees new trade measures after talks with European leaders','Royaume-Uni')
    c.feed=replace(c.feed,language='en')
    facts,sources=facts_for(c)
    sources[0]['language']='en'
    french=uk('translatedoutput')
    corrected={'titre':french.title,'paragraphes':french.paragraphs,'preuves':[[facts[0]['id']]]*6}
    english={**corrected,'titre':c.title}
    provider=Provider([english,corrected])
    result,_=runner.draft(c,facts,sources,provider,[],[])
    assert result is not None and result.title==french.title
    assert provider.draft_calls==2


def test_six_short_complete_articles_do_not_consume_an_unnecessary_seventh_call(monkeypatch,tmp_path):
    articles=[france(count=160),uk(count=180),
              *[article('concise'+chr(97+i),count=120,paragraph_count=2) for i in range(4)]]
    assert runner.complete(articles) and sum(a.minutes for a in articles)==6
    put(tmp_path,edition(articles),NOW)
    extra=candidate('unnecessary','Des chercheurs cartographient une nouvelle zone forestière')
    monkeypatch.setattr(runner,'collect',lambda feeds,now:([extra],{}))
    monkeypatch.setattr(runner,'find',lambda *args:None)
    monkeypatch.setattr(runner,'make_facts',lambda *args:pytest.fail('Six complete reports need no extra article'))
    provider=Provider()
    result,_,_,_=runner.generate(tmp_path,NOW,provider,[FEED])
    assert result is not None and len(result.articles)==6 and provider.draft_calls==0
    assert [a.id for a in result.articles]==[a.id for a in articles]


def test_legacy_eight_article_edition_is_capped_at_seven_without_rewriting(monkeypatch,tmp_path):
    old=[*complete_articles(), *[article('legacy'+key) for key in ('water','education')]]
    put(tmp_path,edition(old),NOW)
    monkeypatch.setattr(runner,'collect',lambda feeds,now:([],{}))
    provider=Provider()
    result,_,_,_=runner.generate(tmp_path,NOW,provider,[FEED])
    assert result.status=='complete' and len(result.articles)==7
    assert provider.draft_calls==0
    assert result.articles==old[:7]
    put(tmp_path,result,NOW)
    validate(tmp_path)


def test_six_distinct_reports_complete_an_edition_without_a_total_word_quota():
    reports=[france(count=140),uk(count=120),
             *[article('shortlegacy'+chr(97+i),count=80,paragraph_count=2) for i in range(4)]]
    kept,_=runner.seed_articles(edition(reports),[])
    assert len(kept)==6 and runner.complete(kept)
    assert all(not runner.complete(kept[:i]+kept[i+1:]) for i in range(len(kept)))


@pytest.mark.parametrize('fact_count,evidence_words,accepted',[(2,99,False),(2,100,True),(1,120,False),(2,120,True)])
def test_short_sources_need_two_facts_and_100_words_before_supplying_a_sixth_story(
        monkeypatch,tmp_path,fact_count,evidence_words,accepted):
    seed=complete_articles()[:5]
    put(tmp_path,edition(seed),NOW)
    c=candidate('shortsource','Des botanistes identifient une espèce végétale dans une forêt isolée')
    monkeypatch.setattr(runner,'collect',lambda feeds,now:([c],{}))
    facts,sources=facts_for(c)
    facts=[{**fact,'text':' '.join(words('shortsource'+chr(97+i),
               (i+1)*evidence_words//fact_count-i*evidence_words//fact_count))}
           for i,fact in enumerate(facts[:fact_count])]
    monkeypatch.setattr(runner,'make_facts',lambda *args:(facts,sources))
    monkeypatch.setattr(runner,'find',lambda *args:None)
    report=article('briefbotany',count=120,paragraph_count=2)
    output={'titre':report.title,'paragraphes':report.paragraphs,
            'preuves':[[facts[0]['id']],[facts[-1]['id']]]}
    provider=Provider([output])
    result,_,_,_=runner.generate(tmp_path,NOW,provider,[FEED])
    assert result is not None and provider.draft_calls==int(accepted)
    assert len(result.articles)==(6 if accepted else 5)
    assert result.status==('complete' if accepted else 'partielle')
    if accepted:
        assert result.articles[-1].word_count==120 and result.articles[-1].minutes==1


def test_a_valid_seventh_story_is_preserved_with_legacy_france_length():
    reports=[france(count=400),uk(),*[article('retained'+chr(97+i)) for i in range(5)]]
    kept,reasons=runner.seed_articles(edition(reports),[])
    assert runner.complete(kept) and kept==reports and not reasons


@pytest.mark.parametrize('press_feed_id,mixed_sources',[
    ('bbc-uk',False),('sky-uk',False),('sky-uk',True),
])
def test_uk_reporting_gets_the_last_drafting_call_before_government_releases(
        monkeypatch,tmp_path,press_feed_id,mixed_sources):
    put(tmp_path,edition([france(),*[article('worldseed'+chr(97+i)) for i in range(4)]]),NOW)
    government=candidate('government','Le gouvernement britannique annonce des crédits aux collectivités','Royaume-Uni')
    government.feed=replace(government.feed,id='gov-uk',publisher='GOV.UK')
    reporting=candidate('reporting','Des chercheurs britanniques analysent les glaciers des Highlands','Royaume-Uni')
    reporting.feed=replace(reporting.feed,id=press_feed_id,publisher='Média britannique')
    if mixed_sources:
        # A group can be headed by a government source while also carrying a
        # newspaper report; source order must not remove its media priority.
        press=replace(reporting,id='candidate-clustered-press',
                      url='https://www.rfi.fr/fr/test/clustered-press',clustered=[])
        reporting.feed=replace(reporting.feed,id='gov-uk',publisher='GOV.UK')
        reporting.clustered=[press]
    later_reporting=candidate('laterpress','Les trains au Royaume-Uni changent leurs horaires après des travaux','Royaume-Uni')
    later_reporting.feed=replace(later_reporting.feed,id='bbc-uk',publisher='BBC')
    monkeypatch.setattr(runner,'collect',lambda feeds,now:([government,reporting,later_reporting],{}))
    # Explicit upstream order: government ranks first, and the two press stories
    # must retain their relative rank when the editorial priority is applied.
    monkeypatch.setattr(runner,'rank',lambda groups,*args,**kwargs:groups)
    monkeypatch.setattr(runner,'make_facts',facts_for)
    monkeypatch.setattr(runner,'find',lambda *args:None)
    drafted=[]
    def draft(c,facts,sources,provider,seen,errors,**kwargs):
        drafted.append(c)
        provider.calls+=1
        return uk('presspriority',count=160),[]
    monkeypatch.setattr(runner,'draft',draft)
    provider=Provider();provider.max_calls=1
    result,_,_,_=runner.generate(tmp_path,NOW,provider,[FEED])
    assert result is not None and result.status=='complete' and provider.draft_calls==1
    assert drafted==[reporting]
    if mixed_sources:
        assert drafted[0].feed.id=='gov-uk'
        assert drafted[0].clustered[0].feed.id==press_feed_id


@pytest.mark.parametrize('press_unusable',[False,True])
def test_government_source_remains_available_when_no_press_report_can_be_published(
        monkeypatch,tmp_path,press_unusable):
    put(tmp_path,edition([france(),*[article('fallbackseed'+chr(97+i)) for i in range(4)]]),NOW)
    government=candidate('fallbackgov','Le gouvernement britannique annonce des crédits aux collectivités','Royaume-Uni')
    government.feed=replace(government.feed,id='gov-uk',publisher='GOV.UK')
    reporting=candidate('unusablepress','Des chercheurs britanniques analysent les glaciers des Highlands','Royaume-Uni')
    reporting.feed=replace(reporting.feed,id='bbc-uk',publisher='BBC')
    candidates=[government,reporting] if press_unusable else [government]
    monkeypatch.setattr(runner,'collect',lambda feeds,now:(candidates,{}))
    monkeypatch.setattr(runner,'rank',lambda groups,*args,**kwargs:groups)
    monkeypatch.setattr(runner,'make_facts',facts_for)
    monkeypatch.setattr(runner,'find',lambda *args:None)
    drafted=[]
    def draft(c,facts,sources,provider,seen,errors,**kwargs):
        drafted.append(c)
        provider.calls+=1
        return (None if c==reporting else uk('institutionfallback',count=160)),[]
    monkeypatch.setattr(runner,'draft',draft)
    provider=Provider();provider.max_calls=2
    result,_,_,_=runner.generate(tmp_path,NOW,provider,[FEED])
    assert result is not None and result.status=='complete'
    assert drafted==([reporting,government] if press_unusable else [government])


def test_reviewed_historical_source_has_priority_when_only_one_drafting_call_remains(monkeypatch,tmp_path):
    yesterday=date(2026,11,19)
    put(tmp_path,edition([france(day=yesterday),uk(day=yesterday),article('priorreview',day=yesterday)],yesterday),NOW)
    reviewed=candidate('reviewed','Des scientifiques observent une galaxie distante')
    live=candidate('rankboost','Le président annonce des investissements contre l’inflation')
    for c in (reviewed,live):c.published_at=datetime.fromisoformat('2026-11-19T19:00:00+00:00')
    monkeypatch.setattr(runner,'collect',lambda feeds,now:([live],{}))
    monkeypatch.setattr(runner,'repair_candidates',lambda feeds,day:[reviewed])
    monkeypatch.setattr(runner,'make_facts',facts_for)
    monkeypatch.setattr(runner,'find',lambda *args:None)
    drafted=[]
    def draft(c,facts,sources,provider,seen,errors,**kwargs):
        drafted.append(c.id)
        provider.calls+=1
        return article('reviewedoutput' if c.id==reviewed.id else 'liveoutput',day=yesterday),[]
    monkeypatch.setattr(runner,'draft',draft)
    provider=Provider();provider.max_calls=1
    result,_,_,_=runner.generate(tmp_path,NOW,provider,[FEED],target_day=yesterday)
    assert result is not None and provider.draft_calls==1
    assert drafted==[reviewed.id]
