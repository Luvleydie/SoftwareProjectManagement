"""Privacy, freshness, atomicity and cloud contracts for semantic retrieval."""
from uuid import uuid4

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app import legal, vector_search as vectors
from app.main import Artifact, Base, SessionLocal, app, attempts, engine
from app.vector_models import VectorDocument
from test_documents_workflow import account, create_case


@pytest.fixture(autouse=True)
def isolated_vectors(monkeypatch):
    monkeypatch.setenv('JURIDIA_AI_PROVIDER', 'gemini')
    monkeypatch.setenv('JURIDIA_EMBED_PROVIDER', 'gemini')
    monkeypatch.setenv('JURIDIA_EMBED_DIMENSIONS', '3')
    monkeypatch.setenv('GEMINI_API_KEY', 'test-only-key')
    Base.metadata.create_all(engine)
    attempts.clear()
    vectors._query_cache.clear()
    yield
    Base.metadata.drop_all(engine)
    vectors._query_cache.clear()


def document(client, headers, case, text='El proveedor debe entregar el producto acordado.'):
    data = {'id': str(uuid4()), 'case_id': case['id'], 'name': 'acuerdo.txt',
            'size': len(text.encode()), 'text': text, 'created_at': '2026-11-25T00:00:00Z'}
    response = client.post('/api/documents', headers=headers, json=data)
    assert response.status_code == 201, response.text
    return response.json()


def owner(doc):
    with SessionLocal() as db:
        return db.get(Artifact, doc['id']).owner_id


def fake_embeddings(monkeypatch):
    calls = []
    def embed(texts, **kwargs):
        calls.append((texts, kwargs))
        return [[1.0, 0.0, 0.0] for _ in texts]
    monkeypatch.setattr(vectors, 'embed_texts', embed)
    return calls


def test_routes_require_owner_csrf_consent_and_reuse_complete_indexes(monkeypatch):
    calls = fake_embeddings(monkeypatch)
    with TestClient(app) as a, TestClient(app) as b:
        ah, bh = account(a), account(b, 'Beto')
        case = create_case(a, ah)
        doc = document(a, ah, case)
        path = f'/api/cases/{case["id"]}/vector-index'
        assert a.get(path).json()['indexed_documents'] == 0
        assert b.get(path).status_code == 404
        assert b.post(path, headers=bh, json={'consent': True}).status_code == 404
        assert a.post(path, json={'consent': True}).status_code == 403
        assert a.post(path, headers=ah, json={'consent': False}).status_code == 422
        assert not calls
        response = a.post(path, headers=ah, json={'consent': True})
        assert response.status_code == 200, response.text
        assert response.json()['documents'] == [{'document_id': doc['id'], 'status': 'ready', 'indexed_chunks': 1}]
        assert a.post(path, headers=ah, json={'consent': True}).status_code == 200
        assert len(calls) == 1


def test_retrieval_only_selected_current_owner_documents_and_cached_queries(monkeypatch):
    calls = fake_embeddings(monkeypatch)
    with TestClient(app) as a, TestClient(app) as b:
        ah, bh = account(a), account(b, 'Beto')
        case, other_case = create_case(a, ah), create_case(b, bh)
        first = document(a, ah, case)
        second = document(a, ah, case, 'Texto privado que no fue seleccionado.')
        other = document(b, bh, other_case)
        uid = owner(first)
        vectors.index_documents(uid, case['id'], [first, second], consent=True)
        passages, meta = vectors.retrieve_vectors('Entrega', case, [first], uid, consent=True)
        assert [p['document_id'] for p in passages] == [first['id']]
        assert passages[0]['passage'] == first['text']
        assert meta['method'] == 'vector' and not meta['query_cache_hit']
        assert vectors.retrieve_vectors('Entrega', case, [first], uid, consent=True)[1]['query_cache_hit']
        assert len(calls) == 2  # one index batch and one query
        with pytest.raises(vectors.VectorError):
            vectors.retrieve_vectors('Entrega', case, [first], owner(other), consent=True)
        assert len(calls) == 2
        with pytest.raises(vectors.VectorError):
            vectors.retrieve_vectors('Entrega', case, [], uid, consent=True)
        assert len(calls) == 2  # not an implicit search across this user's vault


def test_cases_over_twenty_documents_can_check_status_and_prepare_next_batches(monkeypatch):
    calls = fake_embeddings(monkeypatch)
    with TestClient(app) as client:
        headers = account(client); case = create_case(client, headers)
        for i in range(21):
            document(client, headers, case, f'Ficha de prueba número {i}.')
        path = f'/api/cases/{case["id"]}/vector-index'
        status = client.get(path)
        assert status.status_code == 200, status.text
        assert status.json()['total_documents'] == 21
        first = client.post(path, headers=headers, json={'consent': True})
        assert first.status_code == 200, first.text
        assert first.json()['indexed_documents'] == 20
        second = client.post(path, headers=headers, json={'consent': True})
        assert second.status_code == 200, second.text
        assert second.json()['indexed_documents'] == 21
        assert [len(texts) for texts, _ in calls] == [20, 1]


def test_explicit_index_selection_cannot_include_another_case(monkeypatch):
    calls = fake_embeddings(monkeypatch)
    with TestClient(app) as client:
        headers = account(client); case = create_case(client, headers); other = create_case(client, headers)
        doc = document(client, headers, case); foreign = document(client, headers, other)
        path = f'/api/cases/{case["id"]}/vector-index'
        assert client.post(path, headers=headers, json={'consent': True, 'document_ids': [foreign['id']]}).status_code == 404
        assert client.post(path, headers=headers, json={'consent': True, 'document_ids': [doc['id'], doc['id']]}).status_code == 422
        assert not calls
        response = client.post(path, headers=headers, json={'consent': True, 'document_ids': [doc['id']]})
        assert response.status_code == 200 and response.json()['indexed_documents'] == 1


def test_changed_document_and_dimensions_invalidate_index(monkeypatch):
    calls = fake_embeddings(monkeypatch)
    with TestClient(app) as client:
        headers = account(client); case = create_case(client, headers); doc = document(client, headers, case)
        uid = owner(doc)
        vectors.index_documents(uid, case['id'], [doc], consent=True)
        with SessionLocal() as db, db.begin():
            row = db.get(Artifact, doc['id'])
            row.data = {**row.data, 'text': 'Lectura corregida.'}
            updated = dict(row.data)
        assert vectors.index_status(uid, case['id'], [updated])['documents'][0]['status'] == 'stale'
        with pytest.raises(vectors.VectorError):
            vectors.retrieve_vectors('Entrega', case, [doc], uid, consent=True)
        with pytest.raises(vectors.VectorError):
            vectors.retrieve_vectors('Entrega', case, [updated], uid, consent=True)
        assert len(calls) == 1
        vectors.index_documents(uid, case['id'], [updated], consent=True)
        assert len(calls) == 2
        monkeypatch.setenv('JURIDIA_EMBED_DIMENSIONS', '2')
        assert vectors.index_status(uid, case['id'], [updated])['documents'][0]['status'] == 'stale'


@pytest.mark.parametrize('resource', ['documents', 'cases'])
def test_deletion_removes_vectors_in_same_transaction(monkeypatch, resource):
    fake_embeddings(monkeypatch)
    with TestClient(app) as client:
        headers = account(client); case = create_case(client, headers); doc = document(client, headers, case)
        vectors.index_documents(owner(doc), case['id'], [doc], consent=True)
        target = doc if resource == 'documents' else case
        assert client.delete(f'/api/{resource}/{target["id"]}', headers=headers).status_code == 204
        with SessionLocal() as db:
            assert db.scalar(select(VectorDocument)) is None


def test_changes_during_embedding_never_publish_stale_or_partial_index(monkeypatch):
    with TestClient(app) as client:
        headers = account(client); case = create_case(client, headers); first = document(client, headers, case)
        second = document(client, headers, case)
        def changed(texts, **_kwargs):
            with SessionLocal() as db, db.begin():
                row = db.get(Artifact, second['id'])
                row.data = {**row.data, 'text': 'Cambió mientras se indexaba.'}
            return [[1, 0, 0] for _ in texts]
        monkeypatch.setattr(vectors, 'embed_texts', changed)
        with pytest.raises(vectors.VectorError):
            vectors.index_documents(owner(first), case['id'], [first, second], consent=True)
        with SessionLocal() as db:
            assert db.scalar(select(VectorDocument)) is None


def test_chat_uses_vector_citations_and_never_reindexes(monkeypatch):
    calls = fake_embeddings(monkeypatch)
    with TestClient(app) as client:
        headers = account(client); case = create_case(client, headers); doc = document(client, headers, case)
        vectors.index_documents(owner(doc), case['id'], [doc], consent=True)
        def generated(_system, payload, _schema):
            private = payload['private_passages']
            assert private[0]['passage'] == doc['text']
            return legal.ConsultationOutput(answer='El documento menciona la entrega acordada.',
                    cited_passage_ids=[private[0]['passage_id']], limitations=[], out_of_scope=False), {'provider': 'gemini', 'model': 'test'}
        monkeypatch.setattr(legal, 'generate_json', generated)
        response = client.post('/api/consultations', headers=headers, json={
            'case_id': case['id'], 'document_ids': [doc['id']], 'question': '¿Qué se acordó?', 'mode': 'ai', 'consent': True})
        assert response.status_code == 201, response.text
        assert response.json()['generation']['retrieval']['method'] == 'vector'
        assert response.json()['citations'][0]['document_id'] == doc['id']
        assert len(calls) == 2 and calls[-1][1]['query'] is True


def test_chat_reports_keyword_fallback_and_does_not_send_to_another_provider(monkeypatch):
    fake_embeddings(monkeypatch)
    with TestClient(app) as client:
        headers = account(client); case = create_case(client, headers); doc = document(client, headers, case)
        vectors.index_documents(owner(doc), case['id'], [doc], consent=True)
        monkeypatch.setattr(vectors, 'embed_texts', lambda *_a, **_kw: pytest.fail('No authorization for second provider'))
        monkeypatch.setenv('JURIDIA_EMBED_PROVIDER', 'openai')
        monkeypatch.setattr(legal, 'generate_json', lambda *_a: (legal.ConsultationOutput(
            answer='Revisa el documento.', cited_passage_ids=[], limitations=[], out_of_scope=False), {'provider': 'gemini'}))
        result = legal.prepare_answer('Entrega', case, [doc], owner_id=owner(doc), consent=True)
        assert result['generation']['retrieval']['method'] == 'keyword'


def test_hybrid_chat_includes_pending_document_with_long_indexed_attachment(monkeypatch):
    fake_embeddings(monkeypatch)
    with TestClient(app) as client:
        headers = account(client)
        case = create_case(client, headers)
        indexed = document(client, headers, case, ('Acuse con folio de entrega. ' * 35 + '\n\n') * 10)
        pending = document(client, headers, case, 'Acuse con folio de entrega MX-9184.')
        vectors.index_documents(owner(indexed), case['id'], [indexed], consent=True)

        def generated(_system, payload, schema):
            passages = payload['private_passages']
            assert {p['document_id'] for p in passages} == {indexed['id'], pending['id']}
            match = next(p for p in passages if 'MX-9184' in p['passage'])
            return schema(answer='El acuse contiene el folio MX-9184.',
                          cited_passage_ids=[match['passage_id']], limitations=[], out_of_scope=False), {}

        monkeypatch.setattr(legal, 'generate_json', generated)
        response = client.post('/api/consultations', headers=headers, json={
            'case_id': case['id'], 'document_ids': [indexed['id'], pending['id']],
            'question': '¿Qué folio tiene el acuse de entrega?', 'consent': True})
        assert response.status_code == 201, response.text
        result = response.json()
        assert result['generation']['retrieval']['method'] == 'hybrid'
        assert result['citations'][0]['document_id'] == pending['id']


def test_changed_reading_during_query_never_sends_stale_text_to_generation(monkeypatch):
    fake_embeddings(monkeypatch)
    with TestClient(app) as client:
        headers = account(client)
        case = create_case(client, headers)
        doc = document(client, headers, case)
        vectors.index_documents(owner(doc), case['id'], [doc], consent=True)

        def change_during_query(_texts, **_kwargs):
            with SessionLocal.begin() as db:
                row = db.get(Artifact, doc['id'])
                row.data = {**row.data, 'text': 'Acuse de entrega corregido.'}
            return [[1, 0, 0]]

        monkeypatch.setattr(vectors, 'embed_texts', change_during_query)
        generated_texts = []
        def generate(_system, payload, schema):
            generated_texts.extend(p['passage'] for p in payload['private_passages'])
            return schema(answer='Respuesta con la lectura anterior.', cited_passage_ids=[], limitations=[], out_of_scope=False), {}
        monkeypatch.setattr(legal, 'generate_json', generate)
        response = client.post('/api/consultations', headers=headers, json={
            'case_id': case['id'], 'document_ids': [doc['id']], 'question': '¿Qué dice la lectura?', 'consent': True})
        assert response.status_code == 409, response.text
        assert generated_texts == []
        assert not client.get('/api/workspace').json()['consultations']


def test_catalog_is_public_cached_and_cannot_be_replaced_by_supplied_text(monkeypatch):
    calls = fake_embeddings(monkeypatch)
    canonical = vectors.catalog_passages()
    vectors.index_catalog([{**canonical[0], 'passage': 'Texto falso'}])
    vectors.index_catalog([canonical[0]])
    assert len(calls) == 1 and calls[0][0] == [canonical[0]['passage']]
    with SessionLocal() as db:
        row = db.scalar(select(VectorDocument))
        assert row.owner_id == '' and row.origin == 'official'


@pytest.mark.parametrize('provider', ['gemini', 'openai'])
def test_native_embedding_contract_and_normalization(monkeypatch, provider):
    monkeypatch.setenv('JURIDIA_EMBED_PROVIDER', provider)
    monkeypatch.setenv('OPENAI_API_KEY', 'test-only-key')
    def post(url, **kwargs):
        assert 'test-only-key' not in url
        assert kwargs['timeout_seconds'] <= vectors.QUERY_SECONDS
        payload = kwargs['json']
        if provider == 'gemini':
            assert payload['requests'][0]['taskType'] == 'RETRIEVAL_QUERY'
            assert payload['requests'][0]['outputDimensionality'] == 3
            data = {'embeddings': [{'values': [3, 4, 0]}]}
        else:
            assert payload['model'] == 'text-embedding-3-small' and payload['dimensions'] == 3
            data = {'data': [{'index': 0, 'embedding': [3, 4, 0]}]}
        return httpx.Response(200, json=data)
    monkeypatch.setattr(vectors, '_cloud_post', post)
    assert vectors.embed_texts(['Entrega'], query=True) == [[0.6, 0.8, 0.0]]


@pytest.mark.parametrize('values', [[1, 0], [0, 0, 0], [True, 0, 1], ['bad', 0, 1]])
def test_rejects_invalid_cloud_vectors(monkeypatch, values):
    monkeypatch.setattr(vectors, '_cloud_post', lambda *_a, **_kw: httpx.Response(200, json={'embeddings': [{'values': values}]}))
    with pytest.raises(vectors.VectorError):
        vectors.embed_texts(['Texto'])


def test_cloud_timeout_is_bounded_without_retry(monkeypatch):
    calls = []
    def timeout(*_args, **_kwargs):
        calls.append(True)
        raise TimeoutError('upstream secret response')
    monkeypatch.setattr(vectors, '_cloud_post', timeout)
    with pytest.raises(vectors.VectorError, match='tiempo de espera') as error:
        vectors.embed_texts(['Consulta'], query=True)
    assert len(calls) == 1 and 'secret' not in str(error.value)


def test_greeting_skips_retrieval_and_large_context(monkeypatch):
    monkeypatch.setattr(vectors, 'retrieve_vectors', lambda *_a, **_kw: pytest.fail('Greeting does not need retrieval'))
    def generated(_system, payload, _schema):
        assert payload['event_context'] == {} and payload['official_legal_sources'] == []
        return legal.ConsultationOutput(answer='Hola, puedo ayudarte con tus documentos.',
            cited_passage_ids=[], limitations=[], out_of_scope=False), {'provider': 'gemini'}
    monkeypatch.setattr(legal, 'generate_json', generated)
    result = legal.prepare_answer('hola', {'id': 'test', 'name': 'Test'}, [], owner_id='test', consent=True)
    assert result['generation']['retrieval']['method'] == 'none'
