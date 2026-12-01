"""Regression coverage for private task and extraction mutation boundaries."""
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app import workflows, vector_search as vectors
from app.ai import AIError
from app.main import Artifact, Base, SessionLocal, app, attempts, engine
from app.vector_models import VectorDocument
from test_documents_workflow import account, create_case, use_scan, upload, profile, codes
from test_vector_search import document, owner, fake_embeddings


@pytest.fixture(autouse=True)
def isolated_data():
    Base.metadata.create_all(engine)
    attempts.clear()
    yield
    Base.metadata.drop_all(engine)


def test_tasks_private_conflict_export_and_cascade():
    with TestClient(app) as a, TestClient(app) as b:
        ah, bh = account(a), account(b, 'Beto')
        case = create_case(a, ah)
        path = f'/api/cases/{case["id"]}/tasks'
        body = {'title': 'Reunir documentos', 'due_date': '2026-12-03', 'notes': 'Fecha personal'}
        assert b.get(path).status_code == 404
        assert b.post(path, headers=bh, json=body).status_code == 404
        assert a.post(path, json=body).status_code == 403
        created = a.post(path, headers=ah, json=body)
        assert created.status_code == 201, created.text
        task = created.json()
        patch = {**body, 'completed': True, 'expected_revision': 1}
        item = f'{path}/{task["id"]}'
        assert a.patch(item, json=patch).status_code == 403
        assert b.patch(item, headers=bh, json=patch).status_code == 404
        assert a.patch(item, headers=ah, json=patch).json()['completed_at']
        assert a.patch(item, headers=ah, json=patch).status_code == 409
        assert a.delete(item + '?expected_revision=1', headers=ah).status_code == 409
        patch.update(expected_revision=2, completed=False)
        reopened = a.patch(item, headers=ah, json=patch).json()
        assert reopened['completed_at'] is None and reopened['revision'] == 3
        assert a.get('/api/workspace/export').json()['tasks'] == [reopened]
        assert b.get('/api/workspace').json()['tasks'] == []
        assert a.delete(f'/api/cases/{case["id"]}', headers=ah).status_code == 204
        assert a.get(path).status_code == 404
        assert not a.get('/api/workspace').json()['tasks']
        with SessionLocal() as db:
            assert db.get(Artifact, task['id']) is None


@pytest.mark.parametrize('body', [{'title': '  '}, {'title': 'Pendiente', 'due_date': '2026-02-30'}, {'title': 'Pendiente', 'due_date': '20261203'}, {'title': 'Pendiente', 'completed': True}])
def test_task_rejects_invalid_values(body):
    with TestClient(app) as client:
        headers = account(client)
        case = create_case(client, headers)
        assert client.post(f'/api/cases/{case["id"]}/tasks', headers=headers, json=body).status_code == 422


def test_correction_preserves_original_invalidates_evidence_and_enforces_revision(monkeypatch):
    monkeypatch.setenv('JURIDIA_EMBED_PROVIDER', 'gemini')
    monkeypatch.setenv('GEMINI_API_KEY', 'test-only-key')
    monkeypatch.setenv('JURIDIA_EMBED_DIMENSIONS', '3')
    fake_embeddings(monkeypatch)
    with TestClient(app) as a, TestClient(app) as b:
        ah, bh = account(a), account(b, 'Beto')
        case = create_case(a, ah)
        doc = document(a, ah, case, 'Referencia original AB12.')
        uid = owner(doc)
        vectors.index_documents(uid, case['id'], [doc], consent=True)
        with SessionLocal() as db:
            db.add(Artifact(id=str(uuid4()), case_id=case['id'], owner_id=uid, kind='consultations', data={'input_document_ids': [doc['id']]}))
            db.commit()
        path = f'/api/documents/{doc["id"]}/extraction'
        body = {'text': 'Referencia corregida AB13.', 'reason': 'El último número estaba mal leído.', 'expected_revision': 0}
        assert a.patch(path, json=body).status_code == 403
        assert b.patch(path, headers=bh, json=body).status_code == 404
        assert a.patch(path, headers=ah, json={**body, 'fields': {'full_name': 'Ana'}}).status_code == 422
        result = a.patch(path, headers=ah, json=body)
        assert result.status_code == 200, result.text
        saved = result.json()
        assert saved['original_extraction']['text'] == doc['text']
        assert saved['extraction_revision'] == 1
        assert a.get(f'/api/documents/{doc["id"]}/file').text == doc['text']
        assert a.patch(path, headers=ah, json=body).status_code == 409
        assert not a.get('/api/workspace').json()['consultations']
        with SessionLocal() as db:
            assert not list(db.scalars(select(VectorDocument).where(VectorDocument.document_id == doc['id'])))
        again = a.patch(path, headers=ah, json={**body, 'text': 'Referencia AB14.', 'expected_revision': 1}).json()
        assert again['original_extraction']['text'] == doc['text']
        assert a.get(f'/api/documents/{doc["id"]}/file').text == doc['text']
        assert a.get('/api/history').json()[0]['action'] == 'document.corrected'


def test_photo_correction_never_improves_scan_confidence_and_failed_retry_keeps_it(monkeypatch):
    use_scan(monkeypatch, full_name='Nombre incorrecto', confidence=.4)
    with TestClient(app) as client:
        headers = account(client)
        case = create_case(client, headers)
        profile(client, headers)
        doc = upload(client, headers, case).json()
        original = client.get(f'/api/documents/{doc["id"]}/file').content
        path = f'/api/documents/{doc["id"]}/extraction'
        body = {'text': 'Ana López García', 'reason': 'Corregí el nombre leído.', 'fields': {'full_name': 'Ana López García'}}
        assert client.patch(path, headers=headers, json={**body, 'fields': {'confidence': 1}}).status_code == 422
        assert client.patch(path, headers=headers, json={**body, 'fields': {'curp': 'invalida'}}).status_code == 422
        corrected = client.patch(path, headers=headers, json=body).json()
        assert corrected['scan']['confidence'] == .4
        assert corrected['scan']['readable'] is True
        assert 'PROFILE_FULL_NAME' not in codes(corrected['review'])
        assert {'LOW_READABILITY', 'MANUAL_CORRECTION'} <= codes(corrected['review'])
        assert corrected['scan']['curp'] == doc['scan']['curp']
        assert client.get(f'/api/documents/{doc["id"]}/file').content == original
        def failure(*args):
            raise AIError('Proveedor temporalmente no disponible.')
        monkeypatch.setattr(workflows, 'scan_image', failure)
        failed = client.post(f'/api/documents/{doc["id"]}/reanalyze', headers=headers, json={'consent': True}).json()
        assert failed['text'] == corrected['text'] and failed['correction'] == corrected['correction']
        use_scan(monkeypatch)
        reread = client.post(f'/api/documents/{doc["id"]}/reanalyze', headers=headers, json={'consent': True}).json()
        assert reread['extraction_revision'] == 2 and 'correction' not in reread
        assert reread['original_extraction'] == corrected['original_extraction']
