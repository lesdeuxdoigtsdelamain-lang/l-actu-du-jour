"""Writing scope follows distinct evidence, never a shared article-length quota."""
import pytest

from generator.app.depth import writing_plan


def facts_with_lengths(lengths):
    return [{'id':f'proof-{index}', 'source_id':'single-newsroom',
             'text':' '.join(f'bloc{index}terme{word}' for word in range(length))}
            for index,length in enumerate(lengths)]


SOURCES=[{'id':'single-newsroom','publisher':'Journal fictif'}]


@pytest.mark.parametrize('lengths,expected',[
    ([50,70],'bref'),
    ([120,140,160],'synthese'),
    ([150,160,170,150,160,170],'analyse'),
])
def test_scope_reflects_the_amount_of_distinct_source_material(lengths,expected):
    plan=writing_plan(facts_with_lengths(lengths),SOURCES)
    assert plan['format']==expected
    assert plan['evidence_words']==sum(lengths)
    assert plan['evidence_blocks']==len(lengths)
    assert plan['paragraph_min']==2
    assert 80<=plan['suggested_words']<=700


def test_a_substantial_report_from_one_newspaper_can_receive_the_developed_scope():
    facts=facts_with_lengths([160]*6)
    one=writing_plan(facts,SOURCES)
    multiple=[{**fact,'source_id':f'newsroom-{index%3}'} for index,fact in enumerate(facts)]
    three=writing_plan(multiple,[{'id':f'newsroom-{index}','publisher':f'Journal {index}'}
                                 for index in range(3)])
    assert one['format']=='analyse'
    assert three==one  # Source count alone is neither a requirement nor a length bonus.
    assert one['paragraph_max']>writing_plan(facts_with_lengths([60,80]),SOURCES)['paragraph_max']


def test_duplicate_blocks_with_new_ids_and_formatting_do_not_inflate_the_plan():
    original=[{'id':'first-proof','source_id':'single-newsroom',
               'text':'Depuis la présentation, l’équipe étudie les effets concrets sur les familles.'},
              {'id':'second-proof','source_id':'single-newsroom',
               'text':'Le prochain calendrier sera précisé selon les résultats observés.'}]
    baseline=writing_plan(original,SOURCES)
    copies=[{**fact,'id':f'copied-proof-{index}', 'source_id':f'republishing-{index}',
             'text':'  '+fact['text'].upper().replace('É','E').replace('.',' ! ')+'  '}
            for index,fact in enumerate(original*6)]
    expanded=writing_plan(original+copies,SOURCES+[
        {'id':f'republishing-{index}','publisher':'Reprise de la même dépêche'} for index in range(12)])
    assert expanded==baseline
    assert expanded['format']=='bref'
    assert expanded['evidence_blocks']==2
    assert all(ref in {'first-proof','second-proof'} for refs in expanded['angles'].values() for ref in refs)


def test_two_subjects_with_the_same_format_still_receive_different_length_guidance():
    concise=writing_plan(facts_with_lengths([120]*3),SOURCES)
    detailed=writing_plan(facts_with_lengths([150]*5),SOURCES)
    assert concise['format']==detailed['format']=='synthese'
    assert concise['suggested_words']<detailed['suggested_words']
    assert concise['paragraph_min']==detailed['paragraph_min']==2
    assert detailed['suggested_words']<=700


def test_documented_angles_refer_only_to_the_matching_facts_in_each_language():
    facts=[{'id':'french-context','source_id':'single-newsroom',
            'text':'Depuis la réforme précédente, les familles observent des effets sur les prix.'},
           {'id':'english-cause','source_id':'single-newsroom',
            'text':'The report explains the process because workers face additional costs.'},
           {'id':'arabic-cause','source_id':'single-newsroom',
            'text':'تغيرت الظروف بسبب القرار الجديد وفق ما ورد في التقرير.'},
           {'id':'french-schedule','source_id':'single-newsroom',
            'text':'Selon le journal, le prochain vote est prévu après une nouvelle étude.'}]
    plan=writing_plan(facts,SOURCES)
    assert plan['angles']['contexte et chronologie']==['french-context']
    assert plan['angles']['causes et fonctionnement']==['english-cause','arabic-cause']
    assert plan['angles']['suites et calendrier']==['french-schedule']
    assert {ref for refs in plan['angles'].values() for ref in refs}<={fact['id'] for fact in facts}


@pytest.mark.parametrize('count',[3,4])
def test_roundup_scope_tracks_the_number_of_actual_topics(count):
    facts=facts_with_lengths([100]*count)
    topics=[{'id':f'topic-{index}','fact_ids':[fact['id']]} for index,fact in enumerate(facts)]
    plan=writing_plan(facts,SOURCES,mode='tour_france',topics=topics)
    assert plan['format']=='tour_france'
    assert plan['paragraph_min']==plan['paragraph_max']==count
    assert 140<=plan['suggested_words']<=400
