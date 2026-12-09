"""Provider boundary tests: no network, credentials or private documents required."""
import json

import httpx
import pytest
from pydantic import BaseModel, ConfigDict, Field

from app import ai, legal


class Answer(BaseModel):
    model_config = ConfigDict(extra='forbid')
    answer: str = Field(min_length=3)


@pytest.fixture(autouse=True)
def clear_provider_state():
    ai._last_result.clear()
    yield
    ai._last_result.clear()


def use_openai(monkeypatch):
    monkeypatch.setenv('JURIDIA_AI_PROVIDER', 'openai')
    monkeypatch.setenv('OPENAI_API_KEY', 'test-key-never-a-real-secret')


def completion(value):
    return httpx.Response(200, json={'status': 'completed', 'output': [
        {'type': 'message', 'content': [{'type': 'output_text', 'text': json.dumps(value)}]}]})


def test_openai_sends_schema_and_vision_without_storage(monkeypatch):
    use_openai(monkeypatch)
    seen = []
    def post(url, **kwargs):
        seen.append((url, kwargs))
        return completion({'answer': 'Documento leído'})
    monkeypatch.setattr(ai, '_cloud_post', post)
    result, metadata = ai.generate_json('Instrucciones', {'task': 'leer'}, Answer, images=['data:image/jpeg;base64,aGVsbG8='])
    assert result.answer == 'Documento leído'
    assert metadata['provider'] == 'openai'
    assert metadata['model'] == 'gpt-4.1-mini'
    url, kwargs = seen[0]
    assert url == 'https://api.openai.com/v1/responses'
    payload = kwargs['json']
    assert payload['store'] is False
    assert payload['input'][0]['content'][1]['type'] == 'input_image'
    assert payload['text']['format']['strict'] is True
    assert payload['text']['format']['schema']['additionalProperties'] is False
    assert ai.ai_status()['verified'] is True


@pytest.mark.parametrize('status,code,kind,expected', [
    (401, 'invalid_api_key', '', 'rechazó la clave'),
    (429, 'credit_balance_exhausted', 'insufficient_quota', 'saldo o cuota'),
    (429, 'insufficient_quota', '', 'saldo o cuota'),
    (429, '', '', 'límite temporal'),
    (403, '', '', 'no tiene acceso'),
])
def test_safe_actionable_errors_and_health_after_failure(monkeypatch, status, code, kind, expected):
    use_openai(monkeypatch)
    monkeypatch.setattr(ai, '_cloud_post', lambda *a, **k: httpx.Response(status, json={
        'error': {'code': code, 'type': kind, 'message': 'private value and test-key-never-a-real-secret'}}))
    with pytest.raises(ai.AIError, match=expected) as error:
        ai.generate_json('s', {}, Answer)
    assert 'private value' not in str(error.value)
    assert 'test-key' not in str(error.value)
    assert ai.ai_status()['verified'] is False
    assert ai.ai_status()['available'] is True  # explicit retry is immediately possible


def test_health_does_not_generate_and_missing_key_does_not_call_network(monkeypatch):
    use_openai(monkeypatch)
    monkeypatch.setattr(ai, '_cloud_post', lambda *a, **k: pytest.fail('no paid health probe'))
    status = ai.ai_status()
    assert status['configured'] and not status['verified']
    monkeypatch.setenv('OPENAI_API_KEY', '')
    assert not ai.ai_status()['available']
    with pytest.raises(ai.AIError, match='Falta OPENAI_API_KEY'):
        ai.generate_json('s', {}, Answer)


@pytest.mark.parametrize('response', [
    {'status': 'incomplete', 'output': []},
    {'status': 'completed', 'output': [{'type': 'message', 'content': [{'type': 'refusal', 'refusal': 'No'}]}]},
    {'status': 'completed', 'output': [{'type': 'message', 'content': [{'type': 'output_text', 'text': '{"answer":"a"}'}]}]},
    {'status': 'completed', 'output': [{'type': 'message', 'content': [{'type': 'output_text', 'text': '{"answer":"okay", "extra":"bad"}'}]}]},
])
def test_refusal_truncation_and_invalid_schema_are_never_success(monkeypatch, response):
    use_openai(monkeypatch)
    monkeypatch.setattr(ai, '_cloud_post', lambda *a, **k: httpx.Response(200, json=response))
    with pytest.raises(ai.AIError):
        ai.generate_json('s', {}, Answer)
    assert not ai.ai_status()['verified']


def test_local_provider_is_rejected_without_any_network(monkeypatch):
    monkeypatch.setenv('JURIDIA_AI_PROVIDER', 'ollama')
    monkeypatch.setattr(ai, '_cloud_post', lambda *a, **kw: pytest.fail('Rejected provider must not send data'))
    monkeypatch.setattr(ai.httpx, 'get', lambda *a, **kw: pytest.fail('No local health probe'))
    monkeypatch.setattr(ai.httpx, 'post', lambda *a, **kw: pytest.fail('No local inference'))
    status = ai.ai_status()
    assert not status['configured'] and not status['available'] and status['provider'] == 'unknown'
    with pytest.raises(ai.AIError, match='modelos locales no están habilitados'):
        ai.generate_json('s', {}, Answer, images=['data:image/jpeg;base64,aGVsbG8='])


def test_failed_generation_can_be_retried_immediately(monkeypatch):
    use_openai(monkeypatch)
    monkeypatch.setattr(ai, '_cloud_post', lambda *a, **kw: completion({'answer': 'x'}))
    with pytest.raises(ai.AIError):
        ai.generate_json('s', {}, Answer)
    assert ai.ai_status()['available'] and not ai.ai_status()['verified']
    monkeypatch.setattr(ai, '_cloud_post', lambda *a, **kw: completion({'answer': 'Respuesta válida'}))
    ai.generate_json('s', {}, Answer)
    assert ai.ai_status()['verified']


def test_official_citations_use_server_sources_and_reject_invented_articles(monkeypatch):
    context = {'id': '', 'country': 'México', 'matter': '', 'context': ''}
    def generate(system, data, schema):
        assert data['official_legal_sources']
        return legal.ConsultationOutput(answer='El artículo 91 prevé la asignación de CURP.',
            cited_passage_ids=['law:ley-general-poblacion'], limitations=[], out_of_scope=False), {'provider': 'test'}
    monkeypatch.setattr(legal, 'generate_json', generate)
    result = legal.prepare_answer('¿Qué es la CURP?', context, [])
    citation = result['citations'][0]
    assert citation['origin'] == 'official'
    assert citation['url'] == 'https://www.diputados.gob.mx/LeyesBiblio/pdf/LGP.pdf'
    assert result['input_document_ids'] == []
    def invented(*args):
        return legal.ConsultationOutput(answer='El artículo 999 obliga a corregir los datos.',
            cited_passage_ids=['law:ley-general-poblacion'], limitations=[], out_of_scope=False), {}
    monkeypatch.setattr(legal, 'generate_json', invented)
    with pytest.raises(ai.AIError, match='sin respaldo'):
        legal.prepare_answer('CURP', context, [])


def test_unrelated_question_does_not_retrieve_arbitrary_laws():
    assert legal.retrieve_official_passages('Hola, ¿cómo te llamas?', {}) == []
    passages = legal.retrieve_official_passages('¿Qué documentos para mi queja PROFECO?', {})
    assert {p['passage_id'] for p in passages} == {'law:ley-consumidor-quejas', 'guide:queja-profeco'}
    # "Redacta" and "contactar" used to select the guide for a birth certificate.
    complaint = legal.retrieve_official_passages('Redacta una queja para contactar al proveedor.', {})
    assert {p['passage_id'] for p in complaint} == {'law:ley-consumidor-quejas', 'guide:queja-profeco'}


def test_article_validation_handles_punctuation_and_rejects_uncited_suffixes():
    legal.ensure_no_invented_authority('Está en el artículo 4o.', 'El artículo 4 reconoce un derecho.')
    with pytest.raises(ai.AIError):
        legal.ensure_no_invented_authority('El artículo 91 Bis establece algo.', 'El artículo 91 prevé la CURP.')


def test_risk_uses_selected_text_and_maps_each_finding_to_its_own_sources(monkeypatch):
    case = {'id': 'exp', 'context': '', 'matter': 'Consulta documental'}
    doc = {'id': 'oferta', 'case_id': 'exp', 'name': 'Oferta', 'text': 'El precio anunciado difiere del precio del ticket.'}
    law = 'law:lfpc-precios-cargos'
    def generate(system, data, schema):
        assert schema is legal.RiskOutput and 'Saul Goodman' in system
        assert law in {p['passage_id'] for p in data['official_legal_sources']}
        return schema(answer='Primero, conserva la oferta y el ticket.', limitations=[], out_of_scope=False,
            cited_passage_ids=[], findings=[{'category': 'possible_breach', 'level': 'medium', 'title': 'Precio distinto',
            'exposure': 'El artículo 7 obliga a respetar el precio ofertado.', 'mitigation': 'Compara el artículo y la fecha del ticket.',
            'cited_passage_ids': [law, 'p1', law]}]), {}
    monkeypatch.setattr(legal, 'generate_json', generate)
    answer = legal.prepare_answer('Revisa este archivo.', case, [doc], risk_review=True)
    finding, = answer['risk_findings']
    assert finding['citation_indexes'] == [0, 1]
    assert [c['document_id'] for c in answer['citations']] == ['official:lfpc-precios-cargos', 'oferta']
    assert answer['generation']['chat_style'] == 'saul'


@pytest.mark.parametrize('patch,scope', [
    ({'cited_passage_ids': ['inventada']}, False), ({'cited_passage_ids': ['p1']}, False),
    ({'exposure': 'Lo autorizan los arts. 7, 7 Bis y 999.'}, False),
    ({'mitigation': 'Consulta https://ejemplo.invalid para evitar el pago.'}, False), ({}, True),
])
def test_risk_rejects_unsupported_findings(patch, scope):
    sources = {'oficial': {'origin':'official','passage':'El artículo 7 y el artículo 7 Bis regulan el precio.'},
               'p1': {'origin':'private','passage':'El contrato dice artículo 999.'}}
    finding = {'category':'conditional','level':'low','title':'Condición de precio','exposure':'Depende de las condiciones ofertadas.',
               'mitigation':'Comprueba la etiqueta original.','cited_passage_ids':['oficial'], **patch}
    result=legal.RiskOutput(answer='Compara el precio y sus condiciones.',cited_passage_ids=['oficial'],limitations=[],
                            out_of_scope=scope,findings=[finding])
    with pytest.raises(ai.AIError):
        legal.validated_result(result,sources)


def test_unresolved_risk_has_no_severity_or_invented_source():
    output = legal.RiskOutput(answer='Falta saber qué trámite te están cobrando.', cited_passage_ids=[], limitations=[],
        out_of_scope=False, findings=[{'category':'unclear','level':'high','title':'Cobro sin identificar',
        'exposure':'Faltan datos sobre el trámite y la autoridad.','mitigation':'Pide el concepto del cobro y la entidad.','cited_passage_ids':[]}])
    citations, findings = legal.validated_result(output, {})
    assert citations == [] and findings[0]['level'] == 'unknown'
    legal.ensure_no_invented_authority('Consulte los arts. 7 y 7 Bis.', 'El artículo 7 y el artículo 7 Bis.')


def test_another_findings_citation_does_not_support_this_finding():
    evidence = {
        'precio': {'origin': 'official', 'passage': 'El artículo 7 obliga al proveedor a respetar el precio.'},
        'acta': {'origin': 'official', 'passage': 'El artículo 4 protege el derecho a la identidad.'},
    }
    result = legal.RiskOutput(
        answer='Revisa por separado el ticket y la solicitud del acta.',
        cited_passage_ids=['precio', 'acta'], limitations=[], out_of_scope=False,
        findings=[
            {'category': 'possible_breach', 'level': 'medium', 'title': 'Diferencia en el ticket',
             'exposure': 'El artículo 7 protege el precio anunciado.', 'mitigation': 'Compara el ticket y la etiqueta.',
             'cited_passage_ids': ['acta']},
            {'category': 'unclear', 'level': 'unknown', 'title': 'Otro cargo',
             'exposure': 'El concepto del pago aún no está claro.', 'mitigation': 'Pide el desglose al proveedor.',
             'cited_passage_ids': ['precio']},
        ],
    )
    with pytest.raises(ai.AIError, match='referencia jurídica sin respaldo'):
        legal.validated_result(result, evidence)
