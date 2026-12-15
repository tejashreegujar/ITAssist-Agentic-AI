import logging
import json
from types import SimpleNamespace as NS
import pytest
from app.observability.metrics import clean, usage, cost, emit, retrieval
from app.observability.contracts import Event
from app.observability.context import scope
from app.observability.json_formatter import JsonFormatter

@pytest.mark.parametrize('value',[True,-1,float('nan'),float('inf'),'secret'])
def test_invalid(value):
    assert clean({'input_tokens':value,'duration_ms':value,'secret':'password'}) == {}

def test_usage():
    assert usage(NS(generations=[[NS(message=NS(usage_metadata={'input_tokens':10,'output_tokens':5,'total_tokens':15}))]])) == {'input_tokens':10,'output_tokens':5,'total_tokens':15}
    assert usage(None)=={}

def test_cost(monkeypatch):
    monkeypatch.setenv('ITASSIST_OPENAI_INPUT_USD_PER_MILLION','2')
    monkeypatch.setenv('ITASSIST_OPENAI_OUTPUT_USD_PER_MILLION','4')
    assert cost('openai',{'input_tokens':100,'output_tokens':50}) == pytest.approx(.0004)
    assert cost('openai',{}) is None

def test_log(caplog):
    caplog.set_level(logging.INFO)
    with scope() as parent:
        emit(Event.LLM,provider='openai',input_tokens=5,raw_prompt='secret')
    row=json.loads(JsonFormatter().format(caplog.records[-1]))
    assert row['parent_span_id']==parent.span_id
    assert row['input_tokens']==5 and 'secret' not in str(row)

def test_rag(caplog):
    caplog.set_level(logging.INFO)
    retrieval(NS(articles=[{'relevance_score':.8,'title':'secret'}],status='success',retrieval_method='hybrid',result_count=1,execution_time_ms=3),NS(last_diagnostics={'status':'keyword_fallback'}))
    row=json.loads(JsonFormatter().format(caplog.records[-1]))
    assert row['retrieval_outcome']=='keyword_fallback' and row['top_relevance']==.8 and 'secret' not in str(row)

def test_callback(caplog):
    pytest.importorskip('langchain_core')
    from app.observability.llm_callback import LLMCallback
    from uuid import uuid4
    caplog.set_level(logging.INFO)
    cb=LLMCallback('google'); rid=uuid4()
    with scope() as parent:
        cb.on_chat_model_start({},[],run_id=rid)
    cb.on_llm_error(RuntimeError('secret'),run_id=rid)
    cb.on_llm_error(RuntimeError('secret'),run_id=rid)
    row=json.loads(JsonFormatter().format(caplog.records[-1]))
    assert row['parent_span_id']==parent.span_id and row['status']=='failed' and len(caplog.records)==1
