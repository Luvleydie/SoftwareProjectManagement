"""Reusable private dossiers with fictional, downloadable documents for the catalogue."""
from datetime import date, datetime, timezone
from uuid import NAMESPACE_URL, uuid4, uuid5

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.exc import IntegrityError

from .catalog import get_procedure
from .main import Artifact, db_session, identity
from .records import DocumentFile, record_activity


router = APIRouter(prefix='/api/procedures', tags=['ejemplos'])
PROFILE = {'full_name': 'Ana López García', 'curp': 'LOGA900101MDFPRN09', 'birth_date': '1990-01-01',
           'address': 'Calle de Práctica 23', 'state': 'Durango', 'phone': ''}
IDENTITY = 'Titular: Ana López García. CURP: LOGA900101MDFPRN09. Nacimiento: 1990-01-01.'
SAMPLES = {
    'curp-correccion': ('Corrección del apellido en la CURP',
        'Ana reúne su acta y su identificación para solicitar la corrección de una transcripción de su apellido.',
        [('acta', 'birth_certificate', 'acta-de-nacimiento.txt', 'Acta de nacimiento. ' + IDENTITY + ' Registro de nacimiento: Durango, Durango.'),
         ('identificacion', 'identification', 'identificacion-vigente.txt', 'Identificación oficial con fotografía. ' + IDENTITY + ' Vigencia hasta el 31 de diciembre de 2099.')]),
    'acta-nacimiento': ('Solicitar una copia de acta', 'Ana tiene sus datos de búsqueda y va a solicitar otra copia digital.',
        [('curp-apoyo', 'curp', 'constancia-curp.txt', 'Constancia de CURP. ' + IDENTITY + ' Lugar de nacimiento: Durango, Durango.')]),
    'queja-profeco': ('La cafetera de Casa Fresno', 'Ana compara un cobro de $650 con el precio exhibido de $500. Le falta preparar la solicitud de queja.',
        [('identificacion', 'identification', 'identificacion-vigente.txt', 'Identificación oficial con fotografía. ' + IDENTITY + ' Vigencia hasta el 31 de diciembre de 2099.'),
         ('consumo', 'receipt', 'ticket-de-la-cafetera.txt', 'Ticket CF-014. Tienda ficticia Casa Fresno. Una cafetera Brisa B2. Precio exhibido: $500 MXN. Total cobrado: $650 MXN. Fecha de compra: 8 de diciembre de 2026.')]),
}


def existing_example(row, owner_id, slug):
    if row.owner_id != owner_id or row.kind != 'cases' or not row.data.get('procedure_example') or row.data.get('procedure_id') != slug:
        raise HTTPException(409, 'No se pudo abrir la práctica.')
    return {'case_id': row.id, 'created': False}


@router.post('/{slug}/example')
def open_procedure_example(slug: str, auth=Depends(identity), db=Depends(db_session)):
    procedure = get_procedure(slug)
    if not procedure or slug not in SAMPLES:
        raise HTTPException(404, 'No existe esta práctica.')
    owner_id = auth[0].id
    case_id = str(uuid5(NAMESPACE_URL, f'better-call-saul:procedure-sample:{owner_id}:{slug}'))
    existing = db.get(Artifact, case_id)
    if existing:
        return existing_example(existing, owner_id, slug)
    title, context, files = SAMPLES[slug]
    case = {'id': case_id, 'name': 'Práctica · ' + title, 'country': 'México', 'region': 'Durango',
            'locality': 'Durango', 'date': date.today().isoformat(), 'matter': procedure['matter'],
            'context': context, 'status': 'En preparación', 'procedure_id': slug,
            'procedure_example': True, 'example_profile': PROFILE}
    db.add(Artifact(id=case_id, owner_id=owner_id, case_id=case_id, kind='cases', data=case))
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        winner = db.get(Artifact, case_id)
        if winner is None:
            raise
        return existing_example(winner, owner_id, slug)
    record_activity(db, owner_id, 'cases.created', 'Abriste la práctica «' + title + '».', case_id, resource_id=case_id)
    for req, kind, name, body in files:
        text = 'DOCUMENTO DE PRÁCTICA · DATOS FICTICIOS · SIN VALIDEZ OFICIAL\n\n' + body
        content = text.encode('utf-8')
        identifier = str(uuid4())
        document = {'id': identifier, 'case_id': case_id, 'name': name, 'kind': kind, 'procedure_sample': True,
                    'requirement_id': req, 'text': text, 'mime_type': 'text/plain', 'size': len(content),
                    'created_at': datetime.now(timezone.utc).isoformat()}
        db.add(Artifact(id=identifier, owner_id=owner_id, case_id=case_id, kind='documents', data=document))
        db.add(DocumentFile(document_id=identifier, owner_id=owner_id, case_id=case_id, mime_type='text/plain', content=content))
        record_activity(db, owner_id, 'documents.created', 'Archivo de práctica: ' + name, case_id, resource_id=identifier)
    db.commit()
    return {'case_id': case_id, 'created': True}
