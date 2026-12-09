import os
import tempfile
from uuid import uuid4

os.environ['JURIDIA_DATABASE_URL'] = f'sqlite:///{tempfile.gettempdir().replace(chr(92), "/")}/juridia-test-{uuid4()}.db'

import pytest
from fastapi.testclient import TestClient
from app.main import app, attempts, engine, Base


@pytest.fixture(autouse=True)
def reset_database():
    Base.metadata.create_all(engine)
    attempts.clear()
    yield
    Base.metadata.drop_all(engine)


def account(client, name='Ana'):
    response = client.post('/api/auth/register', json={'name': name, 'email': f'{name.lower()}@example.com', 'password': 'UnaClaveDePrueba123!'}, headers={'Origin': 'http://testserver'})
    assert response.status_code == 201, response.text
    return {'X-CSRF-Token': response.json()['csrf']}


def create_case(client, headers, **updates):
    value = {'id': str(uuid4()), 'name': 'Festival de prueba', 'country': 'México', 'region': 'Puebla', 'locality': 'Puebla', 'date': '2026-11-21', 'matter': 'Contratos', 'context': '', 'status': 'En preparación', **updates}
    result = client.put(f'/api/cases/{value["id"]}', json=value, headers=headers)
    assert result.status_code == 200, result.text
    return value


def create_document(client, headers, case):
    doc = {'id': str(uuid4()), 'case_id': case['id'], 'name': 'contrato.txt', 'text': 'Partes: Ana y Proveedor.\n\nCancelación: anticipo por acordar.', 'size': 1, 'created_at': '2026-10-07T00:00:00Z'}
    result = client.post('/api/documents', json=doc, headers=headers)
    assert result.status_code == 201, result.text
    return doc


def test_saved_risk_examples_are_idempotent_private_and_available_without_ai(monkeypatch):
    from app import legal

    def unexpected_generation(*_args, **_kwargs):
        pytest.fail('Opening a saved example must not generate a new answer')

    monkeypatch.setattr(legal, 'generate_json', unexpected_generation)
    path = '/api/workspace/history-examples'
    with TestClient(app) as first, TestClient(app) as second:
        assert first.post(path).status_code == 401
        headers = account(first)
        other_headers = account(second, 'Ema')
        case = create_case(first, headers)
        assert first.post(path).status_code == 403
        assert first.post(path, headers=headers).status_code == 204
        personal = first.get('/api/workspace').json()
        assert [c['id'] for c in personal['cases']] == [case['id']]
        samples = personal['consultations']
        assert len(samples) == 4
        assert all(t['is_demo_script'] and 'generation' not in t and not t['case_id'] for t in samples)
        threads = {t['conversation_id'] for t in samples}
        assert len(threads) == 2
        assert {t['example_id'] for t in samples} == {'ticket-tienda', 'segunda-copia'}
        for t in samples:
            assert not t['input_document_ids']
            assert {c['origin'] for c in t['citations']} <= {'official', 'example'}
            finding = t['risk_findings'][0]
            assert finding['mitigation'] and finding['citation_indexes']
            assert any(t['citations'][i]['origin'] == 'official' for i in finding['citation_indexes'])
        events = first.get('/api/history', params={'category': 'risk'}).json()
        assert len(events) == 4 and {e['target']['id'] for e in events} == threads
        assert all('ejemplo' in e['description'].lower() for e in events)
        assert first.post(path, headers=headers).status_code == 204
        assert first.get('/api/workspace').json()['consultations'] == samples
        assert second.post(path, headers=other_headers).status_code == 204
        assert threads.isdisjoint(t['conversation_id'] for t in second.get('/api/workspace').json()['consultations'])
        first.post('/api/auth/logout', headers=headers)
        login = first.post('/api/auth/login', json={'email': 'ana@example.com', 'password': 'UnaClaveDePrueba123!'})
        assert first.post(path, headers={'X-CSRF-Token': login.json()['csrf']}).status_code == 204
        assert first.get('/api/history', params={'category': 'risk'}).json() == events


def test_chat_examples_match_downloads_and_return_real_requirements():
    from app.chat_examples import ATTACHMENTS, file_passage
    from app.catalog import PROCEDURES

    with TestClient(app) as c:
        catalog = c.get('/api/chat/examples').json()
        assert len(catalog['questions']) == 8
        assert [card['procedure'] for card in catalog['procedures']] == PROCEDURES
        markers = {'ticket-tienda': '$650', 'orden-servicio': '$300', 'cotejo-curp': 'Segundo apellido: Vela', 'ficha-acta': 'pendiente de confirmar'}
        assert len(catalog['files']) == len(markers)
        for card, fixture in zip(catalog['files'], ATTACHMENTS):
            download = c.get(card['file']['url'])
            assert download.status_code == 200 and fixture.filename in download.headers['content-disposition']
            assert download.headers['content-type'] == 'application/pdf' and download.content.startswith(b'%PDF-')
            assert card['file']['name'] == fixture.filename
            assert markers[fixture.id] in file_passage(fixture)['passage']
        assert c.get('/api/chat/examples/apellido-curp/file').status_code == 404
        assert c.get('/api/chat/examples/no-existe/file').status_code == 404


def test_chat_example_consent_context_and_followup(monkeypatch):
    from app import legal
    from app.chat_examples import EXAMPLES
    seen = []
    def generate(_system, data, schema):
        seen.append(data)
        ids = [p['passage_id'] for p in data.get('example_passages', [])]
        return schema(answer='La orden contiene un anticipo y un precio total.', cited_passage_ids=ids,
                      limitations=[], out_of_scope=False), {'model': 'prueba', 'provider': 'test'}
    monkeypatch.setattr(legal, 'generate_json', generate)
    with TestClient(app) as c:
        headers = account(c)
        thread = str(uuid4())
        target = EXAMPLES['orden-servicio']
        payload = {'question': target.prompt, 'example_id': target.id, 'conversation_id': thread, 'mode': 'ai'}
        assert c.post('/api/consultations', json=payload, headers=headers).status_code == 422
        payload['consent'] = True
        case = create_case(c, headers)
        for change in ({'case_id':case['id']}, {'document_ids':[str(uuid4())]}, {'mode':'document'}, {'example_id':'inexistente'}):
            assert c.post('/api/consultations', json={**payload, **change}, headers=headers).status_code == 422
        assert not seen
        # Even a reused conversation ID cannot copy a private turn into the example.
        original = {'question': 'Dato reservado de la conversación original.', 'conversation_id': thread, 'consent': True}
        assert c.post('/api/consultations', json=original, headers=headers).status_code == 201
        reply = c.post('/api/consultations', json=payload, headers=headers)
        assert reply.status_code == 201, reply.text
        assert seen[-1]['conversation_history'] == seen[-1]['private_passages'] == []
        assert reply.json()['citations'][0]['origin'] == 'example' and reply.json()['input_document_ids'] == []
        assert c.post('/api/consultations', json={**payload, 'question':'¿Cuál era el anticipo?'}, headers=headers).status_code == 201
        assert [turn['question'] for turn in seen[-1]['conversation_history']] == [target.prompt]
        assert c.get('/api/workspace').json()['documents'] == []
        assert any(row.get('example_id') == target.id for row in c.get('/api/workspace').json()['consultations'])


def test_file_example_cannot_be_published_without_its_own_evidence(monkeypatch):
    from app import legal
    from app.chat_examples import EXAMPLES
    def omit(_system, _data, schema):
        return schema(answer='Respuesta que no cita el archivo elegido.', cited_passage_ids=[],
                      limitations=[], out_of_scope=False), {'model':'prueba', 'provider':'test'}
    monkeypatch.setattr(legal, 'generate_json', omit)
    with TestClient(app) as c:
        headers = account(c)
        example = EXAMPLES['ficha-acta']
        response = c.post('/api/consultations', json={'question': example.prompt, 'example_id': example.id, 'consent': True}, headers=headers)
        assert response.status_code == 503 and 'fuente del ejemplo' in response.json()['detail']
        assert c.get('/api/workspace').json()['consultations'] == []


def test_risk_mode_requires_consent_and_persists_only_under_the_owner(monkeypatch):
    from app import legal
    def generate(_prompt, _payload, schema):
        assert schema is legal.RiskOutput
        return schema(answer='Revisemos de qué copia se trata.', cited_passage_ids=[], limitations=[], out_of_scope=False,
            findings=[{'category':'conditional','level':'low','title':'Copia posterior','exposure':'La gratuidad se refiere a la primera copia.',
                       'mitigation':'Confirma la tarifa publicada por la entidad.','cited_passage_ids':['law:constitucion-identidad']}]), {'model':'prueba','provider':'test'}
    with TestClient(app) as client:
        headers=account(client)
        payload={'question':'¿Cobrar la segunda copia del acta es ilegal?', 'mode':'risk'}
        monkeypatch.setattr(legal,'generate_json',lambda *_:pytest.fail('Se llamó al proveedor sin consentimiento'))
        assert client.post('/api/consultations',headers=headers,json=payload).status_code == 422
        monkeypatch.setattr(legal,'generate_json',generate)
        response=client.post('/api/consultations',headers=headers,json={**payload,'consent':True})
        assert response.status_code == 201, response.text
        turn=response.json()
        saved=client.get('/api/workspace').json()['consultations'][0]
        assert saved['risk_findings']==turn['risk_findings'] and saved['citations'][0]['origin']=='official'
        assert any(h['description']=='Revisión de riesgos guardada.' for h in client.get('/api/history').json())
        account(client,'Otra')
        assert client.get('/api/workspace').json()['consultations']==[]


def test_session_csrf_logout_and_origin():
    with TestClient(app) as c:
        assert c.get('/api/workspace').status_code == 401
        headers = account(c)
        assert 'HttpOnly' in c.post('/api/auth/login', json={'email': 'ana@example.com', 'password': 'UnaClaveDePrueba123!'}).headers['set-cookie']
        headers = {'X-CSRF-Token': c.get('/api/auth/me').json()['csrf']}
        assert c.post('/api/auth/logout').status_code == 403
        assert c.post('/api/auth/logout', headers={b'X-CSRF-Token': b'\xff'}).status_code == 403
        assert c.post('/api/auth/logout', headers={**headers, 'Origin': 'https://untrusted.example'}).status_code == 403
        assert c.post('/api/auth/logout', headers=headers).status_code == 204
        assert c.get('/api/workspace').status_code == 401


def test_login_accepts_existing_password_without_registration_length_rule():
    from app.main import SessionLocal, UserRow, hasher
    with TestClient(app) as c:
        with SessionLocal() as db:
            db.add(UserRow(id=str(uuid4()), name='Cuenta anterior', email='legacy@example.com',
                           password_hash=hasher.hash('Vieja123')))
            db.commit()
        wrong = c.post('/api/auth/login', json={'email': 'legacy@example.com', 'password': 'otra'})
        assert wrong.status_code == 401
        assert wrong.json()['detail'] == 'Correo o contraseña incorrectos.'
        result = c.post('/api/auth/login', json={'email': 'legacy@example.com', 'password': 'Vieja123'})
        assert result.status_code == 200
        assert c.get('/api/workspace').status_code == 200
        registration = c.post('/api/auth/register', json={
            'name': 'Nueva', 'email': 'new@example.com', 'password': 'Vieja123'})
        assert registration.status_code == 422
        assert '12 caracteres' in registration.json()['detail']


@pytest.mark.parametrize('path, body, expected', [
    ('login', {'email': 'correo-invalido', 'password': 'ClavePrivada123!'}, 'correo electrónico válido'),
    ('login', {'email': 'ana@example.com', 'password': ''}, 'Escribe tu contraseña'),
    ('register', {'name': 'Ana', 'email': 'ana@example.com', 'password': 'Secreto'}, '12 caracteres'),
])
def test_auth_validation_is_readable_and_does_not_echo_password(path, body, expected):
    with TestClient(app) as c:
        result = c.post(f'/api/auth/{path}', json=body)
        assert result.status_code == 422
        assert expected in result.json()['detail']
        if body['password']:
            assert body['password'] not in result.text


def test_private_resource_isolation():
    with TestClient(app) as a, TestClient(app) as b:
        ah = account(a, 'Ana'); bh = account(b, 'Beto')
        case = create_case(a, ah); doc = create_document(a, ah, case)
        assert b.get('/api/workspace').json()['cases'] == []
        assert b.put(f'/api/cases/{case["id"]}', json=case, headers=bh).status_code == 404
        assert b.delete(f'/api/documents/{doc["id"]}', headers=bh).status_code == 404
        assert b.post('/api/consultations', json={'case_id': case['id'], 'question': 'cancelación', 'consent': True, 'document_ids': [doc['id']]}, headers=bh).status_code == 404
        other_case = create_case(b, bh)
        assert b.post('/api/documents', json={**doc, 'case_id': other_case['id']}, headers=bh).status_code == 404
        assert b.post('/api/consultations', json={'case_id': other_case['id'], 'question': 'cancelación', 'consent': True, 'document_ids': [doc['id']]}, headers=bh).status_code == 404


def test_evidence_is_private_context_is_snapshot_and_deletion_invalidates():
    with TestClient(app) as c:
        headers = account(c); case = create_case(c, headers); doc = create_document(c, headers, case)
        answer = c.post('/api/consultations', json={'case_id': case['id'], 'question': '¿Qué dice sobre la cancelación?', 'mode': 'document', 'consent': True, 'document_ids': [doc['id']]}, headers=headers)
        assert answer.status_code == 201, answer.text
        result = answer.json()
        assert result['outcome'] == 'INSUFFICIENT_EVIDENCE'
        assert result['citations'][0]['passage'] == 'Cancelación: anticipo por acordar.'
        assert result['citations'][0]['origin'] == 'private'
        assert 'profesional' in result['disclaimer']
        create_case(c, headers, **{**case, 'locality': 'Atlixco'})
        assert c.get('/api/workspace').json()['consultations'][0]['context']['locality'] == 'Puebla'
        assert c.delete(f'/api/documents/{doc["id"]}', headers=headers).status_code == 204
        workspace = c.get('/api/workspace').json()
        assert workspace['documents'] == []
        assert workspace['consultations'] == []


def test_empty_corpus_abstains_and_does_not_read_unselected_documents():
    with TestClient(app) as c:
        headers = account(c); case = create_case(c, headers); create_document(c, headers, case)
        answer = c.post('/api/consultations', json={'case_id': case['id'], 'question': 'cancelación', 'mode': 'document', 'consent': True, 'document_ids': []}, headers=headers).json()
        assert answer['outcome'] == 'INSUFFICIENT_EVIDENCE'
        assert answer['citations'] == []


def test_documents_cannot_be_rewritten_or_attached_to_another_case_query():
    with TestClient(app) as c:
        headers = account(c); case = create_case(c, headers); doc = create_document(c, headers, case)
        assert c.post('/api/documents', json={**doc, 'text': 'Texto reemplazado'}, headers=headers).status_code == 409
        second = create_case(c, headers)
        assert c.post('/api/consultations', json={'case_id': second['id'], 'question': 'cancelación', 'consent': True, 'document_ids': [doc['id']]}, headers=headers).status_code == 404


def test_reject_unsupported_binary_and_empty_context():
    with TestClient(app) as c:
        headers = account(c); case = create_case(c, headers)
        template = {'id': str(uuid4()), 'case_id': case['id'], 'name': 'archivo.pdf', 'text': 'text', 'size': 4, 'created_at': '2026-10-07T00:00:00Z'}
        assert c.post('/api/documents', json=template, headers=headers).status_code == 415
        assert c.post('/api/documents', json={**template, 'name': 'a.txt', 'text': '\u0000'}, headers=headers).status_code == 415
        assert c.post('/api/documents', json={**template, 'name': 'a.txt', 'text': 'á' * 600000}, headers=headers).status_code == 413
        assert c.put(f'/api/cases/{case["id"]}', json={**case, 'locality': '   '}, headers=headers).status_code == 422


def test_draft_revision_conflict_and_case_cascade():
    with TestClient(app) as c:
        headers = account(c); case = create_case(c, headers); create_document(c, headers, case)
        draft = {'id': str(uuid4()), 'case_id': case['id'], 'kind': 'Recinto', 'title': 'Borrador', 'text': 'Texto inicial', 'original_text': 'Texto inicial', 'version': 1, 'updated_at': '2026-10-07T00:00:00Z'}
        url = f'/api/drafts/{draft["id"]}'
        assert c.put(url, json=draft, headers=headers).status_code == 200
        assert c.put(url, json=draft, headers=headers).status_code == 409
        result = c.put(url, json={**draft, 'text': 'Editado', 'original_text': 'Manipulado', 'version': 2}, headers=headers)
        assert result.status_code == 200
        assert result.json()['original_text'] == 'Texto inicial'
        assert c.delete(f'/api/cases/{case["id"]}', headers=headers).status_code == 204
        assert c.get('/api/workspace').json() == {'cases': [], 'documents': [], 'drafts': [], 'consultations': [], 'tasks': []}


def test_authentication_rate_limit():
    with TestClient(app) as c:
        for _ in range(10):
            assert c.post('/api/auth/login', json={'email': 'nobody@example.com', 'password': 'UnaClaveDePrueba123!'}).status_code == 401
        response = c.post('/api/auth/login', json={'email': 'nobody@example.com', 'password': 'UnaClaveDePrueba123!'})
        assert response.status_code == 429
        assert response.headers['Retry-After'] == '60'


def test_draft_copies_preserve_versions_and_cannot_satisfy_procedure_requirements():
    with TestClient(app) as a, TestClient(app) as b:
        ah, bh = account(a), account(b, 'Beto')
        case = create_case(a, ah, procedure_id='queja-profeco')
        draft = {'id': str(uuid4()), 'case_id': case['id'], 'kind': 'Relato', 'title': 'Queja: compra/servicio',
                 'text': 'Mi relato inicial.', 'original_text': 'Mi relato inicial.', 'version': 1,
                 'updated_at': '2026-12-08T00:00:00Z'}
        url = f'/api/drafts/{draft["id"]}'
        assert a.put(url, json=draft, headers=ah).status_code == 200
        assert a.put(url, json={**draft, 'version': 2, 'text': 'Solicito la devolución de $150.'}, headers=ah).status_code == 200
        archive = f'{url}/versions/1/document'
        assert b.put(archive, headers=bh).status_code == 404
        assert a.put(archive).status_code == 403
        assert a.put(f'{url}/versions/3/document', headers=ah).status_code == 404
        first = a.put(archive, headers=ah).json()
        assert first['draft_source'] == {'id': draft['id'], 'version': 1}
        assert first['text'] == draft['text'] and first['case_id'] == case['id']
        assert '/' not in first['name'] and ':' not in first['name']
        assert a.put(archive, headers=ah).json() == first
        second = a.put(f'{url}/versions/2/document', headers=ah).json()
        assert second['id'] != first['id']
        assert a.get(f'/api/documents/{second["id"]}/file').content == second['text'].encode('utf-8')
        assert b.get(f'/api/documents/{first["id"]}/file').status_code == 404
        events = a.get('/api/history', params={'category': 'document'}).json()
        assert sorted(e['target']['id'] for e in events) == sorted([first['id'], second['id']])
        report = a.post(f'/api/cases/{case["id"]}/readiness', json={'consent': False}, headers=ah).json()
        assert report['status'] == 'incomplete' and report['generation'] is None
        assert report['excluded_samples'] == 0
        assert a.delete(url, headers=ah).status_code == 204
        assert a.get(f'/api/documents/{first["id"]}/file').content == draft['text'].encode('utf-8')
        assert len(a.get('/api/workspace').json()['documents']) == 2


def test_template_history_restore_conflict_and_private_access(monkeypatch):
    from app import legal
    from app.main import DraftVersion, SessionLocal
    from sqlalchemy import select
    monkeypatch.setattr(legal, 'generate_json', lambda *args: pytest.fail('Template mode must not call AI'))
    with TestClient(app) as a, TestClient(app) as b:
        ah = account(a, 'Ana'); account(b, 'Beto')
        case = create_case(a, ah)
        response = a.post('/api/drafts/generate', json={'case_id': case['id'], 'kind': 'Recinto', 'parties': 'Ana y Proveedor', 'terms': '', 'mode': 'template'}, headers=ah)
        assert response.status_code == 201, response.text
        first = response.json()
        assert 'generation' not in first and '[PENDIENTE:' in first['text']
        url = f'/api/drafts/{first["id"]}'
        assert b.get(f'{url}/versions').status_code == 404
        second = a.put(url, json={**first, 'version': 2, 'text': 'Edición manual'}, headers=ah)
        assert second.status_code == 200
        assert a.put(url, json={**first, 'version': 2, 'text': 'Edición obsoleta'}, headers=ah).status_code == 409
        versions = a.get(f'{url}/versions').json()
        assert [v['version'] for v in versions] == [2, 1]
        assert versions[1]['text'] == first['text']
        restored = a.put(url, json={**second.json(), 'version': 3, 'text': versions[1]['text']}, headers=ah)
        assert restored.status_code == 200
        assert [v['version'] for v in a.get(f'{url}/versions').json()] == [3, 2, 1]
        exported = a.get('/api/workspace/export').json()
        assert sorted(v['version'] for v in exported['draft_versions']) == [1, 2, 3]
        assert b.get('/api/workspace/export').json()['draft_versions'] == []
        assert a.delete(url, headers=ah).status_code == 204
        stale_edit = {**restored.json(), 'version': 4, 'text': 'Edición abierta antes de eliminar'}
        assert a.put(url, json=stale_edit, headers=ah).status_code == 409
        assert a.get('/api/workspace').json()['drafts'] == []
        assert a.get(f'{url}/versions').status_code == 404
        with SessionLocal() as db:
            assert db.scalar(select(DraftVersion)) is None


def test_case_deletion_cleans_history():
    from app.main import DraftVersion, SessionLocal
    from sqlalchemy import select
    with TestClient(app) as c:
        headers = account(c); case = create_case(c, headers)
        response = c.post('/api/drafts/generate', json={'case_id': case['id'], 'kind': 'Recinto', 'mode': 'template'}, headers=headers)
        assert response.status_code == 201
        assert c.delete(f'/api/cases/{case["id"]}', headers=headers).status_code == 204
        with SessionLocal() as db:
            assert db.scalar(select(DraftVersion)) is None


def test_local_review_never_calls_ai_and_deletes_uncited_inputs(monkeypatch):
    from app import legal
    monkeypatch.setattr(legal, 'generate_json', lambda *args: pytest.fail('Document mode must not call AI'))
    with TestClient(app) as c:
        headers = account(c); case = create_case(c, headers); doc = create_document(c, headers, case)
        result = c.post('/api/consultations', json={'case_id': case['id'], 'question': 'seguros', 'consent': True, 'document_ids': [doc['id']], 'mode': 'document'}, headers=headers)
        assert result.status_code == 201
        assert result.json()['citations'] == []
        assert 'generation' not in result.json()
        assert c.delete(f'/api/documents/{doc["id"]}', headers=headers).status_code == 204
        assert c.get('/api/workspace').json()['consultations'] == []


def test_ai_validated_citations_and_provider_failure(monkeypatch):
    from app import legal
    from app.ai import AIError
    with TestClient(app) as c:
        headers = account(c); case = create_case(c, headers); doc = create_document(c, headers, case)
        payload = {'case_id': case['id'], 'question': 'cancelación', 'consent': True, 'document_ids': [doc['id']], 'mode': 'ai'}
        def fake_generation(*args):
            return legal.ConsultationOutput(answer='El documento deja el anticipo por acordar.', cited_passage_ids=['p1'], limitations=[], out_of_scope=False), {'provider': 'test', 'model': 'test', 'generated_at': '2026-10-15T00:00:00Z'}
        monkeypatch.setattr(legal, 'generate_json', fake_generation)
        response = c.post('/api/consultations', json=payload, headers=headers)
        assert response.status_code == 201
        assert response.json()['outcome'] == 'DOCUMENT_REVIEW'
        assert response.json()['citations'][0]['passage'] in doc['text']
        def unavailable(*args):
            raise AIError('Motor no disponible.')
        monkeypatch.setattr(legal, 'generate_json', unavailable)
        assert c.post('/api/consultations', json=payload, headers=headers).status_code == 503
        assert len(c.get('/api/workspace').json()['consultations']) == 1
        def invented(*args):
            return legal.ConsultationOutput(answer='Una respuesta sin respaldo.', cited_passage_ids=['inventado'], limitations=[], out_of_scope=False), {}
        monkeypatch.setattr(legal, 'generate_json', invented)
        assert c.post('/api/consultations', json=payload, headers=headers).status_code == 503
        assert len(c.get('/api/workspace').json()['consultations']) == 1

def test_chat_history_is_private_bounded_and_optional_case(monkeypatch):
    from app import legal
    seen = []
    def generate(system, data, schema):
        seen.append(data)
        return legal.ConsultationOutput(answer='Respuesta generada para esta conversación.', cited_passage_ids=[], limitations=[], out_of_scope=False), {'provider': 'test', 'model': 'test'}
    monkeypatch.setattr(legal, 'generate_json', generate)
    with TestClient(app) as a, TestClient(app) as b:
        ah = account(a, 'ChatAna'); bh = account(b, 'ChatBeto')
        thread = str(uuid4())
        payload = {'consent': True, 'question': 'Mi evento se llama Aurora.', 'conversation_id': thread}
        first = a.post('/api/consultations', json=payload, headers=ah)
        assert first.status_code == 201
        assert first.json()['case_id'] == ''
        assert seen[-1]['conversation_history'] == []
        assert a.post('/api/consultations', json={**payload, 'question': '¿Cómo se llama mi evento?'}, headers=ah).status_code == 201
        assert seen[-1]['conversation_history'][0]['question'] == payload['question']
        assert b.post('/api/consultations', json=payload, headers=bh).status_code == 201
        assert seen[-1]['conversation_history'] == []
        assert a.post('/api/consultations', json={**payload, 'conversation_id': str(uuid4())}, headers=ah).status_code == 201
        assert seen[-1]['conversation_history'] == []
        assert len(a.get('/api/workspace').json()['cases']) == 0
        case = create_case(a, ah); doc = create_document(a, ah, case)
        assert a.post('/api/consultations', json={**payload, 'consent': True, 'document_ids': [doc['id']]}, headers=ah).status_code == 404
