"""Practice creates real images, while only the external vision call is mocked."""
import io

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import select

from app.main import Artifact, Base, SessionLocal, app, attempts, engine
from app import examples, workflows
from app.ai import AIError
from app.records import DocumentFile, DocumentReviewRow
from test_documents_workflow import account, codes, extracted, profile


@pytest.fixture(autouse=True)
def isolated_data():
    Base.metadata.create_all(engine)
    attempts.clear()
    yield
    Base.metadata.drop_all(engine)


def kit(client, headers):
    response = client.post('/api/examples', json={}, headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


def fake_vision(monkeypatch):
    images = {examples.make_example_image(item['scenario']): item['scenario'] for item in examples.EXAMPLES}
    calls = []
    def scan(image, mime):
        scenario = images[image]
        calls.append(scenario)
        fields = examples.example_fields(scenario)
        fields = {key: value for key, value in fields.items() if key not in {'state', 'phone'}}
        return extracted(**fields, text='Datos sintéticos leídos: ' + fields['full_name']), {
            'provider': 'test-fixture', 'model': 'mock-no-network', 'generated_at': '2026-12-01T00:00:00Z'}
    monkeypatch.setattr(workflows, 'scan_image', scan)
    return calls


def test_read_only_photo_samples_do_not_create_personal_records(monkeypatch):
    calls = fake_vision(monkeypatch)
    with TestClient(app) as client:
        for example in examples.EXAMPLES:
            sample = client.get('/api/examples/photos/' + example['scenario'])
            assert sample.status_code == 200 and sample.headers['content-type'] == 'image/jpeg'
            assert sample.content == examples.make_example_image(example['scenario'])
        assert client.get('/api/examples/photos/otro').status_code == 404
        with SessionLocal() as db:
            assert db.scalar(select(Artifact.id).limit(1)) is None
    assert not calls


def test_examples_require_auth_csrf_and_preserve_real_profile(monkeypatch):
    calls = fake_vision(monkeypatch)
    with TestClient(app) as a, TestClient(app) as b, TestClient(app) as anon:
        ah, bh = account(a), account(b, 'Beto')
        expected_profile = profile(a, ah, full_name='Titular real distinto')
        assert anon.post('/api/examples', json={}).status_code == 401
        assert a.post('/api/examples', json={}).status_code == 403
        assert a.post('/api/examples', json={'reference_profile': {}}, headers=ah).status_code == 422
        created = kit(a, ah)
        assert created['created'] and len(created['documents']) == 3
        assert a.get('/api/profile').json() == expected_profile
        assert created['reference_profile'] == examples.REFERENCE_PROFILE
        assert not calls
        for doc in created['documents']:
            assert doc['scan'] is None and doc['text'] == '' and not doc.get('generation')
            assert doc['review']['status'] == 'needs_review'
            assert a.get(f'/api/documents/{doc["id"]}/reviews').json() == []
            assert b.get(f'/api/documents/{doc["id"]}/file').status_code == 404
            assert b.get(f'/api/documents/{doc["id"]}/reviews').status_code == 404
            raw = a.get(f'/api/documents/{doc["id"]}/file').content
            with Image.open(io.BytesIO(raw)) as photo:
                assert photo.size == (1600, 1000) and photo.format == 'JPEG'
        reused = kit(a, ah)
        assert reused['created'] is False and reused['case_id'] == created['case_id']
        assert {d['id'] for d in reused['documents']} == {d['id'] for d in created['documents']}
        assert kit(b, bh)['case_id'] != created['case_id']


def test_practice_results_independent_and_history_persists_after_compare(monkeypatch):
    calls = fake_vision(monkeypatch)
    with TestClient(app) as client:
        headers = account(client)
        profile(client, headers, full_name='Titular real distinto')
        created = kit(client, headers)
        docs = {d['example']['scenario']: d for d in created['documents']}
        for scenario in ('mismatch', 'expired', 'matching'):
            path = f'/api/documents/{docs[scenario]["id"]}'
            assert client.post(path + '/reanalyze', headers=headers, json={'consent': False}).status_code == 422
            result = client.post(path + '/reanalyze', headers=headers, json={'consent': True})
            assert result.status_code == 200, result.text
            saved = result.json()
            assert saved['generation']['provider'] == 'test-fixture'
            assert not any(code.startswith('CROSS_') for code in codes(saved['review']))
            if scenario == 'matching':
                assert saved['review']['status'] == 'observed'
            elif scenario == 'mismatch':
                assert {'PROFILE_FULL_NAME', 'PROFILE_CURP'} <= codes(saved['review'])
            else:
                assert 'EXPIRED' in codes(saved['review'])
            history = client.get(path + '/reviews').json()
            assert len(history) == 1 and history[0]['action'] == 'reanalyze'
            assert history[0]['generation']['provider'] == 'test-fixture'
            assert history[0]['review'] == saved['review']
            compared = client.post(path + '/check', headers=headers)
            assert compared.status_code == 200
            history = client.get(path + '/reviews').json()
            assert len(history) == 2 and history[0]['action'] == 'compare'
            assert history[0]['generation'] is None  # comparison is local, not another AI call
        assert calls == ['mismatch', 'expired', 'matching']
        profile(client, headers, full_name='Otro titular real')
        workspace = client.get('/api/workspace').json()
        good = next(d for d in workspace['documents'] if d['id'] == docs['matching']['id'])
        assert good['review']['status'] == 'observed'
        exported = client.get('/api/workspace/export').json()
        assert len(exported['document_reviews']) == 6
        assert any(event['action'] == 'document.review.reanalyze' for event in exported['history'])


def test_practice_metadata_survives_edit_and_cannot_be_forged():
    with TestClient(app) as client:
        headers = account(client)
        created = kit(client, headers)
        edited = {**created['case'], 'name': 'Mi práctica', 'status': 'Completado',
                  'example_profile': {'full_name': 'No permitido'}, 'example_kit': 'forged'}
        saved = client.put(f'/api/cases/{created["case_id"]}', json=edited, headers=headers)
        assert saved.status_code == 200, saved.text
        assert saved.json()['example_profile'] == examples.REFERENCE_PROFILE
        assert saved.json()['example_kit'] == examples.KIT_VERSION


def test_failed_scan_and_manual_correction_keep_distinct_history(monkeypatch):
    fake_vision(monkeypatch)
    with TestClient(app) as client:
        headers = account(client)
        created = kit(client, headers)
        doc = next(d for d in created['documents'] if d['example']['scenario'] == 'mismatch')
        path = f'/api/documents/{doc["id"]}'
        original = client.get(path + '/file').content
        scanned = client.post(path + '/reanalyze', headers=headers, json={'consent': True}).json()
        def fail(*args):
            raise AIError('Proveedor temporalmente no disponible.')
        monkeypatch.setattr(workflows, 'scan_image', fail)
        failed = client.post(path + '/reanalyze', headers=headers, json={'consent': True}).json()
        assert failed['scan'] == scanned['scan'] and failed['text'] == scanned['text']
        history = client.get(path + '/reviews').json()
        assert history[0]['scan_error'] and history[0]['generation'] is None
        assert history[1]['fields']['full_name'] == 'Beatriz Torres Pérez'
        corrected = client.patch(path + '/extraction', headers=headers, json={
            'expected_revision': scanned['extraction_revision'], 'text': 'Corrección de práctica',
            'reason': 'Prueba de corrección manual.', 'fields': {'full_name': 'Nombre transcrito manualmente'}})
        assert corrected.status_code == 200, corrected.text
        history = client.get(path + '/reviews').json()
        assert history[0]['action'] == 'correction' and history[0]['generation'] is None
        assert history[0]['fields']['full_name'] == 'Nombre transcrito manualmente'
        assert history[2]['fields']['full_name'] == 'Beatriz Torres Pérez'
        assert client.get(path + '/file').content == original


def test_review_history_is_deleted_with_document_or_case(monkeypatch):
    fake_vision(monkeypatch)
    with TestClient(app) as client:
        headers = account(client)
        created = kit(client, headers)
        for doc in created['documents']:
            client.post(f'/api/documents/{doc["id"]}/reanalyze', headers=headers, json={'consent': True})
        first = created['documents'][0]['id']
        assert client.delete(f'/api/documents/{first}', headers=headers).status_code == 204
        with SessionLocal() as db:
            assert not list(db.scalars(select(DocumentReviewRow).where(DocumentReviewRow.document_id == first)))
            assert db.get(DocumentFile, first) is None
        assert client.delete(f'/api/cases/{created["case_id"]}', headers=headers).status_code == 204
        with SessionLocal() as db:
            assert not list(db.scalars(select(DocumentReviewRow)))
            assert not list(db.scalars(select(DocumentFile)))
        assert client.get('/api/workspace/export').json()['document_reviews'] == []


def test_reopening_practice_excludes_private_uploads_and_restores_only_missing_examples():
    with TestClient(app) as client:
        headers = account(client)
        original = kit(client, headers)
        first, second, third = original['documents']
        private = {key: first[key] for key in ('case_id', 'size', 'created_at')}
        from uuid import uuid4
        private.update(id=str(uuid4()), name='privado.txt', text='Solo para mi expediente')
        assert client.post('/api/documents', json=private, headers=headers).status_code == 201
        assert client.delete(f"/api/documents/{second['id']}", headers=headers).status_code == 204
        restored = kit(client, headers)
        assert restored['created'] is False
        assert restored['case_id'] == original['case_id']
        ids = [doc['id'] for doc in restored['documents']]
        assert ids[0] == first['id'] and ids[2] == third['id']
        assert len(ids) == 3 and private['id'] not in ids and second['id'] not in ids
        assert restored['documents'][1]['example']['scenario'] == 'mismatch'
        assert [doc['id'] for doc in kit(client, headers)['documents']] == ids
