"""Rutas FastAPI para el pipeline de ingesta RAG (via LangGraph).

Endpoints:
  POST /api/pipeline/ingest         — Sube y procesa archivo (PDF/DOCX/TXT)
  GET  /api/pipeline/documents      — Lista documentos ingestados
  GET  /api/pipeline/documents/{id} — Detalle completo
  GET  /api/pipeline/documents/{id}/markdown — Solo Markdown
  GET  /api/pipeline/documents/{id}/chunks   — Chunks para embeddings
  DELETE /api/pipeline/documents/{id}        — Eliminar documento

La lógica del pipeline vive en rag/; estas rutas solo son el adaptador HTTP.
"""
import hashlib
import os
import sys
from datetime import datetime, timezone
from threading import BoundedSemaphore
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session
from sqlalchemy.exc import SQLAlchemyError
from starlette.concurrency import run_in_threadpool

from .database import SessionLocal
from .pipeline_models import IngestedDocument

# Agregar rag/ al path para importar el grafo
_rag_dir = os.path.dirname(os.path.dirname(os.path.dirname(__file__)))
if _rag_dir not in sys.path:
    sys.path.insert(0, _rag_dir)


router = APIRouter(prefix='/api/pipeline', tags=['pipeline'])

MAX_UPLOAD_SIZE = min(6, max(1, int(os.getenv('JURIDIA_MAX_UPLOAD_MB', '6')))) * 1024 * 1024
_pipeline_slots = BoundedSemaphore(2)


def _db():
    with SessionLocal() as db:
        yield db


def _auth(request: Request, db: Session = Depends(_db)):
    # Resolve the canonical dependency after main.py has initialized its models.
    # This applies both private ownership and the same CSRF rule as all writes.
    from .main import identity
    return identity(request, db)[0]


# ── POST /api/pipeline/ingest ────────────────────────────────────────────────

@router.post('/ingest', status_code=201)
async def ingest_document(
    file: UploadFile = File(..., description='Archivo PDF, DOCX o TXT'),
    source_version_id: UUID | None = Query(None),
    case_id: UUID | None = Query(None),
    requirement_id: str | None = Query(None, min_length=1, max_length=64),
    request: Request = None,
    db: Session = Depends(_db),
    user=Depends(_auth),
):
    """Pipeline determinista de ingesta via LangGraph.

    Pasos del grafo:
    0. **validate** — validación de tipo real y detección de contenido activo
    1. **sanitize** — validación por magic bytes, tamaño, extensión, SHA-256
    2. **parse** — extracción determinista de texto y estructura
    3. **markdown** — conversión a Markdown con front-matter y TOC
    4. **chunk** — segmentación con overlap, IDs deterministas
    5. **persist** — guardado privado en la base configurada

    Cada paso puede cortocircuitar a END si falla.
    """
    try:
        content = await file.read(MAX_UPLOAD_SIZE + 1)
    finally:
        await file.close()
    return await ingest_content(content, file.filename or 'unknown', case_id, source_version_id, request, db, user, requirement_id)


async def ingest_content(content, name, case_id, source_version_id, request, db, user, requirement_id=None):
    filename = name.replace('\\', '/').rsplit('/', 1)[-1]
    if not filename or len(filename) > 500 or any(ord(c) < 32 for c in filename):
        raise HTTPException(422, 'Nombre de archivo no válido.')

    if len(content) > MAX_UPLOAD_SIZE:
        raise HTTPException(413, f'Excede el límite de {MAX_UPLOAD_SIZE // (1024 * 1024)} MB.')

    if filename.lower().endswith('.txt') and len(content) > 1024 * 1024:
        raise HTTPException(413, 'El TXT supera el límite de 1 MB.')

    if source_version_id:
        from .sources import _admin
        from .models import SourceVersion
        _admin(request, db)
        if not db.get(SourceVersion, str(source_version_id)):
            raise HTTPException(404, 'Versión jurídica no disponible.')

    from .main import identity, owned, validate_publication, save_artifact
    from .records import DocumentFile, record_activity
    case = owned(db, str(case_id), user.id, 'cases') if case_id else None
    if requirement_id:
        from .catalog import has_document_requirement
        if not case or not has_document_requirement(case.data.get('procedure_id'), requirement_id):
            raise HTTPException(422, 'El requisito no pertenece al trámite seleccionado.')
    owner_id, token_hash = user.id, identity(request, db)[1].token_hash

    # Deduplicación rápida
    sha256 = hashlib.sha256(content).hexdigest()
    existing = db.scalar(
        select(IngestedDocument).where(
            IngestedDocument.sha256 == sha256,
            IngestedDocument.owner_id == user.id,
            IngestedDocument.status == 'completed',
        )
    )
    if existing:
        raise HTTPException(409, f'Archivo ya procesado (doc {existing.id}).')

    # Ejecutar grafo LangGraph
    from rag.graph import run_pipeline

    if not _pipeline_slots.acquire(blocking=False):
        raise HTTPException(429, 'Hay otros documentos en proceso. Inténtalo de nuevo en un momento.')
    db.rollback()
    try:
        result = await run_in_threadpool(
            run_pipeline, content, filename, owner_id=owner_id,
            source_version_id=str(source_version_id) if source_version_id else '',
            max_file_size=MAX_UPLOAD_SIZE, persist=False,
        )
    finally:
        _pipeline_slots.release()

    if result.get('status') == 'failed':
        status_code = 409 if result.get('error_code') == 'DUPLICATE_FILE' else 422
        raise HTTPException(status_code, {
            'detail': result.get('error_message', 'Error en el pipeline.'),
            'code': result.get('error_code', 'PIPELINE_ERROR'),
            'scan_findings': result.get('scan_findings', []),
            'steps': result.get('steps', []),
        })

    # Publish all representations in one transaction after checking the session
    # and case again; parsing does not keep a MySQL transaction open.
    user = validate_publication(db, owner_id, token_hash, str(case_id) if case_id else '', [])
    if requirement_id and not has_document_requirement(owned(db, str(case_id), owner_id, 'cases').data.get('procedure_id'), requirement_id):
        raise HTTPException(409, 'El trámite cambió mientras se procesaba el archivo. Selecciona de nuevo el requisito.')
    identifier, now = str(uuid4()), datetime.now(timezone.utc)
    markdown = result.get('markdown', '')
    if not markdown.strip() or len(markdown.encode('utf-8')) > 2 * 1024 * 1024:
        raise HTTPException(422, 'El texto extraído está vacío o supera 2 MB. Divide el archivo; para páginas escaneadas usa fotografías.')
    row = IngestedDocument(
        id=identifier, owner_id=owner_id, original_filename=filename,
        sha256=sha256, detected_type=result['detected_type'], file_size=len(content),
        title=result.get('title', '')[:500], total_pages=result.get('total_pages', 0),
        word_count=result.get('word_count', 0), char_count=result.get('char_count', 0),
        sections_count=len(result.get('sections', [])), language_hint=result.get('language_hint', 'es'),
        markdown=markdown, markdown_size=len(markdown.encode('utf-8')),
        chunks=result.get('chunks', []), total_chunks=result.get('total_chunks', 0),
        avg_chunk_size=result.get('avg_chunk_size', 0), status='completed',
        pipeline_version=result['pipeline_version'], steps=result.get('steps', []),
        duration_total_ms=result.get('duration_total_ms', 0), processed_at=now,
        source_version_id=str(source_version_id) if source_version_id else None,
    )
    db.add(row)
    document = None
    try:
        if case_id:
            mime = result['detected_mime']
            document = {'id': identifier, 'case_id': str(case_id), 'name': filename,
                        'size': len(content), 'text': markdown, 'kind': 'other',
                        'mime_type': mime, 'created_at': now.isoformat(), 'ingestion_id': identifier,
                        'format': result['detected_type'], 'extraction_warnings': result.get('parse_warnings', [])}
            # Store literal passages with the source page or section for citations.
            if requirement_id:
                document['requirement_id'] = requirement_id
            sections = []
            for index, section in enumerate(result.get('sections', []), 1):
                body = section['body'].strip()
                if body and body in markdown:
                    locator = f"Pág. {section['page']}" if section.get('page') else section.get('heading') or f'Sección {index}'
                    sections.append({'text': body, 'locator': locator})
            if sections:
                document['sections'] = sections
            db.add(DocumentFile(document_id=identifier, owner_id=owner_id,
                                case_id=str(case_id), mime_type=mime, content=content))
            save_artifact(db, document, user, 'documents')
        else:
            record_activity(db, owner_id, 'documents.imported', 'Importaste un documento a tu biblioteca privada.')
            db.commit()
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(409, 'No se pudo guardar el documento. Puede haberse importado ya; actualiza la lista e inténtalo de nuevo.') from None
    result.update(document_id=identifier, status='completed', processed_at=now.isoformat())

    # Respuesta limpia (sin raw_content)
    return {
        'workspace_document': document,
        'mime_validated': result.get('mime_validated', False),
        'scan_passed': result.get('scan_passed', False),
        'document_id': result.get('document_id'),
        'original_filename': result.get('original_filename'),
        'sha256': result.get('sha256'),
        'detected_type': result.get('detected_type'),
        'file_size': result.get('file_size'),
        'title': result.get('title', ''),
        'total_pages': result.get('total_pages', 0),
        'word_count': result.get('word_count', 0),
        'char_count': result.get('char_count', 0),
        'sections_count': len(result.get('sections', [])),
        'language_hint': result.get('language_hint', 'es'),
        'markdown_size': result.get('markdown_size', 0),
        'total_chunks': result.get('total_chunks', 0),
        'avg_chunk_size': result.get('avg_chunk_size', 0),
        'status': result.get('status'),
        'pipeline_version': result.get('pipeline_version'),
        'steps': result.get('steps', []),
        'duration_total_ms': result.get('duration_total_ms', 0),
        'processed_at': result.get('processed_at', ''),
    }


# ── GET /api/pipeline/documents ──────────────────────────────────────────────

@router.get('/documents')
def list_documents(
    status: str | None = Query(None),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: Session = Depends(_db),
    user=Depends(_auth),
):
    query = select(IngestedDocument).where(IngestedDocument.owner_id == user.id)
    if status:
        query = query.where(IngestedDocument.status == status)
    query = query.order_by(IngestedDocument.processed_at.desc()).offset(offset).limit(limit)

    return [
        {
            'document_id': d.id,
            'original_filename': d.original_filename,
            'sha256': d.sha256,
            'detected_type': d.detected_type,
            'file_size': d.file_size,
            'title': d.title or '',
            'total_pages': d.total_pages,
            'word_count': d.word_count,
            'total_chunks': d.total_chunks,
            'status': d.status,
            'processed_at': d.processed_at.isoformat() if d.processed_at else '',
        }
        for d in db.scalars(query).all()
    ]


# ── GET /api/pipeline/documents/{id} ─────────────────────────────────────────

@router.get('/documents/{document_id}')
def get_document(document_id: str, db: Session = Depends(_db), user=Depends(_auth)):
    doc = db.get(IngestedDocument, document_id)
    if not doc or doc.owner_id != user.id:
        raise HTTPException(404, 'Documento no encontrado.')
    return {
        'document_id': doc.id,
        'original_filename': doc.original_filename,
        'sha256': doc.sha256,
        'detected_type': doc.detected_type,
        'file_size': doc.file_size,
        'title': doc.title or '',
        'total_pages': doc.total_pages,
        'word_count': doc.word_count,
        'char_count': doc.char_count,
        'sections_count': doc.sections_count,
        'language_hint': doc.language_hint,
        'markdown': doc.markdown,
        'markdown_size': doc.markdown_size,
        'total_chunks': doc.total_chunks,
        'avg_chunk_size': doc.avg_chunk_size,
        'chunks': doc.chunks or [],
        'status': doc.status,
        'pipeline_version': doc.pipeline_version,
        'steps': doc.steps or [],
        'duration_total_ms': doc.duration_total_ms,
        'processed_at': doc.processed_at.isoformat() if doc.processed_at else '',
    }


# ── GET /api/pipeline/documents/{id}/markdown ────────────────────────────────

@router.get('/documents/{document_id}/markdown')
def get_markdown(document_id: str, db: Session = Depends(_db), user=Depends(_auth)):
    doc = db.get(IngestedDocument, document_id)
    if not doc or doc.owner_id != user.id:
        raise HTTPException(404, 'Documento no encontrado.')
    return {'document_id': doc.id, 'title': doc.title, 'markdown': doc.markdown}


# ── GET /api/pipeline/documents/{id}/chunks ──────────────────────────────────

@router.get('/documents/{document_id}/chunks')
def get_chunks(document_id: str, db: Session = Depends(_db), user=Depends(_auth)):
    doc = db.get(IngestedDocument, document_id)
    if not doc or doc.owner_id != user.id:
        raise HTTPException(404, 'Documento no encontrado.')
    return {
        'document_id': doc.id,
        'total_chunks': doc.total_chunks,
        'avg_chunk_size': doc.avg_chunk_size,
        'embedding_status': doc.embedding_status,
        'chunks': doc.chunks or [],
    }


# ── DELETE /api/pipeline/documents/{id} ──────────────────────────────────────

@router.delete('/documents/{document_id}', status_code=204)
def delete_document(document_id: str, db: Session = Depends(_db), user=Depends(_auth)):
    doc = db.get(IngestedDocument, document_id)
    if not doc or doc.owner_id != user.id:
        raise HTTPException(404, 'Documento no encontrado.')
    from .main import Artifact, delete_document as delete_workspace_document
    if db.get(Artifact, document_id):
        return delete_workspace_document(UUID(document_id), auth=(user, None), db=db)
    from .records import record_activity
    record_activity(db, user.id, 'documents.deleted', 'Eliminaste un documento de tu biblioteca privada.')
    db.delete(doc)
    db.commit()
