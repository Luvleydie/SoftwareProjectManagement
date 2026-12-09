from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app import legal
from app.main import Base, SessionLocal, UserRow, app, attempts, engine
from app.practice_routes import BROWSER_COOKIE, PREFIX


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
            assert len(data['cases']) == len(data['drafts']) == len(data['draft_versions']) == 2
            assert len(data['documents']) == len(data['consultations']) == 4
            assert len({m['conversation_id'] for m in data['consultations']}) == 2
            assert {c['id'] for c in data['cases']} == {e['case_id'] for e in client.get('/api/history').json()}
            for doc in data['documents']:
                assert client.get(f"/api/documents/{doc['id']}/file").content == doc['text'].encode()
                assert doc['size'] == len(doc['text'].encode())
            for turn in data['consultations']:
                assert turn['is_demo_script'] and 'generation' not in turn
                for c in turn['citations']:
                    source = next(d for d in data['documents'] if d['id'] == c['document_id'])
                    assert source['case_id'] == turn['case_id'] and c['passage'] in source['text']
            draft = data['drafts'][0]
            edited = {**draft, 'version': 2, 'text': 'Cambios de ensayo de ' + profile['name']}
            assert client.put('/api/drafts/' + draft['id'], json=edited, headers=headers).status_code == 200
            assert client.post('/api/auth/logout', headers=headers).status_code == 204
            headers = open_as(client, profile['id'])
            versions = client.get(f"/api/drafts/{draft['id']}/versions").json()
            assert versions[0]['text'] == edited['text'] and len(versions) == 2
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


def test_demo_continuation_only_uses_selected_documents(monkeypatch):
    seen = []

    def generate(_system, data, schema):
        seen.append(data)
        return schema(answer='Seguimiento al ejercicio de práctica.', cited_passage_ids=[],
                      limitations=[], out_of_scope=False), {'provider': 'test', 'model': 'test'}

    monkeypatch.setattr(legal, 'generate_json', generate)
    with TestClient(app) as client:
        headers = open_as(client, 'bruno')
        initial = client.get('/api/workspace').json()['consultations'][0]
        payload = {'question': 'Resume el intercambio de práctica.', 'case_id': initial['case_id'],
                   'conversation_id': initial['conversation_id'], 'consent': True}
        response = client.post('/api/consultations', headers=headers, json={**payload, 'document_ids': initial['input_document_ids']})
        assert response.status_code == 201 and 'is_demo_script' not in response.json()
        assert len(seen[-1]['conversation_history']) == 2
        assert seen[-1]['conversation_history'][-1]['question'] == initial['question']
        assert client.post('/api/consultations', headers=headers, json=payload).status_code == 201
        assert seen[-1]['conversation_history'] == []


def test_two_tabs_create_one_complete_copy():
    with TestClient(app) as client:
        client.get(PREFIX)
        key = client.cookies.get(BROWSER_COOKIE)
        ready = Barrier(2)

        def enter(_):
            with TestClient(app) as tab:
                tab.cookies.set(BROWSER_COOKIE, key)
                ready.wait(timeout=10)
                open_as(tab, 'ines')
                return {d['id'] for d in tab.get('/api/workspace').json()['documents']}

        with ThreadPoolExecutor(2) as pool:
            first, second = pool.map(enter, range(2))
    assert len(first) == 4 and first == second
    with SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(UserRow)) == 1
