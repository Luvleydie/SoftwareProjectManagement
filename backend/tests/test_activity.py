"""Private navigation, pagination and pre-link activity compatibility."""
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.main import Artifact, SessionLocal, UserRow, app
from app.records import ActivityRow, ActivityResource
from test_api import account, create_case, create_document, reset_database  # noqa: F401


def test_activity_links_filters_pagination_and_erasure():
    with TestClient(app) as a, TestClient(app) as b:
        headers = account(a)
        account(b, 'Beto')
        case = create_case(a, headers)
        doc = create_document(a, headers, case)
        url = '/api/history'
        checklist = f'/api/cases/{case["id"]}/tasks'
        task = a.post(checklist, json={'title': 'Revisar escrito'}, headers=headers).json()
        draft = a.post('/api/drafts/generate', headers=headers,
                       json={'mode': 'template', 'case_id': case['id'], 'kind': 'Aclaración'}).json()
        assert a.put(f'/api/drafts/{draft["id"]}', headers=headers, json={**draft, 'version': 2}).status_code == 200
        assert a.post('/api/documents/' + doc['id'] + '/check', headers=headers).status_code == 200
        notes = a.get(url, params={'category': 'document', 'case_id': case['id']}).json()
        assert {item['target']['id'] for item in notes} == {doc['id']}
        assert all(item['target']['type'] == 'document' for item in notes)
        assert {item['action'] for item in notes} == {'documents.created', 'document.review.compare', 'documents.updated'}
        versions = a.get(url, params={'category': 'draft'}).json()
        assert [item['action'] for item in versions] == ['drafts.updated', 'drafts.created']
        assert all(item['target'] == {'type': 'draft', 'id': draft['id']} for item in versions)
        assert a.get(url, params={'category': 'task'}).json()[0]['target'] == {'type': 'tasks', 'id': case['id']}
        assert a.get(url, params={'category': 'case'}).json()[0]['target'] == {'type': 'case', 'id': case['id']}
        first_page = a.get(url, params={'limit': 2}).json()
        seen = a.get(url).json()
        create_document(a, headers, case)
        rest = a.get(url, params={'before': first_page[-1]['id']}).json()
        assert first_page + rest == seen
        assert b.get(url, params={'case_id': case['id']}).json() == []
        assert b.get(url, params={'before': first_page[-1]['id']}).status_code == 422
        assert a.get(url, params={'category': 'inventada'}).status_code == 422
        assert a.delete(f'/api/drafts/{draft["id"]}', headers=headers).status_code == 204
        assert all(item['target'] is None and item['unavailable'] for item in a.get(url, params={'category': 'draft'}).json())
        assert a.delete(checklist + '/' + task['id'], headers=headers, params={'expected_revision': 1}).status_code == 204
        assert all(item['target'] is None for item in a.get(url, params={'category': 'task'}).json())
        assert a.delete('/api/cases/' + case['id'], headers=headers).status_code == 204
        generic, = a.get(url).json()
        assert (generic['action'], generic['target'], generic['case_id']) == ('cases.deleted', None, None)
        assert a.get('/api/workspace/export').json()['history'] == [generic]


def test_legacy_exact_match_resolves_and_tied_times_page_without_duplicates():
    with TestClient(app) as client:
        headers = account(client)
        case = create_case(client, headers)
        stamp = '2024-01-01T12:00:00+00:00'
        thread, turn = str(uuid4()), str(uuid4())
        with SessionLocal.begin() as db:
            user = db.scalar(select(UserRow))
            db.add(Artifact(id=turn, owner_id=user.id, case_id=case['id'], kind='consultations',
                            data={'id': turn, 'conversation_id': thread, 'created_at': stamp}))
            for action, description in [('consultations.created', 'Revisión de riesgos guardada.'),
                                        ('documents.updated', 'Documento actualizado.')]:
                db.add(ActivityRow(id=str(uuid4()), owner_id=user.id, case_id=case['id'], action=action,
                                   description=description, created_at=stamp))
        risk, = client.get('/api/history?category=risk').json()
        assert risk['target'] == {'type': 'conversation', 'id': thread}
        legacy_doc, = client.get('/api/history?category=document').json()
        assert legacy_doc['target'] == {'type': 'case', 'id': case['id']}
        assert not legacy_doc.get('unavailable')
        earlier, later = sorted([risk, legacy_doc], key=lambda item: item['id'])
        assert client.get('/api/history', params={'before': later['id']}).json() == [earlier]
        with SessionLocal.begin() as db:
            assert db.get(ActivityResource, risk['id']) is None
