import pytest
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
                assert client.get(file_url).content == doc['text'].encode()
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
