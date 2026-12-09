"""Local development API. Production controls and full design are tracked in README."""
import hashlib
import os
import re
import secrets
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from datetime import date, datetime, timezone
from threading import Lock
from typing import Literal
from uuid import UUID, uuid4, uuid5

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, EmailStr, Field
from sqlalchemy import JSON, Column, Float, Integer, String, delete, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .database import Base, DATABASE_URL, engine, SessionLocal, database_status
from .ai import AIError, ai_status
from .legal import prepare_answer, prepare_draft, prepare_document_review, prepare_template
from .vector_search import VectorSelectionError
from .chat_examples import EXAMPLES as CHAT_EXAMPLES, router as chat_examples_router
from . import models as _models  # noqa: F401 — registers LegalSource/SourceVersion with Base
from . import pipeline_models as _pipeline_models  # noqa: F401 — registers IngestedDocument
from . import vector_models as _vector_models  # noqa: F401
from .sources import router as sources_router
from .pipeline_routes import router as pipeline_router, MAX_UPLOAD_SIZE, ingest_content
from .activity import account_history
from .records import ActivityResource, DocumentFile, ProfileRow, ActivityRow, DocumentReviewRow, ProcedureReviewRow, record_activity
from .practice_profiles import PROFILES

DEV_PORT_OFFSET = int(os.getenv('JURIDIA_DEV_PORT_OFFSET', '0'))
_local_origins = {
    f'http://{host}:{port}': f'http://{host}:{port + DEV_PORT_OFFSET}'
    for host in ('127.0.0.1', 'localhost') for port in (5173, 8000)
}
_configured_origins = os.getenv('JURIDIA_ALLOWED_ORIGINS', 'http://127.0.0.1:5173,http://localhost:5173,http://127.0.0.1:8000,http://testserver')
# Move only previously allowed loopback origins to this instance's ports.
ALLOWED_ORIGINS = {_local_origins.get(origin.strip(), origin.strip()) for origin in _configured_origins.split(',') if origin.strip()}
SECURE_COOKIE = os.getenv('JURIDIA_SECURE_COOKIES', 'false').lower() == 'true'
COOKIE_NAME = f'juridia_session_{5173 + DEV_PORT_OFFSET}' if DEV_PORT_OFFSET else 'juridia_session'
hasher = PasswordHasher()
dummy_hash = hasher.hash(secrets.token_hex(20))


class UserRow(Base):
    __tablename__ = 'users'
    id = Column(String(36), primary_key=True)
    name = Column(String(100), nullable=False)
    email = Column(String(254), unique=True, nullable=False)
    password_hash = Column(String(255), nullable=False)


class SessionRow(Base):
    __tablename__ = 'sessions'
    token_hash = Column(String(64), primary_key=True)
    user_id = Column(String(36), nullable=False, index=True)
    csrf = Column(String(64), nullable=False)
    # MySQL FLOAT defaults to 32 bits, which rounds Unix timestamps by minutes.
    expires_at = Column(Float(53), nullable=False)


class Artifact(Base):
    __tablename__ = 'artifacts'
    id = Column(String(36), primary_key=True)
    owner_id = Column(String(36), nullable=False, index=True)
    case_id = Column(String(36), nullable=False, index=True)
    kind = Column(String(32), nullable=False)
    data = Column(JSON, nullable=False)


class DraftVersion(Base):
    __tablename__ = 'draft_versions'
    draft_id = Column(String(36), primary_key=True)
    version = Column(Integer, primary_key=True)
    owner_id = Column(String(36), nullable=False, index=True)
    case_id = Column(String(36), nullable=False, index=True)
    data = Column(JSON, nullable=False)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    Base.metadata.create_all(engine)
    yield


app = FastAPI(title='Better Call Saul API', version='0.5.0', lifespan=lifespan)
app.include_router(sources_router)
app.include_router(pipeline_router)
app.include_router(chat_examples_router)
attempts: dict[str, deque] = defaultdict(deque)
attempt_lock = Lock()


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, error: RequestValidationError):
    if request.url.path not in {'/api/auth/login', '/api/auth/register'}:
        return await request_validation_exception_handler(request, error)
    # Authentication validation must not echo passwords or supplied values.
    messages = []
    for issue in error.errors():
        field = issue['loc'][-1] if issue['loc'] else ''
        if field == 'email':
            messages.append('Escribe un correo electrónico válido.')
        elif field == 'password':
            if issue['type'] == 'string_too_long':
                messages.append('La contraseña admite hasta 128 caracteres.')
            elif request.url.path.endswith('/register'):
                messages.append('Para crear una cuenta, usa una contraseña de al menos 12 caracteres.')
            else:
                messages.append('Escribe tu contraseña.')
        elif field == 'name':
            messages.append('Escribe tu nombre (hasta 100 caracteres).')
    detail = ' '.join(dict.fromkeys(messages)) or 'Revisa los campos del formulario e inténtalo de nuevo.'
    return JSONResponse({'detail': detail}, status_code=422)


def forwarded_visit_origin(request: Request, origin: str) -> bool:
    # Codespaces rewrites the browser's Origin and Host to the loopback port.
    # Accept that translation only on this server and for a same-origin browser request.
    public_host = getattr(app.state, 'codespace_host', None)
    return bool(public_host and origin == 'http://localhost:8217'
                and request.client and request.client.host in ('127.0.0.1', '::1')
                and request.headers.get('host') == 'localhost:8217'
                and request.headers.get('x-forwarded-host') == public_host
                and request.headers.get('x-forwarded-proto') == 'https'
                and request.headers.get('sec-fetch-site') == 'same-origin')


@app.middleware('http')
async def security_checks(request: Request, call_next):
    correlation_id = str(uuid4())
    if request.method in {'POST', 'PUT', 'PATCH', 'DELETE'}:
        origin = request.headers.get('origin')
        if origin and origin not in ALLOWED_ORIGINS and not forwarded_visit_origin(request, origin):
            return JSONResponse({'detail': 'Origen no autorizado.', 'code': 'INVALID_ORIGIN', 'request_id': correlation_id}, status_code=403)
        try:
            limit = (MAX_UPLOAD_SIZE + 256 * 1024) if request.url.path == '/api/pipeline/ingest' or request.url.path.endswith('/documents/upload') else (9 if request.url.path == '/api/documents/scan' else 2) * 1024 * 1024
            if int(request.headers.get('content-length', '0')) > limit:
                return JSONResponse({'detail': 'La solicitud supera el tamaño permitido.', 'code': 'TOO_LARGE'}, status_code=413)
        except ValueError:
            return JSONResponse({'detail': 'Solicitud no válida.'}, status_code=400)
        received, chunks = 0, []
        async for chunk in request.stream():
            received += len(chunk)
            if received > limit:
                return JSONResponse({'detail': 'La solicitud supera el tamaño permitido.', 'code': 'TOO_LARGE'}, status_code=413)
            chunks.append(chunk)
        request._body = b''.join(chunks)
        demo_login = request.url.path.startswith('/api/auth/demo-profiles/')
        if demo_login or request.url.path in {'/api/auth/login', '/api/auth/register', '/api/consultations', '/api/drafts/generate', '/api/documents/scan'} or request.url.path.endswith(('/reanalyze', '/documents/upload')):
            bucket = '/api/documents/reanalyze' if request.url.path.endswith('/reanalyze') else '/api/documents/upload' if request.url.path.endswith('/documents/upload') else request.url.path
            if demo_login:
                bucket = '/api/auth/demo-profiles'
            key = f'{request.client.host if request.client else "unknown"}:{bucket}'
            with attempt_lock:
                now = time.monotonic()
                for stale_key in list(attempts):
                    if not attempts[stale_key] or attempts[stale_key][-1] <= now - 60:
                        del attempts[stale_key]
                queue = attempts[key]
                while queue and queue[0] <= now - 60:
                    queue.popleft()
                if len(queue) >= (30 if request.url.path == '/api/consultations' else 10):
                    return JSONResponse({'detail': 'Demasiados intentos. Espera un minuto.'}, status_code=429, headers={'Retry-After': '60'})
                queue.append(now)
    response = await call_next(request)
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['Cache-Control'] = 'no-store'
    response.headers['X-Request-ID'] = correlation_id
    return response


def db_session():
    with SessionLocal() as db:
        yield db


def identity(request: Request, db: Session = Depends(db_session)) -> tuple[UserRow, SessionRow]:
    raw = request.cookies.get(COOKIE_NAME, '')
    session = db.get(SessionRow, hashlib.sha256(raw.encode()).hexdigest()) if raw else None
    if not session or session.expires_at <= time.time():
        raise HTTPException(401, 'Inicia sesión para acceder a tu espacio.')
    user = db.get(UserRow, session.user_id)
    if not user:
        raise HTTPException(401, 'Sesión no disponible.')
    if request.method not in {'GET', 'HEAD', 'OPTIONS'} and not secrets.compare_digest(request.headers.get('x-csrf-token', '').encode('utf-8'), session.csrf.encode('utf-8')):
        raise HTTPException(403, 'La sesión necesita actualizarse. Recarga la página.')
    return user, session


def owned(db: Session, artifact_id: str, owner_id: str, kind: str | None = None) -> Artifact:
    artifact = db.get(Artifact, artifact_id)
    if not artifact or artifact.owner_id != owner_id or (kind and artifact.kind != kind):
        raise HTTPException(404, 'Recurso no disponible.')
    return artifact


def lock_case(db: Session, case_id: str, owner_id: str) -> Artifact:
    row = db.scalar(select(Artifact).where(
        Artifact.id == case_id, Artifact.owner_id == owner_id, Artifact.kind == 'cases'
    ).with_for_update().execution_options(populate_existing=True))
    if not row:
        raise HTTPException(404, 'Recurso no disponible.')
    return row


def save_artifact(db: Session, data: dict, user: UserRow, kind: str):
    old = db.get(Artifact, data['id'])
    if old and (old.owner_id != user.id or old.kind != kind):
        raise HTTPException(404, 'Recurso no disponible.')
    if old:
        if old.case_id != data.get('case_id', data['id']):
            raise HTTPException(409, 'No se puede cambiar el expediente de un recurso existente.')
        if kind == 'drafts':
            # Retain the last pre-history revision of existing installations.
            if not db.get(DraftVersion, (old.id, old.data['version'])):
                db.add(DraftVersion(draft_id=old.id, version=old.data['version'], owner_id=user.id, case_id=old.case_id, data=dict(old.data)))
            result = db.execute(update(Artifact).where(
                Artifact.id == old.id, Artifact.owner_id == user.id,
                Artifact.data['version'].as_integer() == data['version'] - 1,
            ).values(data=data).execution_options(synchronize_session=False))
            if result.rowcount != 1:
                db.rollback()
                raise HTTPException(409, 'El borrador cambió. Recarga antes de guardar otra versión.')
        else:
            old.data = data
    else:
        db.add(Artifact(id=data['id'], owner_id=user.id, case_id=data.get('case_id', data['id']), kind=kind, data=data))
    if kind == 'drafts':
        db.add(DraftVersion(draft_id=data['id'], version=data['version'], owner_id=user.id, case_id=data['case_id'], data=dict(data)))
    labels = {'cases': 'Expediente', 'documents': 'Documento', 'consultations': 'Consulta', 'drafts': 'Borrador'}
    if kind == 'consultations':
        description = 'Revisión de riesgos guardada.' if 'risk_findings' in data else 'Consulta guardada.'
    elif kind == 'documents' and data.get('draft_source'):
        description = f'Archivaste la versión {data["draft_source"]["version"]} de un borrador en Documentos.'
    else:
        description = f'{labels[kind]} {"actualizado" if old else "guardado"}.'
    record_activity(db, user.id, f'{kind}.updated' if old else f'{kind}.created',
                    description, data.get('case_id', data['id']), resource_id=data['id'],
                    category='risk' if kind == 'consultations' and 'risk_findings' in data else None)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, 'El recurso cambió. Recarga antes de guardar.') from None
    return data


class Login(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class Register(Login):
    password: str = Field(min_length=12, max_length=128)
    name: str = Field(min_length=1, max_length=100)


class CaseInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    id: UUID
    name: str = Field(min_length=1, max_length=120)
    country: str = Field(min_length=1, max_length=80)
    region: str = Field(min_length=1, max_length=100)
    locality: str = Field(min_length=1, max_length=100)
    date: date
    matter: str = Field(min_length=1, max_length=100)
    context: str = Field(default='', max_length=5000)
    status: Literal['En preparación', 'En revisión', 'Completado']
    procedure_id: str | None = Field(default=None, max_length=80)


class DocumentInput(BaseModel):
    id: UUID
    case_id: UUID
    name: str = Field(min_length=1, max_length=255)
    size: int = Field(ge=0, le=1024 * 1024)
    text: str = Field(min_length=1, max_length=1024 * 1024)
    created_at: datetime


class QueryInput(BaseModel):
    case_id: UUID | None = None
    conversation_id: UUID | None = None
    question: str = Field(min_length=1, max_length=4000)
    document_ids: list[UUID] = Field(default_factory=list, max_length=20)
    mode: Literal['ai', 'risk', 'document'] = 'ai'
    consent: bool = False
    example_id: str | None = Field(default=None, min_length=1, max_length=64)


class DraftInput(BaseModel):
    id: UUID
    case_id: UUID
    title: str = Field(min_length=1, max_length=300)
    kind: str = Field(min_length=1, max_length=100)
    text: str = Field(min_length=1, max_length=100000)
    original_text: str = Field(min_length=1, max_length=100000)
    version: int = Field(ge=1)
    updated_at: datetime


class GenerateDraftInput(BaseModel):
    case_id: UUID
    kind: str = Field(min_length=1, max_length=100)
    parties: str = Field(default='', max_length=1000)
    terms: str = Field(default='', max_length=10000)
    request_text: str = Field(default='', max_length=2000)
    mode: Literal['ai', 'template'] = 'ai'
    consent: bool = False


def session_data(user: UserRow, csrf: str):
    public = {'name': user.name, 'email': user.email}
    profile_id = user.password_hash.removeprefix('!practice:')
    if profile_id in PROFILES:
        public.update(email='', demo_profile=profile_id)
    return {'user': public, 'csrf': csrf}


def start_session(db: Session, user: UserRow, response: Response):
    raw, csrf = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
    db.execute(delete(SessionRow).where(SessionRow.expires_at <= time.time()))
    db.add(SessionRow(token_hash=hashlib.sha256(raw.encode()).hexdigest(), user_id=user.id, csrf=csrf, expires_at=time.time() + 43200))
    db.commit()
    response.set_cookie(COOKIE_NAME, raw, httponly=True, secure=SECURE_COOKIE, samesite='strict', max_age=43200, path='/api')
    return session_data(user, csrf)


@app.get('/api/health')
def health():
    database = database_status()
    ai = ai_status()
    mode = 'shared-demo' if getattr(app.state, 'shared_demo', False) else 'local'
    return {'status': 'ok' if database['connected'] and ai['available'] else 'degraded', 'version': app.version, 'mode': mode, 'database': database, 'ai': ai, 'generation_enabled': ai['available'], 'legal_corpus_ready': True, 'legal_scope': 'Catálogo inicial de México: resúmenes orientativos y fuentes oficiales, sin corpus completo.'}


@app.post('/api/auth/register', status_code=201)
def register(body: Register, response: Response, db: Session = Depends(db_session)):
    if getattr(app.state, 'shared_demo', False):
        raise HTTPException(403, 'Para esta demostración usa la cuenta de visita.')
    if not body.name.strip():
        raise HTTPException(422, 'Escribe tu nombre.')
    user = UserRow(id=str(uuid4()), name=body.name.strip(), email=str(body.email).lower(), password_hash=hasher.hash(body.password))
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, 'No se pudo crear la cuenta con esos datos.') from None
    return start_session(db, user, response)


@app.post('/api/auth/login')
def login(body: Login, response: Response, db: Session = Depends(db_session)):
    user = db.scalar(select(UserRow).where(UserRow.email == str(body.email).lower()))
    try:
        hasher.verify(user.password_hash if user else dummy_hash, body.password)
    except (VerificationError, InvalidHashError):
        raise HTTPException(401, 'Correo o contraseña incorrectos.') from None
    if not user:
        raise HTTPException(401, 'Correo o contraseña incorrectos.')
    return start_session(db, user, response)


@app.get('/api/auth/me')
def me(auth=Depends(identity)):
    user, session = auth
    return session_data(user, session.csrf)


@app.post('/api/auth/logout', status_code=204)
def logout(response: Response, auth=Depends(identity), db: Session = Depends(db_session)):
    db.delete(auth[1]); db.commit()
    response.delete_cookie(COOKIE_NAME, path='/api', secure=SECURE_COOKIE, httponly=True, samesite='strict')


@app.get('/api/workspace')
def workspace(auth=Depends(identity), db: Session = Depends(db_session)):
    result = {'cases': [], 'documents': [], 'consultations': [], 'drafts': [], 'tasks': []}
    for artifact in db.scalars(select(Artifact).where(Artifact.owner_id == auth[0].id)):
        result[artifact.kind].append(artifact.data)
    for kind, field in [('documents', 'created_at'), ('consultations', 'created_at'), ('drafts', 'updated_at')]:
        result[kind].sort(key=lambda item: item.get(field, ''), reverse=True)
    return result


@app.get('/api/workspace/export')
def export_workspace(auth=Depends(identity), db: Session = Depends(db_session)):
    from .procedure_readiness import current_report
    result = workspace(auth, db)
    revisions = {(row.draft_id, row.version): row.data for row in db.scalars(
        select(DraftVersion).where(DraftVersion.owner_id == auth[0].id))}
    for draft in result['drafts']:
        revisions[(draft['id'], draft['version'])] = draft
    profile = db.get(ProfileRow, auth[0].id)
    history = account_history(db, auth[0].id)
    reviews = [row.data for row in db.scalars(select(DocumentReviewRow).where(DocumentReviewRow.owner_id == auth[0].id))]
    reports = []
    for case, saved in db.execute(select(Artifact, ProcedureReviewRow).join(
            ProcedureReviewRow, ProcedureReviewRow.case_id == Artifact.id).where(Artifact.owner_id == auth[0].id, Artifact.kind == 'cases')):
        report = current_report(db, auth[0], case.data, saved)
        if report:
            reports.append(report)
    return {**result, 'draft_versions': list(revisions.values()), 'profile': profile.data if profile else {}, 'history': history,
            'document_reviews': reviews, 'procedure_reviews': reports,
            'files_note': 'Las fotos se descargan individualmente desde Documentos; no se incluyen los binarios en este JSON.'}


@app.put('/api/cases/{case_id}')
def put_case(case_id: UUID, body: CaseInput, auth=Depends(identity), db: Session = Depends(db_session)):
    if case_id != body.id:
        raise HTTPException(422, 'Identificador inconsistente.')
    from .catalog import get_procedure
    if body.country.casefold() not in {'méxico', 'mexico'}:
        raise HTTPException(422, 'Esta versión cubre únicamente México.')
    if body.procedure_id and not get_procedure(body.procedure_id):
        raise HTTPException(422, 'Selecciona un trámite del catálogo.')
    data = body.model_dump(mode='json')
    previous = db.get(Artifact, str(case_id))
    if previous:
        previous = lock_case(db, str(case_id), auth[0].id)
        # Server-owned fixture metadata cannot be forged or erased by editing a case.
        if previous.data.get('procedure_example') and previous.data.get('procedure_id') != data.get('procedure_id'):
            raise HTTPException(422, 'Un expediente de práctica conserva su trámite original.')
        for key in ('example_kit', 'example_profile', 'procedure_example'):
            if key in previous.data:
                data[key] = previous.data[key]
    return save_artifact(db, data, auth[0], 'cases')


@app.delete('/api/cases/{case_id}', status_code=204)
def delete_case(case_id: UUID, auth=Depends(identity), db: Session = Depends(db_session)):
    lock_case(db, str(case_id), auth[0].id)
    from .vector_search import delete_case_vectors
    delete_case_vectors(db, auth[0].id, str(case_id))
    document_ids = select(Artifact.id).where(Artifact.owner_id == auth[0].id, Artifact.case_id == str(case_id), Artifact.kind == 'documents')
    db.execute(delete(_pipeline_models.IngestedDocument).where(_pipeline_models.IngestedDocument.owner_id == auth[0].id, _pipeline_models.IngestedDocument.id.in_(document_ids)))
    db.execute(delete(DraftVersion).where(DraftVersion.owner_id == auth[0].id, DraftVersion.case_id == str(case_id)))
    db.execute(delete(DocumentFile).where(DocumentFile.owner_id == auth[0].id, DocumentFile.case_id == str(case_id)))
    db.execute(delete(DocumentReviewRow).where(DocumentReviewRow.owner_id == auth[0].id, DocumentReviewRow.case_id == str(case_id)))
    db.execute(delete(ProcedureReviewRow).where(ProcedureReviewRow.case_id == str(case_id)))
    case_events = select(ActivityRow.id).where(ActivityRow.owner_id == auth[0].id, ActivityRow.case_id == str(case_id))
    db.execute(delete(ActivityResource).where(ActivityResource.activity_id.in_(case_events)))
    db.execute(delete(ActivityRow).where(ActivityRow.owner_id == auth[0].id, ActivityRow.case_id == str(case_id)))
    db.execute(delete(Artifact).where(Artifact.owner_id == auth[0].id, Artifact.case_id == str(case_id)))
    record_activity(db, auth[0].id, 'cases.deleted', 'Eliminaste un expediente y su contenido.')
    db.commit()


@app.post('/api/documents', status_code=201)
def post_document(body: DocumentInput, auth=Depends(identity), db: Session = Depends(db_session)):
    lock_case(db, str(body.case_id), auth[0].id)
    if not body.name.lower().endswith('.txt') or any(c in body.name for c in ('/', '\\')) or not body.text.strip() or re.search(r'[\x00-\x08\x0e-\x1f]', body.text):
        raise HTTPException(415, 'Solo se admiten documentos TXT legibles en esta versión.')
    actual_size = len(body.text.encode('utf-8'))
    if actual_size > 1024 * 1024:
        raise HTTPException(413, 'El documento supera el límite de 1 MB.')
    if db.get(Artifact, str(body.id)):
        owned(db, str(body.id), auth[0].id, 'documents')
        raise HTTPException(409, 'El documento ya existe. Crea uno nuevo para conservar la trazabilidad.')
    data = body.model_dump(mode='json')
    data.update(size=actual_size, created_at=datetime.now(timezone.utc).isoformat())
    return save_artifact(db, data, auth[0], 'documents')


@app.delete('/api/documents/{document_id}', status_code=204)
def delete_document(document_id: UUID, auth=Depends(identity), db: Session = Depends(db_session)):
    document = owned(db, str(document_id), auth[0].id, 'documents')
    lock_case(db, document.case_id, auth[0].id)
    from .vector_search import delete_document_vectors
    delete_document_vectors(db, auth[0].id, [str(document_id)])
    db.execute(delete(_pipeline_models.IngestedDocument).where(_pipeline_models.IngestedDocument.id == str(document_id), _pipeline_models.IngestedDocument.owner_id == auth[0].id))
    # Invalidate entire dependent answers, including their copied passages.
    for consultation in db.scalars(select(Artifact).where(Artifact.owner_id == auth[0].id, Artifact.kind == 'consultations')):
        if str(document_id) in consultation.data.get('input_document_ids', []) or any(c['document_id'] == str(document_id) for c in consultation.data.get('citations', [])):
            db.delete(consultation)
    db.execute(delete(DocumentFile).where(DocumentFile.document_id == str(document_id), DocumentFile.owner_id == auth[0].id))
    db.execute(delete(DocumentReviewRow).where(DocumentReviewRow.document_id == str(document_id), DocumentReviewRow.owner_id == auth[0].id))
    db.execute(delete(ProcedureReviewRow).where(ProcedureReviewRow.case_id == document.case_id))
    record_activity(db, auth[0].id, 'documents.deleted', 'Eliminaste un documento y sus consultas dependientes.', document.case_id)
    case_id = document.case_id
    db.delete(document)
    from .workflows import refresh_case_reviews
    refresh_case_reviews(db, auth[0], case_id)
    db.commit()


@app.post('/api/cases/{case_id}/documents/upload', status_code=201)
async def upload_document(case_id: UUID, name: str, request: Request, auth=Depends(identity), db=Depends(db_session)):
    owned(db, str(case_id), auth[0].id, 'cases')
    result = await ingest_content(await request.body(), name, case_id, None, request, db, auth[0])
    return result['workspace_document']


def general_chat_context():
    return {'id': '', 'name': 'Chat general', 'country': '', 'region': '', 'locality': '',
            'date': '', 'matter': '', 'context': '', 'status': 'En preparación'}


@app.post('/api/consultations', status_code=201)
def consult(body: QueryInput, auth=Depends(identity), db: Session = Depends(db_session)):
    require_cloud_consent(body.mode != 'document', body.consent)
    example = CHAT_EXAMPLES.get(body.example_id)
    if body.example_id and example is None:
        raise HTTPException(422, 'El ejemplo seleccionado no existe.')
    if example and (body.case_id or body.document_ids or body.mode == 'document'):
        raise HTTPException(422, 'Los ejemplos se consultan en un chat propio con los datos de práctica.')
    context = owned(db, str(body.case_id), auth[0].id, 'cases') if body.case_id else None
    if not body.question.strip():
        raise HTTPException(422, 'Escribe una consulta.')
    documents = [owned(db, str(doc_id), auth[0].id, 'documents') for doc_id in dict.fromkeys(body.document_ids)]
    if any(d.case_id != str(body.case_id) for d in documents):
        raise HTTPException(404, 'Recurso no disponible.')
    owner_id, token_hash = auth[0].id, auth[1].token_hash
    context_snapshot = dict(context.data) if context else general_chat_context()
    if example and example.procedure_id:
        context_snapshot['procedure_id'] = example.procedure_id
    conversation_id = str(body.conversation_id) if body.conversation_id else str(uuid4())
    previous = [dict(row.data) for row in db.scalars(select(Artifact).where(
        Artifact.owner_id == owner_id, Artifact.kind == 'consultations', Artifact.case_id == context_snapshot['id']))
        if row.data.get('conversation_id') == conversation_id and (row.data.get('generation') or row.data.get('is_demo_script'))
        and row.data.get('example_id') == body.example_id]
    previous.sort(key=lambda item: item['created_at'])
    # Old document claims are included only when their source documents are selected again.
    selected_ids = {str(value) for value in body.document_ids}
    history = []
    for item in previous[-4:]:
        if set(item.get('input_document_ids', [])).issubset(selected_ids):
            summary = [item['answer'], *(f['title'] + '. ' + f['exposure'] + ' ' + f['mitigation'] for f in item.get('risk_findings', []))]
            history.append({'question': item['question'][:1000], 'answer': '\n'.join(summary)[:1500]})
    document_snapshots = [dict(d.data) for d in documents]
    # Do not hold a MySQL transaction open while cloud inference is running.
    db.rollback()
    try:
        if body.mode == 'document':
            answer = prepare_document_review(body.question.strip(), context_snapshot, document_snapshots)
        else:
            answer = prepare_answer(body.question.strip(), context_snapshot, document_snapshots, history,
                                    owner_id=owner_id, consent=body.consent, risk_review=body.mode == 'risk', example=example)
        answer['conversation_id'] = conversation_id
        if example:
            answer['example_id'] = example.id
    except VectorSelectionError as error:
        raise HTTPException(409, str(error)) from None
    except AIError as error:
        raise HTTPException(503, str(error)) from None
    user = validate_publication(db, owner_id, token_hash, context_snapshot['id'],
                                [d['id'] for d in document_snapshots], expected_documents=document_snapshots,
                                expected_case=context_snapshot if body.case_id else None)
    return save_artifact(db, answer, user, 'consultations')


def validate_publication(db: Session, owner_id: str, token_hash: str, case_id: str, document_ids: list[str],
                         expected_documents: list[dict] | None = None, *, expected_case: dict | None = None) -> UserRow:
    """Recheck fresh rows; deletion/revocation during inference invalidates output."""
    db.rollback()
    session = db.scalar(select(SessionRow).where(SessionRow.token_hash == token_hash).with_for_update())
    if not session or session.user_id != owner_id or session.expires_at <= time.time():
        raise HTTPException(401, 'La sesión terminó durante la generación. Inicia sesión otra vez.')
    user = db.get(UserRow, owner_id)
    if not user:
        raise HTTPException(401, 'Sesión no disponible.')
    expected = {d['id']: d for d in expected_documents or []}
    for artifact_id in ([case_id] if case_id else []) + sorted(set(document_ids)):
        current = db.scalar(select(Artifact).where(Artifact.id == artifact_id).with_for_update().execution_options(populate_existing=True))
        if not current or current.owner_id != owner_id or current.case_id != case_id:
            raise HTTPException(409, 'El expediente o sus documentos cambiaron durante la generación. La respuesta no se ha guardado.')
        if artifact_id == case_id and expected_case is not None and current.data != expected_case:
            raise HTTPException(409, 'El expediente cambió mientras se preparaba la respuesta. Vuelve a solicitarla con los datos actualizados.')
        snapshot = expected.get(artifact_id)
        if snapshot and any(current.data.get(key) != snapshot.get(key) for key in ('text', 'generation', 'extraction_revision')):
            raise HTTPException(409, 'La lectura de un documento cambió durante la generación. Vuelve a consultar con los datos actualizados.')
    return user


@app.post('/api/drafts/generate', status_code=201)
def generate_draft(body: GenerateDraftInput, auth=Depends(identity), db: Session = Depends(db_session)):
    require_cloud_consent(body.mode == 'ai', body.consent)
    context = owned(db, str(body.case_id), auth[0].id, 'cases')
    owner_id, token_hash, snapshot = auth[0].id, auth[1].token_hash, dict(context.data)
    db.rollback()
    try:
        prepare = prepare_draft if body.mode == 'ai' else prepare_template
        draft = prepare(snapshot, body.kind, body.parties, body.terms, body.request_text)
    except AIError as error:
        raise HTTPException(503, str(error)) from None
    user = validate_publication(db, owner_id, token_hash, str(body.case_id), [], expected_case=snapshot)
    return save_artifact(db, draft, user, 'drafts')


@app.put('/api/drafts/{draft_id}')
def put_draft(draft_id: UUID, body: DraftInput, auth=Depends(identity), db: Session = Depends(db_session)):
    if draft_id != body.id:
        raise HTTPException(422, 'Identificador inconsistente.')
    lock_case(db, str(body.case_id), auth[0].id)
    previous = db.scalar(select(Artifact).where(Artifact.id == str(draft_id)).with_for_update())
    data = body.model_dump(mode='json')
    if previous:
        owned(db, str(draft_id), auth[0].id, 'drafts')
        if body.version != previous.data['version'] + 1:
            raise HTTPException(409, 'El borrador cambió. Recarga antes de guardar otra versión.')
        data['original_text'] = previous.data['original_text']
        if 'generation' in previous.data:
            data['generation'] = previous.data['generation']
    else:
        if body.version != 1:
            raise HTTPException(409, 'Este borrador ya no está disponible. Actualiza la lista de borradores.')
        data['original_text'] = body.text
    data['updated_at'] = datetime.now(timezone.utc).isoformat()
    return save_artifact(db, data, auth[0], 'drafts')


@app.get('/api/drafts/{draft_id}/versions')
def draft_versions(draft_id: UUID, auth=Depends(identity), db: Session = Depends(db_session)):
    current = owned(db, str(draft_id), auth[0].id, 'drafts')
    versions = {row.version: row.data for row in db.scalars(select(DraftVersion).where(
        DraftVersion.draft_id == str(draft_id), DraftVersion.owner_id == auth[0].id))}
    versions[current.data['version']] = current.data
    return [versions[v] for v in sorted(versions, reverse=True)]


@app.put('/api/drafts/{draft_id}/versions/{version}/document')
def file_draft_version(draft_id: UUID, version: int, auth=Depends(identity), db: Session = Depends(db_session)):
    user = auth[0]
    draft = owned(db, str(draft_id), user.id, 'drafts')
    case = lock_case(db, draft.case_id, user.id)
    draft = db.scalar(select(Artifact).where(Artifact.id == str(draft_id), Artifact.owner_id == user.id,
                      Artifact.kind == 'drafts').with_for_update().execution_options(populate_existing=True))
    if not draft:
        raise HTTPException(404, 'El borrador ya no está disponible.')
    source = draft.data
    if version != source['version']:
        saved = db.get(DraftVersion, (draft.id, version))
        if not saved or saved.owner_id != user.id or saved.case_id != draft.case_id:
            raise HTTPException(404, 'La versión del borrador no está disponible.')
        source = saved.data
    content = source['text'].encode('utf-8')
    digest = hashlib.sha256(content).hexdigest()
    identifier = str(uuid5(draft_id, f'{user.id}/{draft.case_id}/{version}/{digest}'))
    origin = {'id': draft.id, 'version': version}
    existing = db.scalar(select(Artifact).where(Artifact.id == identifier).with_for_update())
    if existing:
        if (existing.owner_id != user.id or existing.case_id != draft.case_id or existing.kind != 'documents'
                or existing.data.get('draft_source') != origin):
            raise HTTPException(409, 'No se pudo identificar la copia. Actualiza el expediente antes de reintentar.')
        return existing.data
    title = re.sub(r'[<>:"/\\|?*\x00-\x1f]', ' ', source['title']).strip(' .') or 'Escrito'
    document = {'id': identifier, 'case_id': draft.case_id, 'name': f'{title[:200]} · v{version}.txt',
                'created_at': datetime.now(timezone.utc).isoformat(), 'kind': 'other',
                'mime_type': 'text/plain', 'size': len(content), 'text': source['text'], 'draft_source': origin}
    if case.data.get('procedure_example') or case.data.get('example_kit') or user.password_hash.startswith('!practice:'):
        document['procedure_sample'] = True
    return save_artifact(db, document, user, 'documents')


@app.delete('/api/drafts/{draft_id}', status_code=204)
def delete_draft(draft_id: UUID, auth=Depends(identity), db: Session = Depends(db_session)):
    draft = db.scalar(select(Artifact).where(
        Artifact.id == str(draft_id), Artifact.owner_id == auth[0].id, Artifact.kind == 'drafts').with_for_update())
    if not draft:
        raise HTTPException(404, 'Recurso no disponible.')
    db.execute(delete(DraftVersion).where(DraftVersion.draft_id == str(draft_id), DraftVersion.owner_id == auth[0].id))
    record_activity(db, auth[0].id, 'drafts.deleted', 'Eliminaste un borrador y sus versiones.', draft.case_id)
    db.delete(draft); db.commit()


def require_cloud_consent(uses_ai: bool, consent: bool):
    provider = os.getenv('JURIDIA_AI_PROVIDER', 'gemini').strip().lower()
    if uses_ai and provider in {'openai', 'gemini'} and not consent:
        label = 'Gemini (Google)' if provider == 'gemini' else 'OpenAI'
        raise HTTPException(422, f'Autoriza el envío de la consulta y su contexto a {label} antes de continuar.')


# Imported after shared auth and artifact helpers to keep one canonical ORM model.
from .workflows import router as workflows_router  # noqa: E402
app.include_router(workflows_router)
from .vector_routes import router as vector_router  # noqa: E402
app.include_router(vector_router)
from .case_tasks import router as tasks_router  # noqa: E402
app.include_router(tasks_router)
from .examples import router as examples_router  # noqa: E402
app.include_router(examples_router)
from .practice_routes import router as practice_router  # noqa: E402
app.include_router(practice_router)
from .account_history_examples import router as history_examples_router  # noqa: E402
app.include_router(history_examples_router)
from .procedure_readiness import router as readiness_router  # noqa: E402
app.include_router(readiness_router)
from .procedure_examples import router as procedure_examples_router  # noqa: E402
app.include_router(procedure_examples_router)
