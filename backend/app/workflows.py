"""Authenticated profile, document vault and guided procedure endpoints."""
import re
from datetime import date, datetime, timezone
from pathlib import PurePosixPath
from urllib.parse import quote
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import select

from .ai import AIError
from .catalog import PROCEDURES, LEGAL_SOURCES, get_procedure, has_document_requirement
from .document_review import DocumentKind, sanitize_image, scan_image, compare_document, is_sample
from .activity import Category, account_history
from .records import ProfileRow, DocumentFile, DocumentReviewRow, record_activity
from .main import Artifact, db_session, identity, owned, save_artifact, validate_publication, lock_case

router = APIRouter(prefix='/api', tags=['tramites'])


class ProfileInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra='forbid')
    full_name: str = Field(default='', max_length=200)
    curp: str = Field(default='', max_length=18)
    birth_date: str = Field(default='', max_length=10)
    address: str = Field(default='', max_length=600)
    state: str = Field(default='', max_length=100)
    phone: str = Field(default='', max_length=30)

    @field_validator('curp')
    @classmethod
    def valid_curp(cls, value):
        value = value.upper()
        if value and not re.fullmatch(r'[A-Z][AEIOUX][A-Z]{2}\d{6}[HM][A-Z]{5}[A-Z0-9]\d', value):
            raise ValueError('Escribe una CURP de 18 caracteres o deja el campo vacío.')
        return value

    @field_validator('birth_date')
    @classmethod
    def valid_birth_date(cls, value):
        if value and (date.fromisoformat(value) > date.today() or not re.fullmatch(r'\d{4}-\d{2}-\d{2}', value)):
            raise ValueError('Revisa la fecha de nacimiento.')
        return value


class ScanInput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    case_id: UUID
    name: str = Field(min_length=1, max_length=255)
    kind: DocumentKind
    requirement_id: str | None = Field(default=None, min_length=1, max_length=64)
    image_data: str = Field(min_length=1, max_length=8_500_000)
    consent: bool = False


class ConsentInput(BaseModel):
    consent: bool = False


class ProcedureInclusion(BaseModel):
    model_config = ConfigDict(extra='forbid')
    included: bool


class ExtractionFields(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    full_name: str = Field(default='', max_length=200)
    curp: str = Field(default='', max_length=18)
    birth_date: str = Field(default='', max_length=10)
    address: str = Field(default='', max_length=600)
    expiry_date: str = Field(default='', max_length=10)

    @field_validator('curp')
    @classmethod
    def valid_curp(cls, value):
        return ProfileInput.valid_curp(value)

    @field_validator('birth_date', 'expiry_date')
    @classmethod
    def valid_date(cls, value, info):
        if value:
            if not re.fullmatch(r'\d{4}-\d{2}-\d{2}', value):
                raise ValueError('Usa una fecha válida.')
            parsed = date.fromisoformat(value)
            if info.field_name == 'birth_date' and parsed > date.today():
                raise ValueError('El nacimiento no puede estar en el futuro.')
        return value


class ExtractionInput(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    expected_revision: int = Field(default=0, ge=0)
    text: str = Field(min_length=1, max_length=100000)
    reason: str = Field(min_length=5, max_length=500)
    fields: ExtractionFields | None = None


def invalidate_extraction(db, owner_id, document_id):
    from .vector_search import delete_document_vectors
    delete_document_vectors(db, owner_id, [document_id])
    for answer in db.scalars(select(Artifact).where(
            Artifact.owner_id == owner_id, Artifact.kind == 'consultations')):
        if document_id in answer.data.get('input_document_ids', []) or any(
                citation.get('document_id') == document_id for citation in answer.data.get('citations', [])):
            db.delete(answer)


def profile_data(db, user):
    row = db.get(ProfileRow, user.id)
    return dict(row.data) if row else ProfileInput().model_dump()


def comparison_profile(db, user, case_id, document):
    case = owned(db, case_id, user.id, 'cases')
    if case.data.get('procedure_example') or (document.get('example') and case.data.get('example_kit')):
        return {**(case.data.get('example_profile') or {}), 'practice_reference': True}
    return profile_data(db, user)


def record_document_review(db, owner_id, document, action):
    """Store observed results only; fixture creation never records an AI review."""
    scan = document.get('scan') or {}
    now = datetime.now(timezone.utc).isoformat()
    identifier = str(uuid4())
    data = {'id': identifier, 'document_id': document['id'], 'action': action, 'created_at': now,
            'extraction_revision': document.get('extraction_revision', 0),
            'review': document.get('review'), 'scan_error': document.get('scan_error'),
            'generation': document.get('generation') if action in {'scan', 'reanalyze'} and not document.get('scan_error') else None,
            'fields': {key: scan.get(key, '') for key in ('full_name', 'curp', 'birth_date', 'address', 'expiry_date')},
            'readable': scan.get('readable'), 'confidence': scan.get('confidence'),
            'correction_reason': (document.get('correction') or {}).get('reason') if action == 'correction' else None}
    db.add(DocumentReviewRow(id=identifier, owner_id=owner_id, document_id=document['id'],
                             case_id=document['case_id'], created_at=now, data=data))
    labels = {'scan': 'Guardaste una lectura de documento.', 'reanalyze': 'Volviste a leer un documento con IA.',
              'compare': 'Comparaste los datos de un documento.', 'correction': 'Guardaste una revisión manual de lectura.'}
    description = 'La lectura de un documento no se completó; el intento quedó registrado.' if document.get('scan_error') and action in {'scan', 'reanalyze'} else labels[action]
    record_activity(db, owner_id, f'document.review.{action}', description, document['case_id'], resource_id=document['id'])
    db.flush()
    # Keep bounded detail snapshots; the account activity remains separate.
    for old in db.scalars(select(DocumentReviewRow).where(
            DocumentReviewRow.owner_id == owner_id, DocumentReviewRow.document_id == document['id'])
            .order_by(DocumentReviewRow.created_at.desc(), DocumentReviewRow.id.desc()).offset(200)):
        db.delete(old)


def document_peers(db, owner_id, case_id):
    return [dict(row.data) for row in db.scalars(select(Artifact).where(
        Artifact.owner_id == owner_id, Artifact.case_id == case_id, Artifact.kind == 'documents'))]


def refresh_case_reviews(db, user, case_id, replacement=None):
    """Recompare both sides of a changed document without a separate commit."""
    rows = list(db.scalars(select(Artifact).where(
        Artifact.owner_id == user.id, Artifact.case_id == case_id, Artifact.kind == 'documents')))
    documents = [dict(row.data) for row in rows if not replacement or row.id != replacement['id']]
    if replacement:
        documents.append(replacement)
    for row in rows:
        if 'scan' in row.data and (not replacement or row.id != replacement['id']):
            review = compare_document(row.data, comparison_profile(db, user, case_id, row.data), documents)
            changed = review['issues'] != (row.data.get('review') or {}).get('issues')
            row.data = {**row.data, 'review': review}
            if changed:
                record_document_review(db, user.id, row.data, 'compare')
    if replacement:
        replacement['review'] = compare_document(replacement, comparison_profile(db, user, case_id, replacement), documents)


@router.get('/procedures')
def procedures():
    return PROCEDURES


@router.get('/legal-sources')
def legal_sources():
    return LEGAL_SOURCES


@router.get('/profile')
def profile(auth=Depends(identity), db=Depends(db_session)):
    return profile_data(db, auth[0])


@router.put('/profile')
def put_profile(body: ProfileInput, auth=Depends(identity), db=Depends(db_session)):
    data = body.model_dump()
    row = db.get(ProfileRow, auth[0].id)
    if row:
        row.data = data
    else:
        db.add(ProfileRow(owner_id=auth[0].id, data=data))
    record_activity(db, auth[0].id, 'profile.updated', 'Actualizaste los datos de tu perfil.')
    # Recompute all reviews; OCR is not called, and no private data leaves the server.
    documents = list(db.scalars(select(Artifact).where(Artifact.owner_id == auth[0].id, Artifact.kind == 'documents')))
    for document in documents:
        if 'scan' in document.data:
            case = db.get(Artifact, document.case_id)
            if document.data.get('example') or (case and case.data.get('procedure_example')):
                continue  # practice has its own reference
            peers = [d.data for d in documents if d.case_id == document.case_id]
            document.data = {**document.data, 'review': compare_document(document.data, data, peers)}
            record_document_review(db, auth[0].id, document.data, 'compare')
    db.commit()
    return data


@router.get('/history')
def history(limit: int = Query(500, ge=1, le=500), before: UUID | None = None,
            case_id: UUID | None = None, category: Category | None = None,
            auth=Depends(identity), db=Depends(db_session)):
    return account_history(db, auth[0].id, limit=limit, before=str(before) if before else None,
                           case_id=str(case_id) if case_id else None, category=category)


@router.get('/documents/{document_id}/reviews')
def document_reviews(document_id: UUID, auth=Depends(identity), db=Depends(db_session)):
    owned(db, str(document_id), auth[0].id, 'documents')
    return [row.data for row in db.scalars(select(DocumentReviewRow).where(
        DocumentReviewRow.owner_id == auth[0].id, DocumentReviewRow.document_id == str(document_id))
        .order_by(DocumentReviewRow.created_at.desc(), DocumentReviewRow.id.desc()).limit(100))]


def perform_scan(image_bytes, mime_type):
    try:
        scan, generation = scan_image(image_bytes, mime_type)
        return {'scan': scan, 'generation': generation, 'text': scan['text'], 'scan_error': None}
    except AIError as error:
        return {'scan': None, 'text': '', 'scan_error': str(error)}


@router.post('/documents/scan', status_code=201)
def scan_document(body: ScanInput, auth=Depends(identity), db=Depends(db_session)):
    if not body.consent:
        raise HTTPException(422, 'Autoriza el envío de esta foto al proveedor de IA antes de analizarla.')
    if any(c in body.name for c in ('/', '\\', '\r', '\n', '\x00')):
        raise HTTPException(422, 'El nombre del archivo no es válido.')
    case = owned(db, str(body.case_id), auth[0].id, 'cases')
    if body.requirement_id and not has_document_requirement(case.data.get('procedure_id'), body.requirement_id):
        raise HTTPException(422, 'El requisito no pertenece al trámite seleccionado.')
    owner_id, token_hash = auth[0].id, auth[1].token_hash
    image_bytes, mime_type = sanitize_image(body.image_data)
    db.rollback()
    result = perform_scan(image_bytes, mime_type)
    user = validate_publication(db, owner_id, token_hash, str(body.case_id), [])
    if body.requirement_id and not has_document_requirement(owned(db, str(body.case_id), owner_id, 'cases').data.get('procedure_id'), body.requirement_id):
        raise HTTPException(409, 'El trámite cambió mientras se leía la foto. Selecciona el requisito de nuevo.')
    document = {'id': str(uuid4()), 'case_id': str(body.case_id), 'name': body.name,
                'size': len(image_bytes), 'mime_type': mime_type, 'kind': body.kind,
                'created_at': datetime.now(timezone.utc).isoformat(), **result}
    if body.requirement_id:
        document['requirement_id'] = body.requirement_id
    refresh_case_reviews(db, user, str(body.case_id), replacement=document)
    record_document_review(db, owner_id, document, 'scan')
    db.add(DocumentFile(document_id=document['id'], owner_id=owner_id, case_id=str(body.case_id), mime_type=mime_type, content=image_bytes))
    return save_artifact(db, document, user, 'documents')


@router.get('/documents/{document_id}/file')
def document_file(document_id: UUID, auth=Depends(identity), db=Depends(db_session)):
    document = owned(db, str(document_id), auth[0].id, 'documents')
    blob = db.get(DocumentFile, str(document_id))
    if blob and blob.owner_id == auth[0].id:
        mime_type, content = blob.mime_type, blob.content
    elif document.data.get('name', '').lower().endswith('.txt'):
        mime_type = 'text/plain'
        content = (document.data.get('original_extraction') or {}).get('text', document.data['text'])
    else:
        raise HTTPException(404, 'El archivo original ya no está disponible.')
    extension = {'application/pdf': 'pdf', 'application/vnd.openxmlformats-officedocument.wordprocessingml.document': 'docx',
                 'image/jpeg': 'jpg', 'image/png': 'png', 'image/webp': 'webp', 'text/plain': 'txt'}.get(mime_type, 'bin')
    # A camera upload may be normalized to JPEG, while its display name still ends in PNG.
    name = PurePosixPath(document.data.get('name', '').replace('\\', '/')).stem
    name = re.sub(r'[\x00-\x1f\x7f]', '', name).strip(' .') or 'documento'
    filename = quote(f'{name}.{extension}', safe='')
    disposition = 'inline' if mime_type.startswith('image/') else 'attachment'
    return Response(content, media_type=mime_type, headers={
        'Content-Disposition': f"{disposition}; filename=\"documento-{document_id}.{extension}\"; filename*=UTF-8''{filename}",
        'Content-Security-Policy': "default-src 'none'; sandbox"})


@router.get('/documents/{document_id}/preview')
def preview_pdf_page(document_id: UUID, page: int = Query(1, ge=1), auth=Depends(identity), db=Depends(db_session)):
    """Render one private PDF page locally, including on browsers without a PDF viewer."""
    from .pdf_preview import render_page

    owned(db, str(document_id), auth[0].id, 'documents')
    blob = db.get(DocumentFile, str(document_id))
    if not blob or blob.owner_id != auth[0].id:
        raise HTTPException(404, 'El archivo original ya no está disponible.')
    if blob.mime_type != 'application/pdf':
        raise HTTPException(415, 'La vista por páginas está disponible para archivos PDF.')
    content = blob.content
    db.rollback()
    image, pages = render_page(content, page)
    return Response(image, media_type='image/png', headers={'X-Page-Count': str(pages)})


@router.post('/documents/{document_id}/reanalyze')
def reanalyze(document_id: UUID, body: ConsentInput, auth=Depends(identity), db=Depends(db_session)):
    if not body.consent:
        raise HTTPException(422, 'Autoriza el envío de esta foto al proveedor de IA antes de analizarla.')
    document = owned(db, str(document_id), auth[0].id, 'documents')
    blob = db.get(DocumentFile, str(document_id))
    if not blob or blob.owner_id != auth[0].id or not blob.mime_type.startswith('image/'):
        raise HTTPException(404, 'No hay una foto guardada para analizar.')
    owner_id, token_hash, case_id = auth[0].id, auth[1].token_hash, document.case_id
    snapshot, image_bytes, mime_type = dict(document.data), blob.content, blob.mime_type
    db.rollback()
    result = perform_scan(image_bytes, mime_type)
    user = validate_publication(db, owner_id, token_hash, case_id, [str(document_id)], expected_documents=[snapshot])
    # Failed retry retains the previous successful extraction and flags the error.
    if result['scan'] is None and (snapshot.get('scan') or snapshot.get('correction')):
        result = {'scan_error': result['scan_error']}
    data = {**owned(db, str(document_id), owner_id, 'documents').data, **result}
    if result.get('scan'):
        data['extraction_revision'] = snapshot.get('extraction_revision', 0) + 1
        data.pop('correction', None)
    if data.get('text') != snapshot.get('text') or data.get('scan') != snapshot.get('scan'):
        invalidate_extraction(db, owner_id, str(document_id))
    refresh_case_reviews(db, user, case_id, replacement=data)
    record_document_review(db, owner_id, data, 'reanalyze')
    return save_artifact(db, data, user, 'documents')


@router.patch('/documents/{document_id}/extraction')
def correct_extraction(document_id: UUID, body: ExtractionInput, auth=Depends(identity), db=Depends(db_session)):
    document = owned(db, str(document_id), auth[0].id, 'documents')
    lock_case(db, document.case_id, auth[0].id)
    document = db.scalar(select(Artifact).where(Artifact.id == str(document_id)).with_for_update().execution_options(populate_existing=True))
    if not document:
        raise HTTPException(404, 'Documento no disponible.')
    previous = dict(document.data)
    # Locators from automatic extraction no longer apply to an edited transcription.
    previous.pop('sections', None)
    if previous.get('extraction_revision', 0) != body.expected_revision:
        raise HTTPException(409, 'La lectura cambió. Cierra el documento y ábrelo de nuevo antes de corregir.')
    if body.fields is not None and not previous.get('scan'):
        raise HTTPException(422, 'Este documento no tiene campos extraídos. Puedes corregir su texto.')
    if any(ord(c) < 32 and c not in '\n\r\t' for c in body.text):
        raise HTTPException(422, 'El texto contiene caracteres no admitidos.')
    now = datetime.now(timezone.utc).isoformat()
    revision = body.expected_revision + 1
    data = {**previous, 'text': body.text, 'extraction_revision': revision,
            'original_extraction': previous.get('original_extraction', {'text': previous.get('text', ''), 'scan': previous.get('scan')}),
            'correction': {'reason': body.reason, 'corrected_at': now, 'revision': revision}}
    if previous.get('scan'):
        data['scan'] = {**previous['scan'], 'text': body.text,
                        **(body.fields.model_dump(exclude_unset=True) if body.fields else {})}
    # TXT uploads previously had no binary row; retain the unedited download.
    if previous['name'].lower().endswith('.txt') and not db.get(DocumentFile, str(document_id)):
        original = data['original_extraction']['text'].encode('utf-8')
        db.add(DocumentFile(document_id=str(document_id), owner_id=auth[0].id,
                            case_id=document.case_id, mime_type='text/plain', content=original))
    invalidate_extraction(db, auth[0].id, str(document_id))
    if data.get('scan') is not None or 'scan' in data:
        refresh_case_reviews(db, auth[0], document.case_id, replacement=data)
    document.data = data
    record_document_review(db, auth[0].id, data, 'correction')
    record_activity(db, auth[0].id, 'document.corrected', f'Corregiste la lectura de un documento. Revisión {revision}.',
                    document.case_id, resource_id=document.id)
    db.commit()
    return data


@router.post('/documents/{document_id}/check')
def check_document(document_id: UUID, auth=Depends(identity), db=Depends(db_session)):
    row = owned(db, str(document_id), auth[0].id, 'documents')
    lock_case(db, row.case_id, auth[0].id)
    row = db.scalar(select(Artifact).where(Artifact.id == str(document_id)).with_for_update().execution_options(populate_existing=True))
    if not row:
        raise HTTPException(404, 'Documento no disponible.')
    data = dict(row.data)
    data['review'] = compare_document(data, comparison_profile(db, auth[0], row.case_id, data), document_peers(db, auth[0].id, row.case_id))
    record_document_review(db, auth[0].id, data, 'compare')
    return save_artifact(db, data, auth[0], 'documents')


@router.put('/cases/{case_id}/documents/{document_id}/inclusion')
def set_procedure_document_inclusion(case_id: UUID, document_id: UUID, body: ProcedureInclusion,
                                     auth=Depends(identity), db=Depends(db_session)):
    owner_id = auth[0].id
    case = lock_case(db, str(case_id), owner_id)
    if not get_procedure(case.data.get('procedure_id')):
        raise HTTPException(422, 'El expediente debe corresponder a un trámite del catálogo.')
    document = db.scalar(select(Artifact).where(
        Artifact.id == str(document_id), Artifact.case_id == case.id, Artifact.owner_id == owner_id,
        Artifact.kind == 'documents').with_for_update().execution_options(populate_existing=True))
    if not document:
        raise HTTPException(404, 'Documento no disponible en este expediente.')
    omitted = not body.included
    if bool(document.data.get('omit_from_procedure')) != omitted:
        document.data = {**document.data, 'omit_from_procedure': omitted}
        action = 'Apartaste un archivo de la revisión.' if omitted else 'Volviste a incluir un archivo en la revisión.'
        record_activity(db, owner_id, 'documents.inclusion', action, case.id, resource_id=document.id)
        db.commit()
    return {'included': body.included}


@router.get('/cases/{case_id}/checklist')
def checklist(case_id: UUID, auth=Depends(identity), db=Depends(db_session)):
    case = owned(db, str(case_id), auth[0].id, 'cases')
    procedure = get_procedure(case.data.get('procedure_id'))
    documents = document_peers(db, auth[0].id, str(case_id))
    practice = bool(case.data.get('procedure_example') or auth[0].password_hash.startswith('!practice:'))
    documents = [d for d in documents if not d.get('omit_from_procedure') and not d.get('draft_source')
                 and not d.get('example') and (practice or not is_sample(d))]
    data = case.data.get('example_profile') if case.data.get('procedure_example') else profile_data(db, auth[0])
    items = []
    for requirement in (procedure or {}).get('requirements', []):
        matching = [d for d in documents if (d.get('requirement_id') == requirement['id'] if d.get('requirement_id')
                    else d.get('kind') in requirement['accepted_kinds'] and (d['kind'] != 'other' or 'scan' in d))]
        # Kind selected by the user is insufficient: a readable consistent scan is needed.
        clean = [d for d in matching if compare_document(d, data, documents)['status'] == 'observed']
        status = 'provided' if clean else 'needs_review' if matching else 'missing'
        items.append({key: requirement[key] for key in ('id', 'label', 'description', 'required')} | {
            'status': status, 'document_ids': [d['id'] for d in matching]})
    missing = sum(i['required'] and i['status'] == 'missing' for i in items)
    review = sum(i['status'] == 'needs_review' for i in items)
    return {'procedure': procedure, 'items': items, 'missing_required': missing, 'needs_review': review,
            'ready': bool(procedure) and not procedure.get('confirmations') and missing == 0 and review == 0,
            'disclaimer': 'Lista de preparación preliminar. Los requisitos pueden depender del caso y la autoridad. Una foto no sustituye originales ni acredita autenticidad; confirma en la fuente oficial antes de presentar.'}
