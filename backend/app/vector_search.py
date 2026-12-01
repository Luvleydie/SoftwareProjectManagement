"""Cloud embeddings and owner-scoped retrieval, independent of text generation.

Indexing is explicit, consented and cached persistently by document hash and
embedding profile. Chat only searches existing indexes; it never reindexes.
Gemini: https://ai.google.dev/api/embeddings/batch-embed-contents
OpenAI: https://platform.openai.com/docs/api-reference/embeddings/create
"""
from collections import OrderedDict
from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import json
import math
import os
import re
from threading import BoundedSemaphore, Lock
import time

import httpx
from sqlalchemy import delete, select
from sqlalchemy.exc import SQLAlchemyError

from .ai import AIError, _cloud_post
from .database import SessionLocal
from .vector_models import VectorDocument

CHUNKER_VERSION = 'exact-1200-overlap160-v1'
CHUNK_SIZE, CHUNK_OVERLAP = 1200, 160
MAX_DOCUMENT_CHUNKS, MAX_INDEX_CHUNKS = 128, 256
BATCH_SIZE, INDEX_SECONDS, QUERY_SECONDS = 32, 60.0, 8.0
MAX_CACHE, CACHE_SECONDS = 64, 300.0
_query_cache = OrderedDict()
_cache_lock = Lock()
_index_slots = BoundedSemaphore(2)


class VectorError(AIError):
    """Safe vector errors may be displayed; upstream bodies never are."""


@dataclass(frozen=True)
class EmbeddingConfig:
    provider: str
    model: str
    dimensions: int
    profile: str


def _digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def embedding_config() -> EmbeddingConfig:
    provider = os.getenv('JURIDIA_EMBED_PROVIDER', os.getenv('JURIDIA_AI_PROVIDER', 'gemini')).strip().lower()
    if provider not in {'gemini', 'openai'}:
        raise VectorError('Configura embeddings con Gemini u OpenAI; la búsqueda vectorial no utiliza Ollama.')
    variable, default = (('JURIDIA_GEMINI_EMBED_MODEL', 'gemini-embedding-001') if provider == 'gemini'
                         else ('JURIDIA_OPENAI_EMBED_MODEL', 'text-embedding-3-small'))
    model = os.getenv(variable, default).strip() or default
    pattern = r'gemini-embedding-[A-Za-z0-9._-]{1,70}' if provider == 'gemini' else r'text-embedding-3-(?:small|large)'
    if not re.fullmatch(pattern, model):
        raise VectorError('El modelo de embeddings configurado no es compatible o contiene una ruta no permitida.')
    # Embedding 2 uses a different retrieval-prompt profile, and is not silently
    # substituted for the taskType contract of the text-only 001 model.
    if provider == 'gemini' and model != 'gemini-embedding-001':
        raise VectorError('Esta integración de texto requiere gemini-embedding-001 para conservar el perfil de recuperación.')
    try:
        dimensions = int(os.getenv('JURIDIA_EMBED_DIMENSIONS', '768'))
    except ValueError:
        raise VectorError('JURIDIA_EMBED_DIMENSIONS debe ser un entero válido.') from None
    if not 1 <= dimensions <= (3072 if provider == 'gemini' or model.endswith('large') else 1536):
        raise VectorError('La dimensión de embeddings no es compatible con el modelo configurado.')
    profile = _digest([provider, model, dimensions, CHUNKER_VERSION, 'retrieval-document-query-v1'])
    return EmbeddingConfig(provider, model, dimensions, profile)


def _key(config):
    key = os.getenv('GEMINI_API_KEY' if config.provider == 'gemini' else 'OPENAI_API_KEY', '').strip()
    if not key:
        raise VectorError('Falta la clave del proveedor de embeddings en la configuración privada del servidor.')
    return key


def _unit_vector(value, dimensions):
    if not isinstance(value, list) or len(value) != dimensions:
        raise VectorError('El proveedor devolvió una dimensión de embeddings inesperada.')
    if any(isinstance(n, bool) or not isinstance(n, (int, float)) or not math.isfinite(n) for n in value):
        raise VectorError('El proveedor devolvió un vector no válido.')
    norm = math.hypot(*value)
    if not math.isfinite(norm) or norm <= 1e-12:
        raise VectorError('El proveedor devolvió un vector vacío o no válido.')
    return [float(n / norm) for n in value]


def _embedding_error(status):
    if status in {400, 401, 403}:
        return 'No se autorizaron los embeddings. Revisa la clave, el modelo y los permisos del proveedor.'
    if status == 404:
        return 'El modelo de embeddings no está disponible para este proyecto.'
    if status == 429:
        return 'El proveedor de embeddings no tiene cuota disponible o alcanzó su límite temporal.'
    return 'El servicio de embeddings no respondió correctamente. Puedes reintentar la vectorización.'


def embed_texts(texts, *, query=False, config=None, deadline=None):
    """Bounded native HTTP calls; never falls back to fake or local embeddings."""
    config = config or embedding_config()
    deadline = deadline if deadline is not None else time.monotonic() + (QUERY_SECONDS if query else INDEX_SECONDS)
    if not texts or len(texts) > MAX_INDEX_CHUNKS or any(not isinstance(t, str) or not t.strip() or len(t) > 4500 for t in texts):
        raise VectorError('Los fragmentos de embeddings están vacíos o superan el límite de esta versión.')
    if query and len(texts) != 1:
        raise VectorError('La búsqueda necesita una única consulta.')
    key, vectors = _key(config), []
    try:
        for start in range(0, len(texts), BATCH_SIZE):
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise VectorError('La vectorización agotó su tiempo máximo. Divide los documentos o inténtalo más tarde.')
            batch = texts[start:start + BATCH_SIZE]
            timeout = min(remaining, 15.0)
            if config.provider == 'gemini':
                url = f'https://generativelanguage.googleapis.com/v1beta/models/{config.model}:batchEmbedContents'
                requests = [{'model': f'models/{config.model}', 'content': {'parts': [{'text': text}]},
                             'taskType': 'RETRIEVAL_QUERY' if query else 'RETRIEVAL_DOCUMENT',
                             'outputDimensionality': config.dimensions} for text in batch]
                response = _cloud_post(url, headers={'x-goog-api-key': key}, json={'requests': requests}, timeout_seconds=timeout)
            else:
                response = _cloud_post('https://api.openai.com/v1/embeddings',
                                       headers={'Authorization': f'Bearer {key}'},
                                       json={'model': config.model, 'input': batch, 'dimensions': config.dimensions,
                                             'encoding_format': 'float'}, timeout_seconds=timeout)
            if response.is_error:
                raise VectorError(_embedding_error(response.status_code))
            data = response.json()
            if config.provider == 'gemini':
                values = [item['values'] for item in data['embeddings']]
            else:
                items = data['data']
                if sorted(item['index'] for item in items) != list(range(len(batch))):
                    raise VectorError('El proveedor devolvió índices de embeddings incompletos.')
                values = [item['embedding'] for item in sorted(items, key=lambda item: item['index'])]
            if len(values) != len(batch):
                raise VectorError('El proveedor devolvió un lote incompleto de embeddings.')
            vectors.extend(_unit_vector(v, config.dimensions) for v in values)
        if time.monotonic() > deadline:
            raise VectorError('El proveedor de embeddings agotó el tiempo de espera.')
        return vectors
    except (httpx.TimeoutException, TimeoutError):
        raise VectorError('El proveedor de embeddings agotó el tiempo de espera. No se guardó un índice incompleto.') from None
    except httpx.HTTPError:
        raise VectorError('No se pudo conectar con el proveedor de embeddings.') from None
    except (KeyError, ValueError, TypeError, AttributeError):
        raise VectorError('El proveedor devolvió una respuesta de embeddings no válida.') from None


def _private_hash(document):
    return _digest({k: document.get(k, '') for k in ('id', 'case_id', 'name', 'text')})


def _private_passages(document):
    text, result = document.get('text', ''), []
    for start in range(0, len(text), CHUNK_SIZE - CHUNK_OVERLAP):
        passage = text[start:start + CHUNK_SIZE]
        if passage.strip():
            result.append({'document_id': document['id'], 'title': document['name'], 'passage': passage,
                           'locator': f'Caracteres {start + 1}–{start + len(passage)}', 'origin': 'private',
                           'passage_id': f'vector:{document["id"]}:{start}'})
        if start + CHUNK_SIZE >= len(text):
            break
    if len(result) > MAX_DOCUMENT_CHUNKS:
        raise VectorError('Un documento supera 128 fragmentos. Divídelo antes de vectorizarlo; no se indexa solo una parte.')
    return result


def _assert_documents(db, owner_id, case_id, documents, *, lock=False, max_documents=20):
    from .main import Artifact, UserRow
    if not owner_id or not db.get(UserRow, owner_id):
        raise VectorError('La cuenta ya no está disponible para consultar el índice.')
    if (max_documents is not None and len(documents) > max_documents) or len({d['id'] for d in documents}) != len(documents):
        raise VectorError('Selecciona hasta 20 documentos distintos para vectorizar.')
    if documents:
        case = db.get(Artifact, case_id)
        if not case or case.owner_id != owner_id or case.kind != 'cases':
            raise VectorError('El expediente no está disponible para esta cuenta.')
    for document in documents:
        statement = select(Artifact).where(Artifact.id == document['id'])
        row = db.scalar(statement.with_for_update() if lock else statement)
        if (not row or row.owner_id != owner_id or row.case_id != case_id or row.kind != 'documents'
                or document.get('case_id') != case_id or _private_hash(row.data) != _private_hash(document)):
            raise VectorError('El documento cambió o no pertenece al expediente y cuenta seleccionados.')


def _row_id(owner_id, document_id, profile):
    return _digest([owner_id, document_id, profile])


def _valid_row(row, content_hash, config):
    return (row is not None and row.content_hash == content_hash and row.profile == config.profile
            and row.dimensions == config.dimensions and row.chunker_version == CHUNKER_VERSION
            and len(row.passages) == len(row.vectors) and bool(row.passages))


def _save_indexes(items, config, *, verify=None):
    """Replace complete snapshots atomically; caller already computed vectors."""
    with SessionLocal() as db, db.begin():
        if verify:
            verify(db)
        for item in items:
            db.execute(delete(VectorDocument).where(VectorDocument.owner_id == item['owner_id'],
                                                    VectorDocument.document_id == item['document_id']))
            db.add(VectorDocument(id=_row_id(item['owner_id'], item['document_id'], config.profile),
                                  profile=config.profile, provider=config.provider, model=config.model,
                                  dimensions=config.dimensions, chunker_version=CHUNKER_VERSION,
                                  created_at=datetime.now(timezone.utc).isoformat(), **item))


def index_documents(owner_id, case_id, documents, consent=False):
    if not consent:
        raise VectorError('Autoriza enviar el texto de estos documentos al proveedor de embeddings antes de vectorizar.')
    config = embedding_config()
    if not _index_slots.acquire(blocking=False):
        raise VectorError('Hay otras vectorizaciones en curso. Espera un momento.')
    try:
        pending, reused = [], 0
        with SessionLocal() as db:
            _assert_documents(db, owner_id, case_id, documents)
            for document in documents:
                content_hash = _private_hash(document)
                row = db.get(VectorDocument, _row_id(owner_id, document['id'], config.profile))
                if _valid_row(row, content_hash, config):
                    reused += 1
                    continue
                passages = _private_passages(document)
                if not passages:
                    raise VectorError('Un documento no tiene texto disponible. Completa primero su lectura o importación.')
                pending.append({'owner_id': owner_id, 'case_id': case_id, 'document_id': document['id'],
                                'origin': 'private', 'content_hash': content_hash, 'passages': passages})
        texts = [p['passage'] for item in pending for p in item['passages']]
        if len(texts) > MAX_INDEX_CHUNKS:
            raise VectorError('La selección supera 256 fragmentos. Vectoriza menos documentos a la vez.')
        if texts:
            vectors = embed_texts(texts, config=config, deadline=time.monotonic() + INDEX_SECONDS)
            offset = 0
            for item in pending:
                count = len(item['passages'])
                item['vectors'] = vectors[offset:offset + count]
                offset += count
            _save_indexes(pending, config, verify=lambda db: _assert_documents(db, owner_id, case_id, documents, lock=True))
        return {'provider': config.provider, 'model': config.model, 'dimensions': config.dimensions,
                'indexed_documents': len(pending), 'reused_documents': reused, 'new_chunks': len(texts),
                'total_documents': len(documents)}
    except SQLAlchemyError:
        raise VectorError('No se pudo guardar el índice completo. Actualiza el expediente y vuelve a intentarlo.') from None
    finally:
        _index_slots.release()


def catalog_passages():
    from .catalog import LEGAL_SOURCES, PROCEDURES
    values = [{'passage_id': f'law:{law["id"]}', 'document_id': f'official:{law["id"]}',
               'title': law['title'], 'passage': law['summary'], 'locator': law['locator'],
               'origin': 'official', 'url': law['url'], 'reviewed_at': law['reviewed_at']} for law in LEGAL_SOURCES]
    for procedure in PROCEDURES:
        passage = procedure['scope'] + '\n' + '\n'.join(
            f'{"Requerido en esta modalidad" if item["required"] else "Apoyo opcional"}: {item["label"]}. {item["description"]}'
            for item in procedure['requirements']) + '\nPasos: ' + ' '.join(procedure['steps'])
        values.append({'passage_id': f'guide:{procedure["id"]}', 'document_id': f'official:guide:{procedure["id"]}',
                       'title': procedure['title'], 'passage': passage,
                       'locator': 'Guía resumida de preparación; confirma la modalidad', 'origin': 'official',
                       'url': procedure['sources'][0]['url'], 'reviewed_at': procedure['reviewed_at']})
    return values


def index_catalog(passages=None):
    """Index only the trusted public catalogue, never arbitrary supplied text."""
    config = embedding_config()
    canonical = {p['passage_id']: p for p in catalog_passages()}
    selected = list(canonical.values()) if passages is None else [canonical[p['passage_id']] for p in passages if p['passage_id'] in canonical]
    pending, reused = [], 0
    try:
        with SessionLocal() as db:
            for passage in selected:
                content_hash = _digest(passage)
                row = db.get(VectorDocument, _row_id('', passage['document_id'], config.profile))
                if _valid_row(row, content_hash, config):
                    reused += 1
                    continue
                pending.append({'owner_id': '', 'case_id': '', 'document_id': passage['document_id'],
                                'origin': 'official', 'content_hash': content_hash, 'passages': [passage]})
        if pending:
            vectors = embed_texts([item['passages'][0]['passage'] for item in pending], config=config)
            for item, vector in zip(pending, vectors, strict=True):
                item['vectors'] = [vector]
            _save_indexes(pending, config)
        return {'provider': config.provider, 'model': config.model, 'dimensions': config.dimensions,
                'indexed_documents': len(pending), 'reused_documents': reused, 'new_chunks': len(pending)}
    except SQLAlchemyError:
        raise VectorError('No se pudo guardar el índice del catálogo. Vuelve a intentarlo.') from None


def index_status(owner_id, case_id, documents):
    config = embedding_config()
    statuses = []
    try:
        with SessionLocal() as db:
            _assert_documents(db, owner_id, case_id, documents, max_documents=None)
            for document in documents:
                row = db.get(VectorDocument, _row_id(owner_id, document['id'], config.profile))
                ready = _valid_row(row, _private_hash(document), config)
                old = row or db.scalar(select(VectorDocument).where(VectorDocument.owner_id == owner_id,
                                                                    VectorDocument.document_id == document['id']).limit(1))
                statuses.append({'document_id': document['id'], 'status': 'ready' if ready else 'stale' if old else 'pending',
                                 'indexed_chunks': len(row.passages) if ready else 0})
    except SQLAlchemyError:
        raise VectorError('No se pudo consultar el estado del índice vectorial.') from None
    return {'provider': config.provider, 'model': config.model, 'dimensions': config.dimensions,
            'documents': statuses, 'indexed_documents': sum(item['status'] == 'ready' for item in statuses),
            'total_documents': len(statuses), 'indexed_chunks': sum(item['indexed_chunks'] for item in statuses)}


def _query_vector(question, owner_id, config):
    cache_key = (owner_id, config.profile, hashlib.sha256(_key(config).encode()).hexdigest(), _digest(question))
    now = time.monotonic()
    with _cache_lock:
        expired = [key for key, (created, _) in _query_cache.items() if now - created >= CACHE_SECONDS]
        for key in expired:
            _query_cache.pop(key, None)
        if cache_key in _query_cache:
            created, value = _query_cache[cache_key]
            _query_cache.move_to_end(cache_key)
            return value, True
    vector = embed_texts([question], query=True, config=config, deadline=now + QUERY_SECONDS)[0]
    with _cache_lock:
        _query_cache[cache_key] = (time.monotonic(), vector)
        _query_cache.move_to_end(cache_key)
        while len(_query_cache) > MAX_CACHE:
            _query_cache.popitem(last=False)
    return vector, False


def retrieve_vectors(question, context, documents, owner_id, consent=False, official_passages=None):
    if not consent:
        raise VectorError('Autoriza enviar la consulta al proveedor antes de usar la búsqueda vectorial.')
    if not isinstance(question, str) or not question.strip() or len(question) > 4000:
        raise VectorError('Escribe una consulta de hasta 4000 caracteres.')
    config, candidates, unindexed = embedding_config(), [], []
    canonical = {p['passage_id']: p for p in catalog_passages()}
    # Root controls the catalogue scope. Empty/None never broadens it silently.
    officials = [canonical[p['passage_id']] for p in (official_passages or []) if p['passage_id'] in canonical]
    try:
        with SessionLocal() as db:
            _assert_documents(db, owner_id, context.get('id', ''), documents)
            for document in documents:
                row = db.get(VectorDocument, _row_id(owner_id, document['id'], config.profile))
                if not _valid_row(row, _private_hash(document), config):
                    unindexed.append(document['id'])
                    continue
                candidates.extend(zip(row.passages, row.vectors, strict=True))
            for passage in officials:
                row = db.get(VectorDocument, _row_id('', passage['document_id'], config.profile))
                if _valid_row(row, _digest(passage), config):
                    candidates.extend(zip(row.passages, row.vectors, strict=True))
        if not candidates:
            raise VectorError('No hay índices vectoriales vigentes para esta selección. Vectoriza primero los documentos.')
        vector, cached = _query_vector(question, owner_id, config)
        scored = []
        for passage, stored in candidates:
            unit = _unit_vector(stored, config.dimensions)
            score = sum(a * b for a, b in zip(vector, unit, strict=True))
            scored.append((score, passage))
        scored.sort(key=lambda item: item[0], reverse=True)
        selected, used = [], 0
        for score, passage in scored:
            if score < 0.15 or used + len(passage['passage']) > 6500:
                continue
            selected.append(dict(passage))
            used += len(passage['passage'])
            if len(selected) == 8:
                break
        # Never return an index for a document deleted or changed during query embedding.
        with SessionLocal() as db:
            _assert_documents(db, owner_id, context.get('id', ''), documents)
        return selected, {'method': 'vector', 'embedding_provider': config.provider, 'embedding_model': config.model,
                          'dimensions': config.dimensions, 'profile': config.profile, 'query_cache_hit': cached,
                          'unindexed_document_ids': unindexed, 'searched_chunks': len(candidates),
                          'selected_passages': len(selected)}
    except SQLAlchemyError:
        raise VectorError('No se pudo consultar el índice vectorial.') from None


def delete_document_vectors(db, owner_id, document_ids):
    ids = list(set(document_ids))
    if ids:
        db.execute(delete(VectorDocument).where(VectorDocument.owner_id == owner_id, VectorDocument.document_id.in_(ids)))


def delete_case_vectors(db, owner_id, case_id):
    db.execute(delete(VectorDocument).where(VectorDocument.owner_id == owner_id, VectorDocument.case_id == case_id))
