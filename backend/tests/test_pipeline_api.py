import io
from uuid import uuid4
import zipfile

import fitz
import pytest
from docx import Document
from fastapi.testclient import TestClient
from sqlalchemy import select

from app import main
from app.pipeline_models import IngestedDocument
from app.records import DocumentFile
from test_api import account, create_case


@pytest.fixture(autouse=True)
def reset_database():
    main.Base.metadata.create_all(main.engine)
    main.attempts.clear()
    yield
    main.Base.metadata.drop_all(main.engine)


def sample(extension):
    if extension == 'pdf':
        with fitz.open() as doc:
            doc.new_page().insert_text((72, 72), 'Contrato sintetico: cancelacion sin penalizacion.')
            return doc.tobytes()
    buffer = io.BytesIO()
    doc = Document()
    doc.add_paragraph('Contrato sintético: cancelación sin penalización.')
    doc.save(buffer)
    return buffer.getvalue()


@pytest.mark.parametrize('extension,mime', [('pdf', 'application/pdf'), ('docx', 'application/vnd.openxmlformats-officedocument.wordprocessingml.document')])
def test_import_is_private_usable_in_chat_and_deleted_with_case(extension, mime):
    with TestClient(main.app) as a, TestClient(main.app) as b:
        ah = account(a, 'Ana'); bh = account(b, 'Beto')
        case = create_case(a, ah)
        data = sample(extension)
        url = f'/api/pipeline/ingest?case_id={case["id"]}'
        files = {'file': (f'contrato.{extension}', data, mime)}
        assert a.post(url, files=files).status_code == 403
        assert b.post(url, files=files, headers=bh).status_code == 404
        response = a.post(url, files=files, headers=ah)
        assert response.status_code == 201, response.text
        value = response.json()
        identifier = value['document_id']
        assert value['workspace_document']['id'] == identifier
        assert 'Contrato' in value['workspace_document']['text']
        assert a.get('/api/workspace').json()['documents'][0]['id'] == identifier
        download = a.get(f'/api/documents/{identifier}/file')
        assert download.content == data
        assert 'attachment;' in download.headers['content-disposition']
        assert download.headers['content-type'].startswith(mime)
        assert a.post(f'/api/documents/{identifier}/reanalyze', headers=ah, json={'consent': True}).status_code == 404
        for path in [f'/api/documents/{identifier}/file', f'/api/pipeline/documents/{identifier}', f'/api/pipeline/documents/{identifier}/chunks']:
            assert b.get(path).status_code == 404
        assert b.get('/api/pipeline/documents').json() == []
        assert a.post(url, files=files, headers=ah).status_code == 409
        answer = a.post('/api/consultations', headers=ah, json={'case_id': case['id'], 'question': 'Contrato cancelación', 'document_ids': [identifier], 'mode': 'document'})
        assert answer.status_code == 201, answer.text
        assert a.delete(f'/api/cases/{case["id"]}', headers=ah).status_code == 204
        assert a.get(f'/api/pipeline/documents/{identifier}').status_code == 404
        with main.SessionLocal() as db:
            assert db.get(DocumentFile, identifier) is None
            assert db.get(IngestedDocument, identifier) is None


def test_pipeline_delete_cleans_workspace_and_rejects_shared_source_access():
    with TestClient(main.app) as a:
        headers = account(a); case = create_case(a, headers)
        files = {'file': ('simple.txt', b'Contenido sintetico privado de prueba.', 'text/plain')}
        assert a.post(f'/api/pipeline/ingest?source_version_id={uuid4()}', files=files, headers=headers).status_code == 403
        response = a.post(f'/api/pipeline/ingest?case_id={case["id"]}', files=files, headers=headers)
        assert response.status_code == 201, response.text
        identifier = response.json()['document_id']
        assert a.delete(f'/api/pipeline/documents/{identifier}').status_code == 403
        assert a.delete(f'/api/pipeline/documents/{identifier}', headers=headers).status_code == 204
        assert not a.get('/api/workspace').json()['documents']


def test_invalid_or_compressed_bomb_files_are_not_stored():
    with TestClient(main.app) as a:
        headers = account(a)
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, 'w', zipfile.ZIP_DEFLATED) as archive:
            archive.writestr('word/document.xml', 'x' * (25 * 1024 * 1024))
        for filename, content in [('fake.pdf', b'not really pdf'), ('oversized.docx', buffer.getvalue())]:
            response = a.post('/api/pipeline/ingest', headers=headers, files={'file': (filename, content)})
            assert response.status_code == 422, response.text
        assert a.get('/api/pipeline/documents').json() == []


def test_gemini_requires_named_cloud_consent_before_generation(monkeypatch):
    monkeypatch.setenv('JURIDIA_AI_PROVIDER', 'gemini')
    def no_generation(*args, **kwargs):
        pytest.fail('Generated without consent')
    monkeypatch.setattr(main, 'prepare_answer', no_generation)
    with TestClient(main.app) as a:
        headers = account(a)
        response = a.post('/api/consultations', json={'question': 'CURP'}, headers=headers)
        assert response.status_code == 422
        assert 'Gemini (Google)' in response.json()['detail']


@pytest.mark.parametrize('extension', ['pdf', 'docx', 'txt'])
def test_chat_binary_upload_uses_private_validated_import(extension):
    with TestClient(main.app) as owner, TestClient(main.app) as stranger:
        headers, other_headers = account(owner, 'Adjunto'), account(stranger, 'Otro')
        case = create_case(owner, headers)
        url = f'/api/cases/{case["id"]}/documents/upload?name=ficha.{extension}'
        raw = b'Folio de prueba ABC-123.' if extension == 'txt' else sample(extension)
        assert owner.post(url, content=raw).status_code == 403
        assert stranger.post(url, content=raw, headers=other_headers).status_code == 404
        response = owner.post(url, content=raw, headers=headers)
        assert response.status_code == 201, response.text
        document = response.json()
        assert document['format'] == extension and document['sections']
        assert owner.get(f"/api/documents/{document['id']}/file").content == raw
        assert stranger.get(f"/api/documents/{document['id']}/file").status_code == 404
        details = owner.get(f"/api/pipeline/documents/{document['id']}").json()
        assert details['steps'][0]['step'] == 'validate'
