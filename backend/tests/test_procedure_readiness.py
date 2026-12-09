from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.ai import AIError
from app.main import Base, app, attempts, engine
from app import procedure_readiness as readiness


@pytest.fixture
def client():
    attempts.clear()
    with TestClient(app) as client:
        yield client
    Base.metadata.drop_all(engine)


def account(client, name):
    response = client.post('/api/auth/register', json={'name': name, 'email': name + '@example.com',
                                                      'password': 'UnaClaveDePrueba123!'})
    return {'X-CSRF-Token': response.json()['csrf']}


def make_case(client, headers, slug):
    identifier = str(uuid4())
    response = client.put('/api/cases/' + identifier, headers=headers, json={'id': identifier, 'name': 'Trámite',
                          'country': 'México', 'region': 'Durango', 'locality': 'Durango', 'date': '2026-12-08',
                          'matter': 'Orientación', 'status': 'En preparación', 'procedure_id': slug})
    assert response.status_code == 200
    return identifier


def simulated_review(_instructions, dossier, schema):
    items = []
    for req in dossier['requirements']:
        doc = next((d for d in dossier['documents'] if d['kind'] in req['accepted_kinds']), None)
        evidence = [] if not doc else [{'document_id': doc['id'], 'quote': doc['evidence_text'].splitlines()[-1].split(']')[0].lstrip('[')}]
        items.append({'requirement_id': req['id'], 'detail': 'Resultado de la revisión de prueba.',
                      'status': 'ok' if evidence else 'missing', 'evidence': evidence})
    return schema(items=items), {'provider': 'test', 'model': 'simulado'}


def test_digital_copy_requires_confirmations_but_not_optional_photos(client, monkeypatch):
    headers = account(client, 'uno')
    case = make_case(client, headers, 'acta-nacimiento')
    url = f'/api/cases/{case}/readiness'
    monkeypatch.setattr(readiness, 'generate_json', lambda *_: pytest.fail('No hay evidencia que enviar.'))
    assert not client.get(f'/api/cases/{case}/checklist').json()['ready']
    assert client.get(url).json() is None
    assert client.post(url, headers=headers, json={}).json()['status'] == 'incomplete'
    confirm = ['llave-mx', 'datos-busqueda', 'medio-pago']
    report = client.post(url, headers=headers, json={'consent': True, 'confirmations': confirm}).json()
    assert report['status'] == 'ready' and report['generation'] is None and not report['practice']
    assert {i['status'] for i in report['items'] if not i['required']} == {'missing'}
    assert client.get(url).json() == report
    assert client.get('/api/workspace/export').json()['procedure_reviews'] == [report]
    assert client.post(url, headers=headers, json={'consent': True, 'confirmations': ['otra']}).status_code == 422
    assert any(row['action'] == 'cases.readiness' for row in client.get('/api/history').json())
    with TestClient(app) as other:
        other_headers = account(other, 'dos')
        assert other.get(url).status_code == 404
        assert other.post(url, headers=other_headers, json={'consent': True}).status_code == 404


def test_examples_are_isolated_and_revised_against_current_files(client, monkeypatch):
    headers = account(client, 'tres')
    case = client.post('/api/procedures/curp-correccion/example', headers=headers).json()['case_id']
    url = f'/api/cases/{case}/readiness'
    monkeypatch.setattr(readiness, 'generate_json', simulated_review)
    assert client.post(url, headers=headers, json={}).status_code == 422
    response = client.post(url, headers=headers, json={'consent': True})
    assert response.status_code == 200, response.text
    report = response.json()
    assert report['practice'] and report['status'] == 'ready' and report['generation']['provider'] == 'test'
    assert all(len(r['evidence'][0]['quote']) > 5 and not r['evidence'][0]['quote'].startswith('[E')
               for r in report['items'] if r['required'])
    assert client.get(url).json() == report

    source = next(d for d in client.get('/api/workspace').json()['documents'] if d['kind'] == 'identification')
    real_case = make_case(client, headers, 'curp-correccion')
    real_file = {'id': str(uuid4()), 'case_id': real_case, 'name': 'identidad.txt', 'text': source['text'],
                 'size': len(source['text'].encode()), 'created_at': source['created_at']}
    assert client.post('/api/documents', headers=headers, json=real_file).status_code == 201
    real = client.post(f'/api/cases/{real_case}/readiness', headers=headers, json={'consent': True}).json()
    assert real['status'] == 'incomplete' and real['excluded_samples'] == 1 and not real['practice']

    assert client.delete('/api/documents/' + source['id'], headers=headers).status_code == 204
    assert client.get(url).json() is None
    assert client.post(url, headers=headers, json={'consent': True}).json()['status'] == 'incomplete'


def test_unavailable_provider_and_invalid_quotes_do_not_publish(client, monkeypatch):
    headers = account(client, 'cuatro')
    case = client.post('/api/procedures/curp-correccion/example', headers=headers).json()['case_id']
    url = f'/api/cases/{case}/readiness'
    def unavailable(*args):
        raise AIError('Servicio temporalmente ocupado.')
    def invalid(*args):
        result, meta = simulated_review(*args)
        result.items[0].evidence[0].quote = 'Fragmento completamente inventado'
        return result, meta
    def wrong_document(*args):
        result, meta = simulated_review(*args)
        result.items[0].evidence[0].quote = result.items[1].evidence[0].quote
        return result, meta
    for generate in (unavailable, invalid, wrong_document):
        monkeypatch.setattr(readiness, 'generate_json', generate)
        assert client.post(url, headers=headers, json={'consent': True}).status_code == 503
        assert client.get(url).json() is None
    assert not any(e['action'] == 'cases.readiness' for e in client.get('/api/history').json())


def test_confirming_portal_access_reuses_current_document_review_only(client, monkeypatch):
    headers = account(client, 'acta-con-apoyo')
    case = client.post('/api/procedures/acta-nacimiento/example', headers=headers).json()['case_id']
    url = f'/api/cases/{case}/readiness'
    confirms = {'confirmations_only':True, 'consent':False, 'confirmations':['llave-mx', 'datos-busqueda', 'medio-pago']}
    assert client.post(url, headers=headers, json=confirms).status_code == 409
    monkeypatch.setattr(readiness, 'generate_json', simulated_review)
    first = client.post(url, headers=headers, json={'consent':True}).json()
    monkeypatch.setattr(readiness, 'generate_json', lambda *_: pytest.fail('La confirmación es local.'))
    updated = client.post(url, headers=headers, json=confirms).json()
    assert updated['status'] == 'ready' and updated['generation'] == first['generation']
    assert updated['checked_at'] == first['checked_at'] and updated['confirmations_updated_at']
    source = next(i for i in updated['items'] if i['id'] == 'curp-apoyo')
    assert source == next(i for i in first['items'] if i['id'] == 'curp-apoyo')
    assert client.post(url, headers=headers, json=confirms).json() == updated
    assert client.delete('/api/documents/' + source['document_ids'][0], headers=headers).status_code == 204
    assert client.post(url, headers=headers, json=confirms).status_code == 409


def test_changed_case_during_generation_does_not_publish(client, monkeypatch):
    headers = account(client, 'cinco')
    case = client.post('/api/procedures/curp-correccion/example', headers=headers).json()['case_id']
    url = f'/api/cases/{case}/readiness'
    doc = next(d for d in client.get('/api/workspace').json()['documents'] if d['case_id'] == case)
    def concurrent_edit(*args):
        response = client.delete('/api/documents/' + doc['id'], headers=headers)
        assert response.status_code == 204
        return simulated_review(*args)
    monkeypatch.setattr(readiness, 'generate_json', concurrent_edit)
    assert client.post(url, headers=headers, json={'consent': True}).status_code == 409
    assert client.get(url).json() is None
    assert client.get('/api/workspace/export').json()['procedure_reviews'] == []


def test_case_uses_remaining_evidence_space_and_never_certifies_a_clipped_file(client, monkeypatch):
    headers = account(client, 'seis')
    case = make_case(client, headers, 'curp-correccion')
    first = {'id': str(uuid4()), 'case_id': case, 'name': 'acta.txt', 'text': 'Acta transcrita. ' * 400,
             'size': 6800, 'created_at': '2026-12-08T12:00:00Z'}
    second = {**first, 'id': str(uuid4()), 'name': 'id.txt', 'text': 'Identificación transcrita. ' * 2000}
    for doc in (first, second):
        assert client.post('/api/documents', headers=headers, json=doc).status_code == 201
    def generate(_instructions, dossier, schema):
        documents = {d['id']: d for d in dossier['documents']}
        import re
        def original(doc):
            return ' '.join(re.sub(r'^\[E\d+\] ', '', line) for line in doc['evidence_text'].splitlines())
        assert original(documents[first['id']]) == first['text'].strip()
        assert documents[second['id']]['excerpt']
        assert sum(len(original(d)) for d in documents.values()) <= 36000
        docs = {'acta': first, 'identificacion': second}
        return schema(items=[{'requirement_id': req['id'], 'detail':'Lectura del archivo.',
                              'status':'ok' if req['id'] in docs else 'missing',
                              'evidence': [{'document_id':docs[req['id']]['id'],
                                            'quote':docs[req['id']]['text'][:16]}] if req['id'] in docs else []}
                             for req in dossier['requirements']]), {'model':'test'}
    monkeypatch.setattr(readiness, 'generate_json', generate)
    report = client.post(f'/api/cases/{case}/readiness', headers=headers, json={'consent': True}).json()
    assert report['status'] == 'needs_attention'
    assert [i['status'] for i in report['items'] if i['required']] == ['ok', 'unverified']


def test_model_cannot_waive_an_expired_photo_or_reuse_one_citation(monkeypatch):
    requirements = [{'id': 'acta', 'label': 'Acta', 'required': True, 'accepted_kinds': ['birth_certificate']},
                    {'id': 'identificacion', 'label': 'Identificación', 'required': True, 'accepted_kinds': ['identification']}]
    p = {'id':'curp-correccion', 'requirements': requirements, 'steps': ['Acude al módulo.']}
    first = {'id': str(uuid4()), 'kind':'birth_certificate', 'requirement_id':'acta', 'evidence_text':'Acta de práctica legible.',
             'issues':[], 'excerpt':False, 'photo':False}
    second = {**first, 'id': str(uuid4()), 'kind':'identification', 'requirement_id':'identificacion', 'photo':True,
              'evidence_text':'Identificación del titular.', 'issues':[{'code':'EXPIRED', 'message':'Vigencia vencida.'}]}
    dossier = {'documents':[first, second], 'practice':True, 'requirements':requirements, 'excluded_samples':0}
    monkeypatch.setattr(readiness, 'generate_json', simulated_review)
    report = readiness.evaluate(p, dossier, [])
    assert report['status'] == 'needs_attention' and report['items'][1]['detail'] == 'Vigencia vencida.'
    def reused(*args):
        result, meta = simulated_review(*args)
        result.items[1].evidence = result.items[0].evidence
        return result, meta
    second['issues'] = []
    monkeypatch.setattr(readiness, 'generate_json', reused)
    report = readiness.evaluate(p, dossier, [])
    assert report['status'] == 'needs_attention' and all(i['status'] == 'unverified' for i in report['items'])
