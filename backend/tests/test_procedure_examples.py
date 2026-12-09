import pytest
import pymupdf
from fastapi.testclient import TestClient

from app.main import Base, app, attempts, engine


@pytest.fixture(autouse=True)
def reset_database():
    Base.metadata.create_all(engine)
    attempts.clear()
    yield
    Base.metadata.drop_all(engine)


def register(client, name):
    account = client.post('/api/auth/register', json={'name': name, 'email': f'{name}@example.com', 'password': 'SoloEjemplo123!'})
    assert account.status_code == 201, account.text
    return {'X-CSRF-Token': account.json()['csrf']}


def test_practice_files_are_private_downloadable_and_opening_preserves_edits():
    with TestClient(app) as client, TestClient(app) as other:
        headers = register(client, 'mariana')
        other_headers = register(other, 'marina')
        catalog = client.get('/api/procedures').json()
        assert len(catalog) == 3
        assert client.post('/api/procedures/inexistente/example', headers=headers).status_code == 404
        for procedure in catalog:
            endpoint = f"/api/procedures/{procedure['id']}/example"
            fresh = client.post(endpoint, headers=headers)
            assert fresh.status_code == 200 and fresh.json()['created']
            case_id = fresh.json()['case_id']
            data = client.get('/api/workspace').json()
            case = next(c for c in data['cases'] if c['id'] == case_id)
            documents = [d for d in data['documents'] if d['case_id'] == case_id]
            assert case['procedure_example'] and case['procedure_id'] == procedure['id']
            assert documents and all(d['procedure_sample'] for d in documents)
            for doc in documents:
                file_url = f"/api/documents/{doc['id']}/file"
                download = client.get(file_url)
                assert download.headers['content-type'] == 'application/pdf' and len(download.content) == doc['size']
                with pymupdf.open(stream=download.content) as pdf:
                    assert 'FICTICIO · SIN VALIDEZ OFICIAL' in pdf[0].get_text()
                assert doc['requirement_id'] in {r['id'] for r in procedure['requirements']}
                assert other.get(file_url).status_code == 404
            renamed = {**case, 'name': 'Mi práctica revisada', 'procedure_example': False, 'example_profile': {}}
            result = client.put(f'/api/cases/{case_id}', json=renamed, headers=headers)
            assert result.status_code == 200, result.text
            assert result.json()['procedure_example'] and result.json()['example_profile'] == case['example_profile']
            assert client.put(f'/api/cases/{case_id}', json={**renamed, 'procedure_id': None}, headers=headers).status_code == 422
            assert client.delete('/api/documents/' + documents[0]['id'], headers=headers).status_code == 204
            assert client.post(endpoint, headers=headers).json() == {'case_id': case_id, 'created': False}
            assert all(d['id'] != documents[0]['id'] for d in client.get('/api/workspace').json()['documents'])
            assert other.post(endpoint, headers=other_headers).json()['case_id'] != case_id


def test_ingested_requirement_is_scoped_to_catalog_and_is_only_a_hint():
    with TestClient(app) as client:
        headers = register(client, 'carmen')
        case = client.post('/api/procedures/curp-correccion/example', headers=headers).json()['case_id']
        body = {'file': ('texto.txt', b'Archivo de prueba que solo indica notas generales, sin identificacion.', 'text/plain')}
        result = client.post('/api/pipeline/ingest', params={'case_id': case, 'requirement_id': 'inventado'}, files=body, headers=headers)
        assert result.status_code == 422
        result = client.post('/api/pipeline/ingest', params={'case_id': case, 'requirement_id': 'identificacion'}, files=body, headers=headers)
        assert result.status_code == 201, result.text
        doc = result.json()['workspace_document']
        assert doc['requirement_id'] == 'identificacion' and doc['kind'] == 'other'
        assert 'scan' not in doc and 'procedure_sample' not in doc


def test_saved_procedure_dossier_upgrades_old_downloads_without_recreating_removed_files():
    from app.main import Artifact, SessionLocal
    from app.procedure_examples import SAMPLES
    from app.records import DocumentFile

    with TestClient(app) as client:
        headers = register(client, 'archivoanterior')
        case_id = client.post('/api/procedures/curp-correccion/example', headers=headers).json()['case_id']
        docs = client.get('/api/workspace').json()['documents']
        removed = next(d for d in docs if d['kind'] == 'birth_certificate')
        identity = next(d for d in docs if d['kind'] == 'identification')
        assert client.delete('/api/documents/' + removed['id'], headers=headers).status_code == 204
        with SessionLocal.begin() as db:
            case = db.get(Artifact, case_id)
            case.data = {key: value for key, value in case.data.items() if key != 'practice_files_version'}
            row = db.get(Artifact, identity['id'])
            body = dict(SAMPLES['curp-correccion'][2])['identificacion-vigente.txt']
            old_text = 'DOCUMENTO DE PRÁCTICA · DATOS FICTICIOS · SIN VALIDEZ OFICIAL\n\n' + body
            row.data = {**row.data, 'name': 'identificacion-vigente.txt', 'text': old_text, 'mime_type': 'text/plain', 'size': len(old_text.encode())}
            blob = db.get(DocumentFile, row.id)
            blob.mime_type, blob.content = 'text/plain', old_text.encode()
        for _ in range(2):
            assert client.post('/api/workspace/history-examples', headers=headers).status_code == 204
            remaining, = client.get('/api/workspace').json()['documents']
            assert remaining['id'] == identity['id'] and remaining['name'] == 'identificacion-vigente.pdf'
            assert client.get('/api/documents/' + remaining['id'] + '/file').content.startswith(b'%PDF')


def test_switching_practice_identity_preserves_originals_and_uses_only_one_sample():
    import pymupdf
    with TestClient(app) as client, TestClient(app) as other:
        headers = register(client, 'muestras')
        other_headers = register(other, 'otra-cuenta')
        case = client.post('/api/procedures/curp-correccion/example', headers=headers).json()['case_id']
        unrelated = client.post('/api/procedures/queja-profeco/example', headers=headers).json()['case_id']
        path = f'/api/procedures/curp-correccion/example/{case}/identification'
        assert other.put(path, headers=other_headers, json={'scenario':'expired'}).status_code == 404
        assert client.put(path.replace(case, unrelated), headers=headers, json={'scenario':'expired'}).status_code == 422
        ids = {}
        for scenario in ('matching', 'mismatch', 'expired', 'matching', 'mismatch'):
            response = client.put(path, headers=headers, json={'scenario': scenario})
            assert response.status_code == 200, response.text
            doc_id = response.json()['document_id']
            assert ids.setdefault(scenario, doc_id) == doc_id
            documents = [d for d in client.get('/api/workspace').json()['documents']
                         if d['case_id'] == case and d.get('requirement_id') == 'identificacion']
            assert [d['id'] for d in documents if not d.get('omit_from_procedure')] == [doc_id]
            assert set(ids.values()) <= {d['id'] for d in documents}
            if scenario != 'matching':
                data = client.get(f'/api/documents/{doc_id}/file')
                assert data.headers['content-type'] == 'application/pdf'
                with pymupdf.open(stream=data.content, filetype='pdf') as pdf:
                    text = pdf[0].get_text()
                    assert 'DATOS FICTICIOS' in text
                    assert ('Garza' if scenario == 'mismatch' else '2020') in text
