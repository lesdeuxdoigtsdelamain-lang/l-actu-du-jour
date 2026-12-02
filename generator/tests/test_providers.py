"""No live credentials or external network in the unit tests."""
import json
import httpx
import pytest
from generator.app.providers import Groq, Providers, MODEL, MAX_CALLS, TOKEN_BUDGET
from generator.app.cloudflare import Cloudflare, AiError

ARTICLE={'titre':'Article de test sans actualité réelle',
         'paragraphes':['Paragraphe fictif']*6,'preuves':[['f1']]*6}

def groq_response(req):
    assert str(req.url)=='https://api.groq.com/openai/v1/chat/completions'
    payload=json.loads(req.content)
    assert payload['model']==MODEL
    assert payload['response_format']['json_schema']['strict'] is True
    assert 1200<=payload['max_completion_tokens']<=3800
    assert req.headers['Authorization']=='Bearer TEST_ONLY'
    return httpx.Response(200,headers={'x-ratelimit-remaining-tokens':'7000'},
        json={'choices':[{'finish_reason':'stop','message':{'content':json.dumps(ARTICLE)}}],
              'usage':{'total_tokens':1234}})

def test_groq_json_and_usage():
    g=Groq('TEST_ONLY',httpx.Client(transport=httpx.MockTransport(groq_response)),sleeper=lambda x:None)
    assert g.run({'facts':[]})==ARTICLE
    assert g.calls==1 and g.tokens==1234


def usage_response(usage, *, result=ARTICLE, finish_reason='stop'):
    return httpx.Response(200,json={
        'choices':[{'finish_reason':finish_reason,'message':{'content':json.dumps(result)}}],
        'usage':usage})


def test_groq_records_complete_input_and_output_usage_across_articles_and_history():
    responses=iter([
        usage_response({'prompt_tokens':1200,'completion_tokens':40,'total_tokens':1240}),
        usage_response({'prompt_tokens':300,'completion_tokens':60,'total_tokens':360},
                       result={'lines':['Fait fictif.','Conséquence fictive.'],
                               'evidence':[['h1'],['h1']]}),
    ])
    groq=Groq('TEST_ONLY',httpx.Client(transport=httpx.MockTransport(lambda _:next(responses))),
              sleeper=lambda _:None)
    providers=Providers(groq)
    assert providers.run({})==ARTICLE
    assert providers.run_history({})['evidence']==[['h1'],['h1']]
    stats=providers.usage_stats()
    assert stats['groq_tokens']==1600
    assert stats['groq_prompt_tokens']==1500
    assert stats['groq_completion_tokens']==100
    assert stats['groq_usage_breakdown_complete'] is True
    assert stats['groq_usage_breakdown_calls']==stats['groq_requests']==2
    assert stats['groq_usage_breakdown_missing_calls']==0


def test_partial_usage_preserves_known_counts_without_inventing_missing_components():
    responses=iter([
        usage_response({'prompt_tokens':1000,'total_tokens':1200}),
        usage_response({'completion_tokens':70,'total_tokens':270}),
        usage_response({'prompt_tokens':10,'completion_tokens':5,'total_tokens':15}),
    ])
    providers=Providers(Groq('TEST_ONLY',httpx.Client(
        transport=httpx.MockTransport(lambda _:next(responses))),sleeper=lambda _:None))
    for _ in range(3):assert providers.run({})==ARTICLE
    stats=providers.usage_stats()
    assert stats['groq_tokens']==1485
    assert stats['groq_prompt_tokens']==1010
    assert stats['groq_completion_tokens']==75
    assert stats['groq_usage_breakdown_complete'] is False
    assert stats['groq_usage_breakdown_calls']==1
    assert stats['groq_usage_breakdown_missing_calls']==2


@pytest.mark.parametrize('usage,prompt,completion,total,complete',[
    (None,0,0,0,False),
    ([],0,0,0,False),
    ('SECRET_DO_NOT_LOG',0,0,0,False),
    ({},0,0,0,False),
    ({'prompt_tokens':1000,'completion_tokens':234},1000,234,0,False),
    ({'total_tokens':1234},0,0,1234,False),
    ({'prompt_tokens':1000,'completion_tokens':200,'total_tokens':1234},1000,200,1234,False),
    ({'prompt_tokens':1000,'completion_tokens':'234','total_tokens':1234},1000,0,1234,False),
    ({'prompt_tokens':False,'completion_tokens':1.25,'total_tokens':True},0,0,0,False),
    ({'prompt_tokens':-10,'completion_tokens':10**9,'total_tokens':100000},0,0,0,False),
    ({'prompt_tokens':{'debug':'SECRET_DO_NOT_LOG'},
      'completion_tokens':['PRIVATE_SOURCE_DO_NOT_LOG'],'total_tokens':'1234'},0,0,0,False),
    ({'prompt_tokens':0,'completion_tokens':0,'total_tokens':0},0,0,0,True),
])
def test_absent_or_malformed_usage_does_not_break_content_or_claim_complete_counts(
        usage,prompt,completion,total,complete,capsys):
    providers=Providers(Groq('PRIVATE_KEY_DO_NOT_LOG',httpx.Client(transport=httpx.MockTransport(
        lambda _:usage_response(usage)))))
    assert providers.run({'facts':['PRIVATE_SOURCE_DO_NOT_LOG']})==ARTICLE
    stats=providers.usage_stats()
    assert stats['groq_prompt_tokens']==prompt
    assert stats['groq_completion_tokens']==completion
    assert stats['groq_tokens']==total
    assert stats['groq_usage_breakdown_complete'] is complete
    assert stats['groq_usage_breakdown_calls']==int(complete)
    assert stats['groq_usage_breakdown_missing_calls']==int(not complete)
    public=json.dumps(stats)+' '.join(providers.errors)+capsys.readouterr().out
    assert 'SECRET_DO_NOT_LOG' not in public
    assert 'PRIVATE_SOURCE_DO_NOT_LOG' not in public
    assert 'PRIVATE_KEY_DO_NOT_LOG' not in public


def test_truncated_generation_still_counts_its_reported_usage():
    providers=Providers(Groq('TEST_ONLY',httpx.Client(transport=httpx.MockTransport(
        lambda _:usage_response({'prompt_tokens':600,'completion_tokens':400,'total_tokens':1000},
                                finish_reason='length')))))
    with pytest.raises(AiError):providers.run({})
    stats=providers.usage_stats()
    assert stats['groq_tokens']==1000
    assert stats['groq_prompt_tokens']==600 and stats['groq_completion_tokens']==400
    assert stats['groq_usage_breakdown_complete'] is True
    assert stats['groq_usage_breakdown_calls']==1


def test_http_error_usage_is_numeric_only_and_is_counted_once(capsys):
    def respond(_):
        return httpx.Response(400,json={
            'error':{'code':'json_validate_failed','message':'SECRET_DO_NOT_LOG',
                     'failed_generation':'PRIVATE_SOURCE_DO_NOT_LOG'},
            'usage':{'prompt_tokens':100,'completion_tokens':50,'total_tokens':150,
                     'debug':'PRIVATE_KEY_DO_NOT_LOG'}})
    providers=Providers(Groq('PRIVATE_KEY_DO_NOT_LOG',httpx.Client(transport=httpx.MockTransport(respond))))
    with pytest.raises(AiError):providers.run({'facts':['PRIVATE_SOURCE_DO_NOT_LOG']})
    stats=providers.usage_stats()
    assert stats['groq_tokens']==150
    assert stats['groq_prompt_tokens']==100 and stats['groq_completion_tokens']==50
    assert stats['groq_usage_breakdown_complete'] is True
    assert stats['groq_usage_breakdown_calls']==1
    public=json.dumps(stats)+' '.join(providers.errors)+capsys.readouterr().out
    assert 'SECRET_DO_NOT_LOG' not in public
    assert 'PRIVATE_SOURCE_DO_NOT_LOG' not in public
    assert 'PRIVATE_KEY_DO_NOT_LOG' not in public


@pytest.mark.parametrize('failure',['network','rate_limit'])
def test_retry_without_usage_keeps_the_run_breakdown_incomplete(failure):
    attempts=[]
    def respond(req):
        attempts.append(req)
        if len(attempts)==1:
            if failure=='network':raise httpx.ReadTimeout('SECRET_DO_NOT_LOG',request=req)
            return httpx.Response(429,headers={'retry-after':'2'})
        return usage_response({'prompt_tokens':100,'completion_tokens':20,'total_tokens':120})
    providers=Providers(Groq('TEST_ONLY',httpx.Client(transport=httpx.MockTransport(respond)),
                             sleeper=lambda _:None))
    if failure=='network':
        with pytest.raises(AiError):providers.run({})
    assert providers.run({})==ARTICLE
    stats=providers.usage_stats()
    assert stats['groq_tokens']==120
    assert stats['groq_prompt_tokens']==100 and stats['groq_completion_tokens']==20
    assert stats['groq_usage_breakdown_complete'] is False
    assert stats['groq_usage_breakdown_calls']==1
    assert stats['groq_usage_breakdown_missing_calls']==1
    assert stats['groq_requests']==2


def test_no_groq_calls_have_a_complete_zero_usage_breakdown():
    for providers in (Providers(),Providers(Groq('TEST_ONLY',httpx.Client(
            transport=httpx.MockTransport(lambda _:pytest.fail('No request expected')))))):
        stats=providers.usage_stats()
        assert stats['groq_tokens']==stats['groq_prompt_tokens']==stats['groq_completion_tokens']==0
        assert stats['groq_usage_breakdown_complete'] is True
        assert stats['groq_usage_breakdown_calls']==stats['groq_usage_breakdown_missing_calls']==0

def test_groq_rate_limit_waits_then_recovers():
    seen=[]
    sleeps=[]
    def respond(req):
        seen.append(req)
        if len(seen)==1:return httpx.Response(429,headers={'retry-after':'2'})
        return groq_response(req)
    g=Groq('TEST_ONLY',httpx.Client(transport=httpx.MockTransport(respond)),sleeper=sleeps.append)
    assert g.run({})==ARTICLE
    assert g.calls==2 and sleeps==[3]

def test_primary_groq_does_not_use_cloudflare():
    g=Groq('TEST_ONLY',httpx.Client(transport=httpx.MockTransport(groq_response)))
    cf=Cloudflare('a'*32,'TEST_ONLY',client=httpx.Client(transport=httpx.MockTransport(
        lambda req:pytest.fail('Fallback must not run when Groq succeeds'))))
    p=Providers(g,cf)
    assert p.run({})==ARTICLE
    assert p.usage_stats()['providers']==['groq']
    assert cf.calls==0

def test_groq_failure_switches_to_cloudflare_once():
    g=Groq('TEST_ONLY',httpx.Client(transport=httpx.MockTransport(
        lambda req:httpx.Response(429,headers={'retry-after':'3600'},content=b'SECRET_DO_NOT_LOG'))))
    cf=Cloudflare('a'*32,'TEST_ONLY',client=httpx.Client(transport=httpx.MockTransport(
        lambda req:httpx.Response(200,json={'success':True,'result':{'response':ARTICLE,'usage':{'neurons':10}}}))))
    p=Providers(g,cf)
    assert p.run({})==ARTICLE
    assert p.run({})==ARTICLE
    assert g.calls==1 and cf.calls==2
    assert p.usage_stats()['providers']==['cloudflare']
    assert p.usage_neurons==20
    assert 'SECRET_DO_NOT_LOG' not in ' '.join(p.errors)

def test_both_unavailable_fail_without_secret():
    g=Groq('TEST_ONLY',httpx.Client(transport=httpx.MockTransport(lambda req:httpx.Response(401,content=b'SECRET_DO_NOT_LOG'))))
    p=Providers(g)
    with pytest.raises(AiError) as err:p.run({})
    assert 'Groq HTTP 401' in str(err.value)
    assert 'SECRET_DO_NOT_LOG' not in str(err.value)


def test_cloudflare_schema_follows_editorial_mode_without_mutating_default():
    schemas=[]
    def respond(req):
        schema=json.loads(req.content)['response_format']['json_schema']
        schemas.append(schema)
        count=schema['properties']['paragraphes']['minItems']
        body={**ARTICLE,'paragraphes':ARTICLE['paragraphes'][:count],
              'preuves':ARTICLE['preuves'][:count]}
        return httpx.Response(200,json={'success':True,'result':{'response':body}})
    cf=Cloudflare('a'*32,'TEST_ONLY',client=httpx.Client(transport=httpx.MockTransport(respond)))
    assert len(cf.run({'mode_editorial':'tour_france'})['paragraphes'])==4
    assert len(cf.run({'mode_editorial':'article'})['paragraphes'])==2
    assert len(cf.run({'mode_editorial':'tour_france','paragraph_min':3})['paragraphes'])==3
    assert len(cf.run({'mode_editorial':'article','paragraph_max':9})['paragraphes'])==2
    for schema,(minimum,maximum) in zip(schemas,[(4,4),(2,7),(3,3),(2,9)]):
        for key in ('paragraphes','preuves'):
            assert schema['properties'][key]['minItems']==minimum
            assert schema['properties'][key]['maxItems']==maximum
        assert schema['properties']['paragraphes']['items'].get('minLength',0)<100


@pytest.mark.parametrize('failure',['server','network','truncated','invalid_json'])
def test_transient_groq_failure_does_not_disable_later_articles(failure):
    calls=[]
    def respond(req):
        calls.append(req)
        if len(calls)>1:return groq_response(req)
        if failure=='server':return httpx.Response(503,content=b'SECRET_DO_NOT_LOG')
        if failure=='network':raise httpx.ReadTimeout('SECRET_DO_NOT_LOG',request=req)
        if failure=='truncated':
            return httpx.Response(200,json={'choices':[{'finish_reason':'length',
                'message':{'content':'SECRET_DO_NOT_LOG'}}],'usage':{'total_tokens':2400}})
        return httpx.Response(200,content=b'SECRET_DO_NOT_LOG')
    g=Groq('TEST_ONLY',httpx.Client(transport=httpx.MockTransport(respond)),sleeper=lambda _:None)
    cf=Cloudflare('a'*32,'TEST_ONLY',client=httpx.Client(transport=httpx.MockTransport(
        lambda req:httpx.Response(200,json={'success':True,'result':{'response':ARTICLE}}))))
    p=Providers(g,cf)
    assert p.run({})==ARTICLE
    assert p.last_provider=='cloudflare'
    assert p.run({})==ARTICLE
    assert p.last_provider=='groq'
    assert g.calls==2 and cf.calls==1 and p.calls==2
    assert not p.disabled
    assert 'SECRET_DO_NOT_LOG' not in ' '.join(p.errors)


def test_transient_failure_without_fallback_can_recover_on_later_attempt():
    attempts=[]
    def respond(req):
        attempts.append(req)
        return httpx.Response(503) if len(attempts)==1 else groq_response(req)
    g=Groq('TEST_ONLY',httpx.Client(transport=httpx.MockTransport(respond)),sleeper=lambda _:None)
    p=Providers(g)
    with pytest.raises(AiError) as error:p.run({})
    assert error.value.retryable is True
    assert p.run({})==ARTICLE
    assert p.calls==2


def test_fatal_failure_disables_provider_for_rest_of_run():
    g=Groq('TEST_ONLY',httpx.Client(transport=httpx.MockTransport(lambda req:httpx.Response(401))))
    p=Providers(g)
    for _ in range(2):
        with pytest.raises(AiError) as error:p.run({})
        assert error.value.retryable is False
    assert g.calls==1
    assert p.disabled=={'groq'}


def test_cloudflare_server_error_is_retryable_but_limit_is_not():
    cf=Cloudflare('a'*32,'TEST_ONLY',max_calls=1,client=httpx.Client(transport=httpx.MockTransport(
        lambda req:httpx.Response(503,content=b'SECRET_DO_NOT_LOG'))))
    with pytest.raises(AiError) as transient:cf.run({})
    assert transient.value.retryable is True
    with pytest.raises(AiError) as limit:cf.run({})
    assert limit.value.retryable is False
    assert cf.calls==1


def test_groq_schema_follows_editorial_mode_without_mutating_default():
    schemas=[]
    def respond(req):
        schemas.append(json.loads(req.content)['response_format']['json_schema']['schema'])
        return groq_response(req)
    g=Groq('TEST_ONLY',httpx.Client(transport=httpx.MockTransport(respond)),sleeper=lambda _:None)
    g.run({'mode_editorial':'tour_france'})
    g.run({'mode_editorial':'article'})
    g.run({'mode_editorial':'tour_france','paragraph_min':3})
    g.run({'mode_editorial':'article','paragraph_max':9})
    for schema,(minimum,maximum) in zip(schemas,[(4,4),(2,7),(3,3),(2,9)]):
        for key in ('paragraphes','preuves'):
            assert schema['properties'][key]['minItems']==minimum
            assert schema['properties'][key]['maxItems']==maximum
        assert schema['properties']['paragraphes']['items'].get('minLength',0)<100


@pytest.mark.parametrize('packet,expected_tokens',[
    ({},2800),
    ({'evidence_words':349,'source_names':['Source A']},1800),
    ({'evidence_words':350,'source_names':['Source A']},2800),
    ({'evidence_words':799,'source_names':['Source A','Source B']},2800),
    ({'evidence_words':800,'source_names':['Source A','Source B']},3800),
    ({'evidence_words':1000,'source_names':['Source A']},3800),
    ({'evidence_words':True},2800),
    ({'evidence_words':False},2800),
    ({'mode_editorial':'tour_france','evidence_words':300,'source_names':['Source A','Source B']},2600),
    ({'output_token_budget':-100},1200),
    ({'output_token_budget':1199},1200),
    ({'output_token_budget':1200},1200),
    ({'output_token_budget':2500,'evidence_words':1000},2500),
    ({'output_token_budget':3800},3800),
    ({'output_token_budget':3801},3800),
    ({'output_token_budget':True},2800),
    ({'output_token_budget':False},2800),
    ({'output_token_budget':'3800'},2800),
    ({'output_token_budget':3800.0},2800),
    ({'output_token_budget':None},2800),
    ({'output_token_budget':1200,'mode_editorial':'tour_france'},1200),
])
def test_completion_budget_matches_available_evidence_in_both_providers(packet,expected_tokens):
    requests=[]
    def groq_respond(req):
        payload=json.loads(req.content)
        requests.append(payload)
        assert payload['max_completion_tokens']==expected_tokens
        return httpx.Response(200,json={'choices':[{'finish_reason':'stop',
            'message':{'content':json.dumps(ARTICLE)}}],'usage':{'total_tokens':500}})
    def cloudflare_respond(req):
        payload=json.loads(req.content)
        requests.append(payload)
        # Keep Cloudflare's existing constructor ceiling even when the shared
        # editorial profile permits a larger Groq completion.
        assert payload['max_tokens']==min(3300,expected_tokens)
        return httpx.Response(200,json={'success':True,'result':{'response':ARTICLE}})
    groq=Groq('TEST_ONLY',httpx.Client(transport=httpx.MockTransport(groq_respond)),sleeper=lambda _:None)
    cloudflare=Cloudflare('a'*32,'TEST_ONLY',client=httpx.Client(transport=httpx.MockTransport(cloudflare_respond)))
    assert groq.run(packet)==ARTICLE and cloudflare.run(packet)==ARTICLE
    assert len(requests)==2


@pytest.mark.parametrize('maximum',[True,False,1,10,'9',9.0,None])
def test_invalid_paragraph_profile_uses_bounded_provider_schema(maximum):
    def groq_respond(req):
        schema=json.loads(req.content)['response_format']['json_schema']['schema']
        for key in ('paragraphes','preuves'):
            assert schema['properties'][key]['minItems']==2
            assert schema['properties'][key]['maxItems']==7
        return groq_response(req)
    def cloudflare_respond(req):
        schema=json.loads(req.content)['response_format']['json_schema']
        for key in ('paragraphes','preuves'):
            assert schema['properties'][key]['minItems']==2
            assert schema['properties'][key]['maxItems']==7
        return httpx.Response(200,json={'success':True,'result':{'response':ARTICLE}})
    packet={'paragraph_max':maximum}
    groq=Groq('TEST_ONLY',httpx.Client(transport=httpx.MockTransport(groq_respond)),sleeper=lambda _:None)
    cloudflare=Cloudflare('a'*32,'TEST_ONLY',client=httpx.Client(transport=httpx.MockTransport(cloudflare_respond)))
    assert groq.run(packet)==ARTICLE and cloudflare.run(packet)==ARTICLE


def test_recovered_rate_limit_and_numeric_headers_remain_visible_in_diagnostics():
    requests=[]
    def respond(req):
        requests.append(req)
        if len(requests)==1:
            return httpx.Response(429,headers={'retry-after':'2'},content=b'SECRET_DO_NOT_LOG')
        response=groq_response(req)
        response.headers.update({'x-ratelimit-limit-requests':'1000',
            'x-ratelimit-remaining-requests':'999','x-ratelimit-limit-tokens':'8000',
            'x-ratelimit-reset-tokens':'SECRET_DO_NOT_LOG'})
        return response
    p=Providers(Groq('TEST_ONLY',httpx.Client(transport=httpx.MockTransport(respond)),sleeper=lambda _:None))
    assert p.run({})==ARTICLE
    stats=p.usage_stats()
    assert stats['diagnostics']==[{'provider':'groq','category':'rate_limit',
        'retryable':True,'http_status':429,'retry_after_seconds':2.0}]
    assert stats['groq_rate_limits']=={'requests_limit_per_day':1000,
        'requests_remaining_per_day':999,'tokens_limit_per_minute':8000,
        'tokens_remaining_per_minute':7000}
    assert stats['disabled_providers']==[]
    assert stats['groq_requests']==2
    assert 'SECRET_DO_NOT_LOG' not in json.dumps(stats)


@pytest.mark.parametrize('status,category,retryable',[
    (401,'authentication',False),(403,'authentication',False),
    (429,'rate_limit',False),(503,'transient',True),(400,'provider_error',False),
])
def test_usage_diagnostics_distinguish_http_failures_without_logging_response(status,category,retryable):
    g=Groq('TEST_ONLY',httpx.Client(transport=httpx.MockTransport(
        lambda req:httpx.Response(status,headers={'retry-after':'3600',
            'x-ratelimit-remaining-tokens':'SECRET_DO_NOT_LOG'},content=b'SECRET_DO_NOT_LOG'))))
    p=Providers(g)
    with pytest.raises(AiError):p.run({'source':'PRIVATE_SOURCE_DO_NOT_LOG'})
    stats=p.usage_stats()
    assert stats['diagnostics'][0]['category']==category
    assert stats['diagnostics'][0]['retryable']==retryable
    assert stats['diagnostics'][0]['http_status']==status
    assert stats['groq_rate_limits']=={}
    assert 'SECRET_DO_NOT_LOG' not in json.dumps(stats)
    assert 'PRIVATE_SOURCE_DO_NOT_LOG' not in json.dumps(stats)


@pytest.mark.parametrize('attribute,value,limit',[
    ('calls',MAX_CALLS,'groq_calls'),('tokens',TOKEN_BUDGET,'groq_tokens'),
])
def test_groq_local_ceiling_is_distinct_from_provider_rate_limit(attribute,value,limit):
    g=Groq('TEST_ONLY',httpx.Client(transport=httpx.MockTransport(
        lambda req:pytest.fail('A local budget must stop the request before HTTP'))))
    setattr(g,attribute,value)
    p=Providers(g)
    with pytest.raises(AiError):p.run({})
    stats=p.usage_stats()
    assert stats['diagnostics']==[{'provider':'groq','category':'local_limit',
        'retryable':False,'limit':limit,'ceiling':value}]
    assert stats['limits']['groq_tokens']==65000
    assert stats['limits']['groq_calls']==18


def test_writer_call_ceiling_has_separate_diagnostic():
    p=Providers()
    p.calls=MAX_CALLS
    with pytest.raises(AiError):p.run({})
    assert p.usage_stats()['diagnostics']==[{'provider':'writer','category':'local_limit',
        'retryable':False,'limit':'writer_calls','ceiling':18}]
    assert p.calls==18


HISTORY={'lines':['Un événement historique fictif est présenté pour ce test.',
                  'Sa conséquence est également documentée par la source du test.'],
         'evidence':[['h1'],['h1']]}


def test_history_uses_short_schema_and_shares_article_usage_budget():
    requests=[]
    def respond(req):
        payload=json.loads(req.content)
        requests.append(payload)
        if len(requests)==1:return groq_response(req)
        assert payload['max_completion_tokens']==450
        assert payload['response_format']['json_schema']['name']=='ce_jour_la'
        assert 'Ce jour-là' in payload['messages'][0]['content']
        schema=payload['response_format']['json_schema']['schema']
        assert set(schema['properties'])=={'lines','evidence'}
        assert schema['properties']['lines']['minItems']==2
        assert schema['properties']['lines']['maxItems']==3
        return httpx.Response(200,json={'choices':[{'finish_reason':'stop',
            'message':{'content':json.dumps(HISTORY)}}],'usage':{'total_tokens':600}})
    g=Groq('TEST_ONLY',httpx.Client(transport=httpx.MockTransport(respond)),sleeper=lambda _:None)
    p=Providers(g)
    assert p.run({})==ARTICLE
    assert p.run_history({'edition_date':'2026-11-24','event_date':'1969-11-24',
        'facts':[{'id':'h1','text':'Fait fictif.'}]})==HISTORY
    assert p.calls==2 and g.calls==2 and g.tokens==1834


def test_history_rate_limit_does_not_retry_or_consume_fallback():
    sleeps=[]
    g=Groq('TEST_ONLY',httpx.Client(transport=httpx.MockTransport(
        lambda req:httpx.Response(429,headers={'retry-after':'2'}))),sleeper=sleeps.append)
    cf=Cloudflare('a'*32,'TEST_ONLY',client=httpx.Client(transport=httpx.MockTransport(
        lambda req:pytest.fail('The history supplement must not make a fallback HTTP request'))))
    p=Providers(g,cf)
    with pytest.raises(AiError):p.run_history({})
    assert g.calls==1 and cf.calls==0 and p.calls==1
    assert sleeps==[]
    assert p.usage_stats()['diagnostics'][0]['category']=='rate_limit'


def test_history_works_with_cloudflare_only_and_has_same_local_ceiling():
    def respond(req):
        payload=json.loads(req.content)
        assert payload['max_tokens']==450
        assert set(payload['response_format']['json_schema']['properties'])=={'lines','evidence'}
        return httpx.Response(200,json={'success':True,'result':{'response':HISTORY}})
    cf=Cloudflare('a'*32,'TEST_ONLY',max_calls=1,
        client=httpx.Client(transport=httpx.MockTransport(respond)))
    p=Providers(cloudflare=cf)
    assert p.run_history({})==HISTORY
    with pytest.raises(AiError):p.run_history({})
    assert cf.calls==1
    assert p.usage_stats()['diagnostics']==[{'provider':'cloudflare','category':'local_limit',
        'retryable':False,'limit':'cloudflare_calls','ceiling':1}]


def test_groq_json_validation_error_is_sanitized_and_does_not_disable_later_articles(capsys):
    requests=[]
    def respond(req):
        requests.append(req)
        if len(requests)==1:
            return httpx.Response(400,json={'error':{'code':'json_validate_failed',
                'type':'invalid_request_error','message':'PRIVATE_SOURCE_DO_NOT_LOG',
                'failed_generation':'SECRET_DO_NOT_LOG'}})
        return groq_response(req)
    g=Groq('TEST_ONLY',httpx.Client(transport=httpx.MockTransport(respond)),sleeper=lambda _:None)
    p=Providers(g)
    with pytest.raises(AiError) as first:p.run({})
    assert first.value.retryable is True
    assert g.calls==1  # No immediate HTTP retry for the rejected generation.
    assert not p.disabled
    assert p.run({})==ARTICLE
    assert g.calls==2 and p.calls==2
    assert p.usage_stats()['diagnostics']==[{'provider':'groq','category':'invalid_response',
        'retryable':True,'http_status':400,'error_code':'json_validate_failed',
        'error_type':'invalid_request_error'}]
    all_output=json.dumps(p.usage_stats())+' '.join(p.errors)+str(first.value)+capsys.readouterr().out
    assert 'SECRET_DO_NOT_LOG' not in all_output
    assert 'PRIVATE_SOURCE_DO_NOT_LOG' not in all_output


@pytest.mark.parametrize('code,category',[
    ('context_length_exceeded','provider_error'),('invalid_api_key','authentication'),
    ('strict_schema_unsupported','configuration'),('invalid_json_schema','configuration'),
])
def test_groq_fatal_400_codes_remain_fatal_and_distinguishable(code,category):
    g=Groq('TEST_ONLY',httpx.Client(transport=httpx.MockTransport(
        lambda req:httpx.Response(400,json={'error':{'code':code,'type':'invalid_request_error',
            'message':'SECRET_DO_NOT_LOG'}}))))
    p=Providers(g)
    for _ in range(2):
        with pytest.raises(AiError) as error:p.run({})
        assert error.value.retryable is False
    assert g.calls==1 and p.disabled=={'groq'}
    diagnostic=p.usage_stats()['diagnostics'][0]
    assert diagnostic['category']==category and diagnostic['error_code']==code
    assert 'SECRET_DO_NOT_LOG' not in json.dumps(p.usage_stats())


@pytest.mark.parametrize('error_body',[
    {'error':{'code':'SECRET_DO_NOT_LOG','type':'SECRET_DO_NOT_LOG',
              'message':'json_validate_failed','failed_generation':'PRIVATE_SOURCE_DO_NOT_LOG'}},
    {'error':{'code':['json_validate_failed'],'type':{'token':'SECRET_DO_NOT_LOG'}}},
    {'error':'SECRET_DO_NOT_LOG'},
    ['SECRET_DO_NOT_LOG'],
])
def test_groq_error_metadata_is_strictly_allowlisted_without_message_inference(error_body,capsys):
    g=Groq('TEST_ONLY',httpx.Client(transport=httpx.MockTransport(
        lambda req:httpx.Response(400,json=error_body))))
    p=Providers(g)
    with pytest.raises(AiError):p.run({})
    diagnostic=p.usage_stats()['diagnostics'][0]
    assert diagnostic=={'provider':'groq','category':'provider_error',
        'retryable':False,'http_status':400}
    output=json.dumps(p.usage_stats())+' '.join(p.errors)+capsys.readouterr().out
    assert 'SECRET_DO_NOT_LOG' not in output
    assert 'PRIVATE_SOURCE_DO_NOT_LOG' not in output


def factual_review_packet(words=200, paragraphs=2):
    size, extra = divmod(words, paragraphs)
    draft = {'titre': 'Titre fictif à vérifier',
             'paragraphes': [' '.join(['fait'] * (size + (index < extra)))
                             for index in range(paragraphs)],
             'preuves': [['PREUVE_A'] for _ in range(paragraphs)]}
    return {'event_title': 'Ancien titre indicatif', 'edition_date': '2026-12-02',
            'source_names': ['Source du test'], 'draft': draft,
            'facts': [{'id': 'PREUVE_A', 'text': 'La preuve fictive documente les faits du test.'}]}


@pytest.mark.parametrize('words,expected',[(179,1200),(180,2200),(399,2200),(400,3000),(700,3000)])
def test_review_has_its_own_short_prompt_and_bounded_budget(words,expected,monkeypatch):
    packet=factual_review_packet(words)
    packet['output_token_budget']=999999  # Reviews cannot enlarge their own cap.
    before=json.loads(json.dumps(packet))
    requests=[]
    def fail_prompt_read(*args,**kwargs):
        pytest.fail('The factual review must not read the article-writing prompt')
    monkeypatch.setattr('generator.app.providers.Path',fail_prompt_read)
    monkeypatch.setattr('generator.app.cloudflare.Path',fail_prompt_read)
    def respond(req):
        payload=json.loads(req.content);requests.append(payload)
        groq='max_completion_tokens' in payload
        assert payload['max_completion_tokens' if groq else 'max_tokens']==expected
        prompt=payload['messages'][0]['content']
        assert 'Relis factuellement' in prompt
        assert 'Ne résume pas' in prompt
        assert 'pas des preuves' in prompt
        assert 'antécédents des pronoms' in prompt
        assert 'sondage' in prompt and 'depuis 1989' in prompt
        assert 'date de référence' in prompt and 'sous réserve que' in prompt
        assert 'déclaration préparée' in prompt and 'propos prononcés' in prompt
        assert 'français naturel, sans calque' in prompt
        assert 'Si tout est fidèle, restitue le brouillon inchangé' in prompt
        assert len(prompt)<2200
        sent=json.loads(payload['messages'][1]['content'].split('\n',1)[1])
        assert sent==packet
        if groq:
            assert payload['response_format']['json_schema']['name']=='relecture_factuelle'
            return usage_response({'prompt_tokens':800,'completion_tokens':200,'total_tokens':1000},
                                  result=packet['draft'])
        return httpx.Response(200,json={'success':True,'result':{'response':packet['draft']}})
    groq=Groq('TEST_ONLY',httpx.Client(transport=httpx.MockTransport(respond)),sleeper=lambda _:None)
    cloudflare=Cloudflare('a'*32,'TEST_ONLY',client=httpx.Client(transport=httpx.MockTransport(respond)))
    assert groq.review_article(packet)==packet['draft']
    assert cloudflare.review_article(packet)==packet['draft']
    assert groq.calls==cloudflare.calls==1 and len(requests)==2
    assert groq.tokens==1000 and groq.prompt_tokens==800 and groq.completion_tokens==200
    assert packet==before


@pytest.mark.parametrize('paragraphs',[2,9,11])
def test_review_preserves_exact_reflowed_paragraph_count_without_enlarging_writer_schema(paragraphs):
    packet=factual_review_packet(220,paragraphs)
    from generator.app.cloudflare import article_schema,SCHEMA
    base=json.loads(json.dumps(SCHEMA))
    def respond(req):
        payload=json.loads(req.content)
        schema=payload['response_format']['json_schema']
        groq='schema' in schema
        if groq:schema=schema['schema']
        for key in ('paragraphes','preuves'):
            assert schema['properties'][key]['minItems']==paragraphs
            assert schema['properties'][key]['maxItems']==paragraphs
        if groq:return usage_response({'total_tokens':1000},result=packet['draft'])
        return httpx.Response(200,json={'success':True,'result':{'response':packet['draft']}})
    groq=Groq('TEST_ONLY',httpx.Client(transport=httpx.MockTransport(respond)),sleeper=lambda _:None)
    cloudflare=Cloudflare('a'*32,'TEST_ONLY',client=httpx.Client(transport=httpx.MockTransport(respond)))
    assert groq.review_article(packet)==packet['draft']
    assert cloudflare.review_article(packet)==packet['draft']
    assert SCHEMA==base
    assert article_schema(SCHEMA,{'paragraph_max':11})['properties']['paragraphes']['maxItems']==7
    assert article_schema(SCHEMA,{'paragraph_max':9})['properties']['paragraphes']['maxItems']==9


def test_review_shares_article_and_history_usage_and_writer_counter():
    packet=factual_review_packet()
    responses=iter([
        usage_response({'prompt_tokens':1000,'completion_tokens':200,'total_tokens':1200}),
        usage_response({'prompt_tokens':1400,'completion_tokens':300,'total_tokens':1700},result=packet['draft']),
        usage_response({'prompt_tokens':300,'completion_tokens':50,'total_tokens':350},result=HISTORY),
    ])
    groq=Groq('TEST_ONLY',httpx.Client(transport=httpx.MockTransport(lambda _:next(responses))),sleeper=lambda _:None)
    providers=Providers(groq)
    assert providers.run({})==ARTICLE
    assert providers.review_article(packet)==packet['draft']
    assert providers.run_history({})==HISTORY
    stats=providers.usage_stats()
    assert providers.calls==groq.calls==3
    assert stats['groq_tokens']==3250
    assert stats['groq_prompt_tokens']==2700 and stats['groq_completion_tokens']==550
    assert stats['groq_usage_breakdown_complete'] is True
    assert stats['limits']['groq_tokens']==65000 and stats['limits']['groq_calls']==18


@pytest.mark.parametrize('owner,attribute,value',[
    ('groq','calls',MAX_CALLS),('groq','tokens',TOKEN_BUDGET),('writer','calls',MAX_CALLS),
])
def test_review_cannot_bypass_existing_groq_or_writer_limits(owner,attribute,value):
    groq=Groq('TEST_ONLY',httpx.Client(transport=httpx.MockTransport(
        lambda _:pytest.fail('No HTTP request after an existing shared ceiling'))))
    providers=Providers(groq)
    setattr(groq if owner=='groq' else providers,attribute,value)
    with pytest.raises(AiError):providers.review_article(factual_review_packet())
    assert any(item['category']=='local_limit' for item in providers.usage_stats()['diagnostics'])


@pytest.mark.parametrize('failure',['http','wrong_paragraph_count','unknown_evidence'])
def test_review_uses_existing_cloudflare_fallback_and_keeps_diagnostics_private(failure,capsys):
    packet=factual_review_packet()
    packet['event_title']='PRIVATE_SOURCE_DO_NOT_LOG'
    def groq_respond(req):
        if failure=='http':return httpx.Response(503,content=b'SECRET_DO_NOT_LOG')
        bad=json.loads(json.dumps(packet['draft']))
        if failure=='wrong_paragraph_count':bad['paragraphes'].pop()
        else:bad['preuves'][0]=['SECRET_DO_NOT_LOG']
        return usage_response({'prompt_tokens':500,'completion_tokens':150,'total_tokens':650},result=bad)
    def cloudflare_respond(req):
        payload=json.loads(req.content)
        assert 'Relis factuellement' in payload['messages'][0]['content']
        return httpx.Response(200,json={'success':True,'result':{'response':packet['draft']}})
    groq=Groq('PRIVATE_KEY_DO_NOT_LOG',httpx.Client(transport=httpx.MockTransport(groq_respond)),sleeper=lambda _:None)
    cloudflare=Cloudflare('a'*32,'PRIVATE_KEY_DO_NOT_LOG',client=httpx.Client(transport=httpx.MockTransport(cloudflare_respond)))
    providers=Providers(groq,cloudflare)
    assert providers.review_article(packet)==packet['draft']
    assert providers.calls==groq.calls==cloudflare.calls==1
    stats=providers.usage_stats()
    assert stats['providers']==['cloudflare'] and stats['disabled_providers']==[]
    assert stats['diagnostics'][0]['category']==('transient' if failure=='http' else 'invalid_response')
    logged=json.dumps(stats)+' '.join(providers.errors)+capsys.readouterr().out
    for marker in ('PRIVATE_KEY_DO_NOT_LOG','PRIVATE_SOURCE_DO_NOT_LOG','SECRET_DO_NOT_LOG'):
        assert marker not in logged


@pytest.mark.parametrize('provider_name',['groq','cloudflare'])
@pytest.mark.parametrize('failure',['paragraph_count','evidence_count','empty_evidence',
                                    'unknown_evidence','empty_paragraph','invalid_title'])
def test_review_rejects_provider_output_that_breaks_its_contract(provider_name,failure):
    packet=factual_review_packet()
    result=json.loads(json.dumps(packet['draft']))
    if failure=='paragraph_count':result['paragraphes'].append('Paragraphe ajouté.')
    elif failure=='evidence_count':result['preuves'].pop()
    elif failure=='empty_evidence':result['preuves'][0]=[]
    elif failure=='unknown_evidence':result['preuves'][0]=['PREUVE_Z']
    elif failure=='empty_paragraph':result['paragraphes'][0]=' '
    elif failure=='invalid_title':result['titre']={'unexpected':'SECRET_DO_NOT_LOG'}
    def respond(req):
        if provider_name=='groq':return usage_response({'total_tokens':700},result=result)
        return httpx.Response(200,json={'success':True,'result':{'response':result}})
    client=httpx.Client(transport=httpx.MockTransport(respond))
    provider=(Groq('TEST_ONLY',client,sleeper=lambda _:None) if provider_name=='groq'
              else Cloudflare('a'*32,'TEST_ONLY',client=client))
    with pytest.raises(AiError) as error:provider.review_article(packet)
    assert error.value.category=='invalid_response' and error.value.retryable is True
    assert provider.calls==1


@pytest.mark.parametrize('failure',['one_paragraph','twelve_paragraphs','missing_draft',
                                    'invalid_paragraph','empty_facts','invalid_fact','invalid_draft_evidence'])
def test_review_rejects_invalid_input_before_any_http_request(failure):
    packet=factual_review_packet()
    if failure=='one_paragraph':packet=factual_review_packet(200,1)
    elif failure=='twelve_paragraphs':packet=factual_review_packet(200,12)
    elif failure=='missing_draft':packet.pop('draft')
    elif failure=='invalid_paragraph':packet['draft']['paragraphes'][0]=True
    elif failure=='empty_facts':packet['facts']=[]
    elif failure=='invalid_fact':packet['facts']=[{'id':True,'text':'SECRET_DO_NOT_LOG'}]
    elif failure=='invalid_draft_evidence':packet['draft']['preuves'][0]=['SECRET_DO_NOT_LOG']
    client=httpx.Client(transport=httpx.MockTransport(lambda _:pytest.fail('Invalid input must not consume API usage')))
    for provider in (Groq('TEST_ONLY',client),Cloudflare('a'*32,'TEST_ONLY',client=client)):
        with pytest.raises(AiError) as error:provider.review_article(packet)
        assert error.value.category=='configuration' and 'SECRET_DO_NOT_LOG' not in str(error.value)
        assert provider.calls==0


def test_review_respects_cloudflare_existing_completion_and_call_caps():
    packet=factual_review_packet(500)
    def respond(req):
        assert json.loads(req.content)['max_tokens']==1500
        return httpx.Response(200,json={'success':True,'result':{'response':packet['draft']}})
    cloudflare=Cloudflare('a'*32,'TEST_ONLY',max_calls=1,max_output_tokens=1500,
        client=httpx.Client(transport=httpx.MockTransport(respond)))
    providers=Providers(cloudflare=cloudflare)
    assert providers.review_article(packet)==packet['draft']
    with pytest.raises(AiError):providers.review_article(packet)
    assert cloudflare.calls==1
    assert providers.usage_stats()['diagnostics']==[{'provider':'cloudflare','category':'local_limit',
        'retryable':False,'limit':'cloudflare_calls','ceiling':1}]
