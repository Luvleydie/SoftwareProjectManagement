from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
import pymupdf
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app import legal
from app.main import Base, SessionLocal, UserRow, app, attempts, engine
from app.practice_profiles import HistorySeed
from app import practice_routes
from app.practice_routes import BROWSER_COOKIE, PREFIX
from test_api import create_case


@pytest.fixture(autouse=True)
def database():
    Base.metadata.create_all(engine)
    attempts.clear()
    yield
    Base.metadata.drop_all(engine)


def open_as(client, slug):
    response = client.post(f'{PREFIX}/{slug}')
    assert response.status_code == 200, response.text
    assert client.get('/api/auth/me').json() == response.json()
    return {'x-csrf-token': response.json()['csrf']}


def test_shared_demo_accepts_registration_and_keeps_accounts_separate(monkeypatch):
    monkeypatch.setattr(app.state, 'shared_demo', True, raising=False)
    with TestClient(app) as client, TestClient(app) as visitor:
        assert client.get('/api/health').json()['mode'] == 'shared-demo'
        assert client.get(PREFIX).json() == []
        assert client.post(f'{PREFIX}/marina').status_code == 403
        assert client.get('/api/workspace').status_code == 401
        new_user = {'email': 'visitante@example.com', 'password': 'ClaveDePrueba1234!', 'name': 'Visitante'}
        signup = client.post('/api/auth/register', json=new_user)
        assert signup.status_code == 201
        assert client.get('/api/auth/me').json()['user']['email'] == new_user['email']
        assert visitor.post('/api/auth/register', json=new_user).status_code == 409
        other = visitor.post('/api/auth/register', json={**new_user, 'name': 'Otra', 'email': 'otra@example.com'})
        assert other.status_code == 201
        headers = {'x-csrf-token': signup.json()['csrf']}
        case = create_case(client, headers)
        assert visitor.get('/api/workspace').json()['cases'] == []
        assert client.post('/api/auth/logout', headers=headers).status_code == 204
        assert client.get('/api/workspace').status_code == 401
        assert client.post('/api/auth/login', json={key: new_user[key] for key in ('email', 'password')}).status_code == 200
        assert client.get('/api/workspace').json()['cases'][0]['id'] == case['id']


def test_codespace_translated_origin_is_scoped_to_the_public_demo(monkeypatch):
    from starlette.requests import Request
    from app.main import forwarded_visit_origin

    public = 'example-8217.app.github.dev'
    monkeypatch.setattr(app.state, 'codespace_host', public, raising=False)
    headers = {'host': 'localhost:8217', 'x-forwarded-host': public, 'x-forwarded-proto': 'https',
               'sec-fetch-site': 'same-origin'}

    def check(fields, peer='127.0.0.1', origin='http://localhost:8217'):
        request = Request({'type': 'http', 'client': (peer, 1234),
                           'headers': [(k.encode(), v.encode()) for k, v in fields.items()]})
        return forwarded_visit_origin(request, origin)

    assert check(headers)
    assert not check({**headers, 'sec-fetch-site':'cross-site'})
    assert not check({**headers, 'x-forwarded-host':'another-8217.app.github.dev'})
    assert not check(headers, peer='192.0.2.2')
    assert not check(headers, origin='https://otro.example')


def test_all_profiles_contain_editable_records_downloadable_sources_and_history():
    with TestClient(app) as client:
        catalog = client.get(PREFIX)
        assert 'HttpOnly' in catalog.headers['set-cookie']
        profiles = catalog.json()
        assert [p['id'] for p in profiles] == ['marina', 'bruno', 'ines']
        assert client.get('/api/workspace').status_code == 401
        for profile in profiles:
            headers = open_as(client, profile['id'])
            assert client.get('/api/auth/me').json()['user']['demo_profile'] == profile['id']
            assert client.get('/api/profile').json()['full_name'] == profile['name']
            data = client.get('/api/workspace/export').json()
            assert len(data['cases']) == len(data['drafts']) == len(data['tasks']) == 2
            assert len(data['documents']) == 6 and len(data['draft_versions']) == 4
            assert sum(d.get('sample_note_model') == 'gemini-3.5-flash-lite' for d in data['documents']) == 2
            assert len(data['consultations']) == 8
            assert len({m['conversation_id'] for m in data['consultations']}) == 4
            history = client.get('/api/history').json()
            assert {c['id'] for c in data['cases']} == {e['case_id'] for e in history if e['case_id']}
            risk_threads = {t['conversation_id'] for t in data['consultations'] if t.get('risk_findings')}
            assert len(risk_threads) == 2
            assert {e['target']['id'] for e in history if e['category'] == 'risk'} == risk_threads
            assert {'profile', 'case', 'document', 'draft', 'task', 'chat', 'risk'} <= {e['category'] for e in history}
            for doc in data['documents']:
                download = client.get(f"/api/documents/{doc['id']}/file")
                assert doc['name'].endswith('.pdf') and download.headers['content-type'] == 'application/pdf'
                assert doc['size'] == len(download.content)
                with pymupdf.open(stream=download.content) as pdf:
                    text = pdf[0].get_text()
                    assert 'FICTICIO · SIN VALIDEZ OFICIAL' in text and len(pdf) == 1
                    if doc.get('sample_note_model'):
                        assert 'GEMINI 3.5 FLASH-LITE' in text
                assert client.get(f"/api/documents/{doc['id']}/preview").headers['content-type'] == 'image/png'
            for turn in data['consultations']:
                assert turn['is_demo_script'] and 'generation' not in turn
                for c in turn['citations']:
                    if c['origin'] == 'official':
                        assert c['url'].startswith('https://')
                        continue
                    source = next(d for d in data['documents'] if d['id'] == c['document_id'])
                    assert source['case_id'] == turn['case_id'] and c['passage'] in source['text']
                for finding in turn.get('risk_findings', []):
                    evidence = [turn['citations'][i] for i in finding['citation_indexes']]
                    assert {c['origin'] for c in evidence} == {'private', 'official'}
                    assert finding['exposure'] and finding['mitigation']
            draft = data['drafts'][0]
            edited = {**draft, 'version': 3, 'text': 'Cambios de ensayo de ' + profile['name']}
            assert client.put('/api/drafts/' + draft['id'], json=edited, headers=headers).status_code == 200
            assert client.post('/api/auth/logout', headers=headers).status_code == 204
            headers = open_as(client, profile['id'])
            versions = client.get(f"/api/drafts/{draft['id']}/versions").json()
            assert versions[0]['text'] == edited['text'] and len(versions) == 3
            assert len(client.get('/api/workspace').json()['cases']) == 2
            assert client.post('/api/auth/logout', headers=headers).status_code == 204


def test_profiles_are_private_by_browser_and_cannot_replace_a_signed_in_account():
    with TestClient(app) as first, TestClient(app) as other:
        headers = open_as(first, 'marina')
        first_case = first.get('/api/workspace').json()['cases'][0]
        assert first.post(PREFIX + '/bruno').status_code == 409
        assert first.post(PREFIX + '/marina').json()['csrf'] == headers['x-csrf-token']
        other_headers = open_as(other, 'marina')
        assert all(c['id'] != first_case['id'] for c in other.get('/api/workspace').json()['cases'])
        assert other.delete('/api/cases/' + first_case['id'], headers=other_headers).status_code == 404
        first.post('/api/auth/logout', headers=headers)
        personal = first.post('/api/auth/register', json={'name': 'Ejemplo', 'email': 'cliente@example.com', 'password': 'UnaClaveDePrueba123!'}).json()
        assert first.post(PREFIX + '/marina').status_code == 409
        assert first.get('/api/auth/me').json() == personal
        first.post('/api/auth/logout', headers={'x-csrf-token': personal['csrf']})
        assert first.post(PREFIX + '/ines', headers={'origin': 'https://foreign.invalid'}).status_code == 403
        assert first.post(PREFIX + '/inventado').status_code == 404


def test_old_profile_files_upgrade_in_place_without_changing_a_manual_edit(monkeypatch):
    from app.main import Artifact
    from app.practice_papers import PRACTICE
    from app.practice_profiles import PROFILES
    from app.records import DocumentFile

    with TestClient(app) as client:
        with monkeypatch.context() as previous:
            previous.setattr(practice_routes, 'ensure_practice_history', lambda *_: False)
            open_as(client, 'marina')
        with SessionLocal.begin() as db:
            case = next(c for c in db.scalars(select(Artifact).where(Artifact.kind == 'cases'))
                        if c.data['procedure_id'] == 'curp-correccion')
            old_files = PROFILES['marina'].cases[0].documents
            saved_ids = {}
            for key, passage in old_files:
                doc = next(d for d in db.scalars(select(Artifact).where(Artifact.case_id == case.id, Artifact.kind == 'documents'))
                           if passage in d.data['text'])
                pristine = PRACTICE + '\n\n' + passage
                body = pristine if key == 'transcripcion-acta.txt' else 'Mi edición privada.'
                doc.data = {**doc.data, 'name': key, 'text': body, 'size': len(pristine.encode()), 'mime_type': 'text/plain'}
                blob = db.get(DocumentFile, doc.id)
                blob.mime_type, blob.content = 'text/plain', pristine.encode()
                saved_ids[key] = doc.id
        open_as(client, 'marina')
        docs = {d['id']: d for d in client.get('/api/workspace').json()['documents']}
        migrated = docs[saved_ids['transcripcion-acta.txt']]
        kept = docs[saved_ids['transcripcion-curp.txt']]
        assert migrated['name'] == 'acta-de-nacimiento.pdf' and client.get('/api/documents/' + migrated['id'] + '/file').content.startswith(b'%PDF')
        assert kept['text'] == 'Mi edición privada.' and kept['name'] == 'transcripcion-curp.txt'
        open_as(client, 'marina')
        assert {d['id'] for d in client.get('/api/workspace').json()['documents']} == set(docs)


def test_demo_continuation_only_uses_selected_documents(monkeypatch):
    seen = []

    def generate(_system, data, schema):
        seen.append(data)
        return schema(answer='Seguimiento al ejercicio de práctica.', cited_passage_ids=[],
                      limitations=[], out_of_scope=False), {'provider': 'test', 'model': 'test'}

    monkeypatch.setattr(legal, 'generate_json', generate)
    with TestClient(app) as client:
        headers = open_as(client, 'bruno')
        initial = next(t for t in client.get('/api/workspace').json()['consultations'] if 'risk_findings' not in t)
        payload = {'question': 'Resume el intercambio de práctica.', 'case_id': initial['case_id'],
                   'conversation_id': initial['conversation_id'], 'consent': True}
        response = client.post('/api/consultations', headers=headers, json={**payload, 'document_ids': initial['input_document_ids']})
        assert response.status_code == 201 and 'is_demo_script' not in response.json()
        assert len(seen[-1]['conversation_history']) == 2
        assert seen[-1]['conversation_history'][-1]['question'] == initial['question']
        assert client.post('/api/consultations', headers=headers, json=payload).status_code == 201
        assert seen[-1]['conversation_history'] == []


@pytest.mark.parametrize('legacy_copy', [False, True])
def test_two_tabs_create_or_upgrade_one_complete_copy(monkeypatch, legacy_copy):
    with TestClient(app) as client:
        client.get(PREFIX)
        key = client.cookies.get(BROWSER_COOKIE)
        if legacy_copy:
            with monkeypatch.context() as legacy:
                legacy.setattr(practice_routes, 'ensure_practice_history', lambda db, user, profile: False)
                headers = open_as(client, 'ines')
                assert client.post('/api/auth/logout', headers=headers).status_code == 204
        ready = Barrier(2)

        def enter(_):
            with TestClient(app) as tab:
                tab.cookies.set(BROWSER_COOKIE, key)
                ready.wait(timeout=10)
                open_as(tab, 'ines')
                return {q['id'] for q in tab.get('/api/workspace').json()['consultations']}

        with ThreadPoolExecutor(2) as pool:
            first, second = pool.map(enter, range(2))
    assert len(first) == 8 and first == second
    with SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(UserRow)) == 1


def test_existing_copy_keeps_edits_and_deletions_during_upgrade(monkeypatch):
    with TestClient(app) as client:
        with monkeypatch.context() as legacy:
            legacy.setattr(practice_routes, 'ensure_practice_history', lambda db, user, profile: False)
            headers = open_as(client, 'bruno')
        old = client.get('/api/workspace').json()
        first, second = sorted(old['cases'], key=lambda c: c['name'])
        draft = next(d for d in old['drafts'] if d['case_id'] == first['id'])
        doc = next(d for d in old['documents'] if d['case_id'] == second['id'])
        assert client.put('/api/cases/' + first['id'], headers=headers, json={**first, 'name': 'Mi expediente'}).status_code == 200
        assert client.put('/api/drafts/' + draft['id'], headers=headers,
                          json={**draft, 'version': 2, 'text': 'Nota que escribí yo.'}).status_code == 200
        assert client.delete('/api/documents/' + doc['id'], headers=headers).status_code == 204
        open_as(client, 'bruno')
        after = client.get('/api/workspace').json()
        turns = [t for t in after['consultations'] if t.get('risk_findings')]
        assert len(turns) == 2 and {t['case_id'] for t in turns} == {first['id']}
        assert all(t['context']['name'] == 'Mi expediente' for t in turns)
        assert all(d['id'] != doc['id'] for d in after['documents'])
        versions = client.get('/api/drafts/' + draft['id'] + '/versions').json()
        assert len(versions) == 2 and versions[0]['text'] == 'Nota que escribí yo.'
        task, = after['tasks']
        assert client.delete(f"/api/cases/{first['id']}/tasks/{task['id']}?expected_revision=1",
                             headers=headers).status_code == 204
        history = client.get('/api/history').json()
        open_as(client, 'bruno')
        assert client.get('/api/workspace').json()['tasks'] == []
        assert client.get('/api/history').json() == history


def test_history_and_its_marker_rollback_together(monkeypatch):
    from app import practice_profiles
    with TestClient(app) as client:
        with monkeypatch.context() as legacy:
            legacy.setattr(practice_routes, 'ensure_practice_history', lambda db, user, profile: False)
            open_as(client, 'marina')
        with monkeypatch.context() as failure:
            def fail_after_claim(*_):
                raise RuntimeError('Interrupción simulada')
            failure.setattr(practice_profiles, 'add_case_followup', fail_after_claim)
            with pytest.raises(RuntimeError, match='Interrupción simulada'):
                client.post(PREFIX + '/marina')
        with SessionLocal() as db:
            assert db.scalar(select(func.count()).select_from(HistorySeed)) == 0
        open_as(client, 'marina')
        assert len(client.get('/api/workspace').json()['consultations']) == 8
