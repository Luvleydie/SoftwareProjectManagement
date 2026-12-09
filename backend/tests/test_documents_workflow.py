"""Document workflows with real image validation and mocked AI only."""
import base64
import io
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import delete, select

from app.ai import AIError
from app.document_review import compare_document
from app.main import Artifact, Base, SessionLocal, SessionRow, app, attempts, engine
from app import workflows
from app.records import DocumentFile


@pytest.fixture(autouse=True)
def isolated_data():
    Base.metadata.create_all(engine)
    attempts.clear()
    yield
    Base.metadata.drop_all(engine)


def account(client, name='Ana'):
    result = client.post('/api/auth/register', json={
        'name': name, 'email': f'{name.lower()}@example.com', 'password': 'UnaClaveDePrueba123!',
    })
    assert result.status_code == 201, result.text
    return {'X-CSRF-Token': result.json()['csrf']}


def create_case(client, headers, procedure='curp-correccion'):
    case = {'id': str(uuid4()), 'name': 'Mi trámite', 'country': 'México',
            'region': 'Durango', 'locality': 'Durango', 'date': '2026-11-22',
            'matter': 'Identidad', 'context': '', 'status': 'En preparación', 'procedure_id': procedure}
    result = client.put(f'/api/cases/{case["id"]}', headers=headers, json=case)
    assert result.status_code == 200, result.text
    return case


def profile(client, headers, **changes):
    value = {'full_name': 'Ana López García', 'curp': 'LOGA900101MDFPRN09',
             'birth_date': '1990-01-01', 'address': 'Calle Uno 23', 'state': 'Durango', 'phone': '', **changes}
    response = client.put('/api/profile', headers=headers, json=value)
    assert response.status_code == 200, response.text
    return value


def image_data():
    data = io.BytesIO()
    exif = Image.Exif()
    exif[270] = 'This metadata must be stripped'
    Image.new('RGB', (80, 60), color='white').save(data, format='PNG', exif=exif)
    return 'data:image/png;base64,' + base64.b64encode(data.getvalue()).decode('ascii')


def extracted(kind='identification', **changes):
    return {'readable': True, 'document_kind': kind, 'full_name': 'Ana López García',
            'curp': 'LOGA900101MDFPRN09', 'birth_date': '1990-01-01',
            'address': 'Calle Uno 23', 'expiry_date': '2099-12-31', 'confidence': .95,
            'warnings': [], 'summary': 'Documento legible.', 'text': 'Titular: Ana López García.', **changes}


def use_scan(monkeypatch, kind='identification', **changes):
    monkeypatch.setattr(workflows, 'scan_image', lambda *_args: (
        extracted(kind, **changes), {'provider': 'test', 'model': 'test', 'generated_at': '2026-11-22T00:00:00Z'}))


def upload(client, headers, case, kind='identification', **changes):
    return client.post('/api/documents/scan', headers=headers, json={
        'case_id': case['id'], 'name': 'foto.png', 'kind': kind,
        'image_data': image_data(), 'consent': True, **changes,
    })


def codes(review):
    return {item['code'] for item in review['issues']}


def test_attaching_photo_to_requirement_and_setting_it_aside_preserves_the_file(monkeypatch):
    with TestClient(app) as client, TestClient(app) as other:
        headers = account(client)
        case = create_case(client, headers, 'queja-profeco')
        other_case = create_case(client, headers, 'curp-correccion')
        other_headers = account(other, 'Sol')
        use_scan(monkeypatch, kind='other')
        assert upload(client, headers, case, kind='other', requirement_id='desconocido').status_code == 422
        response = upload(client, headers, case, kind='other', requirement_id='solicitud')
        assert response.status_code == 201, response.text
        doc = response.json()
        assert doc['requirement_id'] == 'solicitud'
        base = f"/api/cases/{case['id']}"
        path = f"{base}/documents/{doc['id']}/inclusion"
        assert other.put(path, headers=other_headers, json={'included': False}).status_code == 404
        assert client.put(path.replace(case['id'], other_case['id']), headers=headers, json={'included': False}).status_code == 404
        original = client.get(f"/api/documents/{doc['id']}/file").content
        for included in [False, False, True]:
            assert client.put(path, headers=headers, json={'included': included}).json() == {'included': included}
            requirements = client.get(base + '/checklist').json()['items']
            form = next(i for i in requirements if i['id'] == 'solicitud')
            assert (doc['id'] in form['document_ids']) == included
            assert client.get(f"/api/documents/{doc['id']}/file").content == original
        changes = [e for e in client.get('/api/history').json() if e['action'] == 'documents.inclusion']
        assert len(changes) == 2


def test_pdf_preview_paginates_the_original_only_for_its_owner():
    import pymupdf

    with pymupdf.open() as pdf:
        pdf.new_page(width=400, height=600).insert_text((30, 50), 'Primera pagina del expediente')
        pdf.new_page(width=600, height=400).insert_text((30, 50), 'Segunda pagina del expediente')
        content = pdf.tobytes()
    with TestClient(app) as owner, TestClient(app) as other:
        headers = account(owner)
        case = create_case(owner, headers)
        result = owner.post(f"/api/cases/{case['id']}/documents/upload", params={'name': 'dos-paginas.pdf'},
                            content=content, headers={**headers, 'Content-Type': 'application/pdf'})
        assert result.status_code == 201, result.text
        resource = '/api/documents/' + result.json()['id']
        preview = resource + '/preview'
        assert other.get(preview).status_code == 401
        account(other, 'Otra')
        assert other.get(preview).status_code == 404
        for page, shape in [(1, (800, 1200)), (2, (1200, 800))]:
            response = owner.get(preview, params={'page': page})
            assert response.status_code == 200
            assert response.headers['x-page-count'] == '2'
            assert response.headers['content-type'] == 'image/png'
            assert response.headers['cache-control'] == 'no-store'
            with Image.open(io.BytesIO(response.content)) as thumbnail:
                assert thumbnail.size == shape
        assert owner.get(preview, params={'page': 3}).status_code == 404
        assert owner.get(preview, params={'page': 0}).status_code == 422
        assert owner.get(resource + '/file').content == content


def test_private_vault_sanitizes_files_and_separates_accounts(monkeypatch):
    use_scan(monkeypatch)
    with TestClient(app) as a, TestClient(app) as b:
        ah, bh = account(a), account(b, 'Beto')
        profile(a, ah)
        case = create_case(a, ah)
        response = upload(a, ah, case)
        assert response.status_code == 201, response.text
        document = response.json()
        assert document['review']['status'] == 'observed'
        file_url = f'/api/documents/{document["id"]}/file'
        response = a.get(file_url)
        assert response.status_code == 200
        assert response.headers['content-type'] == 'image/jpeg'
        assert response.headers['cache-control'] == 'no-store'
        with Image.open(io.BytesIO(response.content)) as saved:
            assert not saved.getexif()
        assert b.get(file_url).status_code == 404
        assert b.get(f'/api/cases/{case["id"]}/checklist').status_code == 404
        assert b.post(f'/api/documents/{document["id"]}/check', headers=bh).status_code == 404
        assert b.post(f'/api/documents/{document["id"]}/reanalyze', headers=bh, json={'consent': True}).status_code == 404
        assert b.get('/api/profile').json()['full_name'] == ''
        assert b.get('/api/workspace').json()['documents'] == []
        assert b.get('/api/history').json() == []
        assert {entry['action'] for entry in a.get('/api/history').json()} == {
            'cases.created', 'profile.updated', 'documents.created', 'document.review.scan'}
        workspace = a.get('/api/workspace').json()
        assert workspace['documents'][0]['scan']['full_name'] == 'Ana López García'
        assert 'image_data' not in workspace['documents'][0]
        export = a.get('/api/workspace/export').json()
        assert export['profile']['full_name'] == 'Ana López García'
        assert export['history'] == a.get('/api/history').json()
        assert len(export['document_reviews']) == 1


def test_consent_csrf_and_valid_image_are_required(monkeypatch):
    monkeypatch.setattr(workflows, 'scan_image', lambda *_args: pytest.fail('Invalid requests must not invoke AI'))
    with TestClient(app) as client:
        headers = account(client)
        case = create_case(client, headers)
        assert upload(client, {}, case).status_code == 403
        assert upload(client, headers, case, consent=False).status_code == 422
        assert upload(client, headers, case, image_data='data:image/png;base64,bm90LWEtcGljdHVyZQ==').status_code == 415
        assert upload(client, headers, case, image_data=image_data().replace('image/png', 'image/jpeg')).status_code == 415
        assert upload(client, headers, case, name='../secret.png').status_code == 422
        assert upload(client, headers, case, image_data='data:image/svg+xml;base64,PHN2Zz4=').status_code == 415
        assert client.get('/api/workspace').json()['documents'] == []
        with SessionLocal() as db:
            assert db.scalar(select(DocumentFile)) is None


@pytest.mark.parametrize('changes,expected', [
    ({'full_name': 'Beatriz Pérez'}, 'PROFILE_FULL_NAME'),
    ({'curp': 'XXXX'}, 'CURP_FORMAT'),
    ({'birth_date': '1989-01-01'}, 'PROFILE_BIRTH_DATE'),
    ({'expiry_date': '2000-01-01'}, 'EXPIRED'),
    ({'expiry_date': 'desconocida'}, 'INVALID_DATE'),
    ({'confidence': .3}, 'LOW_READABILITY'),
    ({'readable': False}, 'LOW_READABILITY'),
    ({'document_kind': 'receipt'}, 'KIND_MISMATCH'),
    ({'warnings': ['Falta reverso']}, 'SCAN_WARNING_0'),
])
def test_review_flags_uncertain_or_inconsistent_data(changes, expected):
    document = {'id': '1', 'kind': 'identification', 'scan': extracted(**changes)}
    value = compare_document(document, {'full_name': 'Ana López García', 'birth_date': '1990-01-01'})
    assert expected in codes(value)
    assert value['status'] == 'needs_review'
    assert 'PRELIMINARY' in codes(value)


def test_name_accents_and_whitespace_do_not_create_false_mismatch():
    document = {'id': '1', 'kind': 'identification', 'scan': extracted(full_name='ANA   LOPEZ GARCIA')}
    assert compare_document(document, {'full_name': 'Ana López García'})['status'] == 'observed'
    other = {'id': '2', 'kind': 'birth_certificate', 'scan': extracted('birth_certificate', full_name='Otra Persona')}
    assert 'CROSS_FULL_NAME' in codes(compare_document(document, {'full_name': 'Ana López García'}, [other]))


def test_provider_failure_keeps_photo_and_retry_can_finish(monkeypatch):
    def unavailable(*_args):
        raise AIError('Cuota no disponible.')
    monkeypatch.setattr(workflows, 'scan_image', unavailable)
    with TestClient(app) as client:
        headers = account(client)
        profile(client, headers)
        case = create_case(client, headers)
        response = upload(client, headers, case)
        assert response.status_code == 201, response.text
        document = response.json()
        assert document['scan'] is None
        assert document['scan_error'] == 'Cuota no disponible.'
        assert 'PENDING_SCAN' in codes(document['review'])
        assert client.get(f'/api/documents/{document["id"]}/file').status_code == 200
        use_scan(monkeypatch)
        url = f'/api/documents/{document["id"]}/reanalyze'
        assert client.post(url, headers=headers, json={'consent': False}).status_code == 422
        response = client.post(url, headers=headers, json={'consent': True})
        assert response.status_code == 200, response.text
        assert response.json()['scan_error'] is None
        assert response.json()['review']['status'] == 'observed'
        assert len(client.get('/api/workspace').json()['documents']) == 1


def test_failed_retry_retains_extraction_and_warning_survives_recheck(monkeypatch):
    use_scan(monkeypatch)
    with TestClient(app) as client:
        headers = account(client)
        profile(client, headers)
        case = create_case(client, headers)
        document = upload(client, headers, case).json()
        def unavailable(*_args):
            raise AIError('Tiempo agotado.')
        monkeypatch.setattr(workflows, 'scan_image', unavailable)
        response = client.post(f'/api/documents/{document["id"]}/reanalyze', headers=headers, json={'consent': True})
        assert response.status_code == 200
        assert response.json()['scan'] == document['scan']
        assert response.json()['text'] == document['text']
        response = client.post(f'/api/documents/{document["id"]}/check', headers=headers)
        assert 'RETRY_FAILED' in codes(response.json()['review'])
        profile(client, headers)
        saved = client.get('/api/workspace').json()['documents'][0]
        assert 'RETRY_FAILED' in codes(saved['review'])


def test_checklist_tracks_missing_required_and_ignores_absent_optional(monkeypatch):
    with TestClient(app) as client:
        headers = account(client)
        profile(client, headers)
        case = create_case(client, headers)
        url = f'/api/cases/{case["id"]}/checklist'
        assert client.get(url).json()['missing_required'] == 2
        for kind in ('birth_certificate', 'identification'):
            use_scan(monkeypatch, kind)
            assert upload(client, headers, case, kind).status_code == 201
        checklist = client.get(url).json()
        assert checklist['missing_required'] == 0
        assert checklist['needs_review'] == 0
        assert checklist['ready'] is True
        assert next(i for i in checklist['items'] if i['id'] == 'curp')['status'] == 'missing'
        profile(client, headers, full_name='Otra Persona')
        assert client.get(url).json()['ready'] is False
        assert client.get(url).json()['needs_review'] == 2
        assert all(d['review']['status'] == 'needs_review' for d in client.get('/api/workspace').json()['documents'])


def test_other_document_requires_manual_review():
    document = {'id': '1', 'kind': 'other', 'scan': extracted('other')}
    result = compare_document(document, {})
    assert result['status'] == 'needs_review'
    assert 'MANUAL_REVIEW' in codes(result)


def test_successful_new_extraction_invalidates_old_answers(monkeypatch):
    use_scan(monkeypatch)
    with TestClient(app) as client:
        headers = account(client)
        profile(client, headers)
        case = create_case(client, headers)
        document = upload(client, headers, case).json()
        response = client.post('/api/consultations', headers=headers, json={
            'case_id': case['id'], 'document_ids': [document['id']], 'question': 'Titular', 'mode': 'document'})
        assert response.status_code == 201, response.text
        use_scan(monkeypatch, text='Transcripción corregida.')
        result = client.post(f'/api/documents/{document["id"]}/reanalyze', headers=headers, json={'consent': True})
        assert result.status_code == 200, result.text
        assert client.get('/api/workspace').json()['consultations'] == []


def test_new_document_rechecks_existing_peer_review(monkeypatch):
    with TestClient(app) as client:
        headers = account(client)
        profile(client, headers)
        case = create_case(client, headers)
        use_scan(monkeypatch)
        first = upload(client, headers, case).json()
        assert first['review']['status'] == 'observed'
        use_scan(monkeypatch, 'birth_certificate', full_name='Otra Persona')
        second = upload(client, headers, case, 'birth_certificate')
        assert second.status_code == 201
        stored = client.get('/api/workspace').json()['documents']
        assert all('CROSS_FULL_NAME' in codes(d['review']) for d in stored)
        assert client.delete(f'/api/documents/{second.json()["id"]}', headers=headers).status_code == 204
        remaining = client.get('/api/workspace').json()['documents']
        assert remaining[0]['review']['status'] == 'observed'


@pytest.mark.parametrize('change,status', [('session', 401), ('case', 409)])
def test_revocation_or_deletion_during_scan_prevents_publication(monkeypatch, change, status):
    with TestClient(app) as client:
        headers = account(client)
        case = create_case(client, headers)
        def interrupted_scan(*_args):
            with SessionLocal() as db:
                db.execute(delete(SessionRow) if change == 'session' else delete(Artifact).where(Artifact.id == case['id']))
                db.commit()
            return extracted(), {'provider': 'test', 'model': 'test'}
        monkeypatch.setattr(workflows, 'scan_image', interrupted_scan)
        assert upload(client, headers, case).status_code == status
        with SessionLocal() as db:
            assert db.scalar(select(DocumentFile)) is None
            assert db.scalar(select(Artifact).where(Artifact.kind == 'documents')) is None


def test_delete_document_and_case_remove_private_image_bytes(monkeypatch):
    use_scan(monkeypatch)
    with TestClient(app) as client:
        headers = account(client)
        case = create_case(client, headers)
        first = upload(client, headers, case).json()
        second = upload(client, headers, case).json()
        assert client.delete(f'/api/documents/{first["id"]}', headers=headers).status_code == 204
        assert client.get(f'/api/documents/{first["id"]}/file').status_code == 404
        with SessionLocal() as db:
            assert db.get(DocumentFile, first['id']) is None
            assert db.get(DocumentFile, second['id']) is not None
        assert client.delete(f'/api/cases/{case["id"]}', headers=headers).status_code == 204
        with SessionLocal() as db:
            assert db.scalar(select(DocumentFile)) is None


def test_oversized_stream_is_rejected_even_without_content_length():
    with TestClient(app) as client:
        body = (b'x' * (1024 * 1024) for _ in range(3))
        assert client.post('/api/auth/register', content=body).status_code == 413


@pytest.mark.parametrize('operation', ['reanalyze', 'consult'])
def test_changed_extraction_during_generation_cannot_publish_stale_result(monkeypatch, operation):
    from app import main
    use_scan(monkeypatch)
    with TestClient(app) as client:
        headers = account(client)
        case = create_case(client, headers)
        document = upload(client, headers, case).json()
        def change_document():
            with SessionLocal() as db:
                row = db.get(Artifact, document['id'])
                row.data = {**row.data, 'text': 'Otro análisis ya guardado.'}
                db.commit()
        if operation == 'reanalyze':
            def concurrent_scan(*_args):
                change_document()
                return extracted(text='Resultado ahora obsoleto.'), {'provider': 'test', 'model': 'test'}
            monkeypatch.setattr(workflows, 'scan_image', concurrent_scan)
            result = client.post(f'/api/documents/{document["id"]}/reanalyze', headers=headers, json={'consent': True})
        else:
            def concurrent_answer(*_args, **_kwargs):
                change_document()
                return {'id': str(uuid4()), 'answer': 'Resultado ahora obsoleto.'}
            monkeypatch.setattr(main, 'prepare_answer', concurrent_answer)
            result = client.post('/api/consultations', headers=headers, json={
                'case_id': case['id'], 'document_ids': [document['id']], 'question': 'Titular', 'mode': 'ai', 'consent': True})
        assert result.status_code == 409, result.text
        workspace = client.get('/api/workspace').json()
        assert workspace['documents'][0]['text'] == 'Otro análisis ya guardado.'
        assert workspace['consultations'] == []


@pytest.mark.parametrize('kind', ['consultations', 'drafts'])
def test_changed_case_context_during_generation_requires_a_new_request(monkeypatch, kind):
    from app import main
    with TestClient(app) as client:
        headers = account(client)
        case = create_case(client, headers)

        def edit_case_during_generation(*args, **kwargs):
            updated = client.put(f'/api/cases/{case["id"]}', headers=headers,
                                 json={**case, 'context': 'El proveedor ya devolvió el anticipo.'})
            assert updated.status_code == 200
            generated = {'id': str(uuid4()), 'case_id': case['id']}
            if kind == 'drafts':
                return {**generated, 'text': 'Solicitar la devolución.', 'version': 1}
            return {**generated, 'answer': 'Solicita la devolución.'}

        if kind == 'drafts':
            monkeypatch.setattr(main, 'prepare_draft', edit_case_during_generation)
            result = client.post('/api/drafts/generate', headers=headers,
                                 json={'case_id': case['id'], 'kind': 'Solicitud', 'consent': True})
        else:
            monkeypatch.setattr(main, 'prepare_answer', edit_case_during_generation)
            result = client.post('/api/consultations', headers=headers,
                                 json={'case_id': case['id'], 'question': '¿Cómo reclamo el anticipo?', 'consent': True})

        assert result.status_code == 409, result.text
        workspace = client.get('/api/workspace').json()
        assert workspace[kind] == []
        assert workspace['cases'][0]['context'] == 'El proveedor ya devolvió el anticipo.'
