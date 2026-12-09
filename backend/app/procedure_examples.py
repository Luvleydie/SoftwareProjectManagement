"""Reusable private dossiers with fictional, downloadable documents for the catalogue."""
from datetime import date, datetime, timezone
from typing import Literal
from uuid import NAMESPACE_URL, UUID, uuid4, uuid5

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from .catalog import get_procedure
from .main import Artifact, db_session, identity, lock_case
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


class PracticeIdentityChoice(BaseModel):
    model_config = ConfigDict(extra='forbid')
    scenario: Literal['matching', 'mismatch', 'expired']


def practice_identity_pdf(scenario):
    import pymupdf

    name = 'Ana López Garza' if scenario == 'mismatch' else PROFILE['full_name']
    expiry = '31 de diciembre de 2020' if scenario == 'expired' else '31 de diciembre de 2099'
    with pymupdf.open() as pdf:
        page = pdf.new_page(width=440, height=360)
        page.draw_rect((0, 0, 440, 54), color=None, fill=(.38, .07, .07))
        page.insert_text((24, 33), 'DOCUMENTO DE PRÁCTICA · DATOS FICTICIOS', fontsize=13,
                         fontname='hebo', color=(1, .94, .72))
        page.insert_text((24, 90), 'Identificación oficial con fotografía', fontsize=21, fontname='hebo')
        for index, (field, value) in enumerate([
            ('Nombre', name), ('CURP', PROFILE['curp']), ('Fecha de nacimiento', PROFILE['birth_date']),
            ('Vigencia hasta', expiry),
        ]):
            page.insert_text((24, 132 + 42 * index), field + ':', fontsize=10)
            page.insert_text((162, 132 + 42 * index), value, fontsize=13, fontname='hebo')
        page.insert_text((24, 323), 'Ficha de identificación simulada para el ejercicio de CURP. Sin validez oficial.', fontsize=10)
        return pdf.tobytes(deflate=True), page.get_text(sort=True)


@router.put('/curp-correccion/example/{case_id}/identification')
def choose_practice_identity(case_id: UUID, body: PracticeIdentityChoice, auth=Depends(identity), db=Depends(db_session)):
    owner_id = auth[0].id
    case = lock_case(db, str(case_id), owner_id)
    if not case.data.get('procedure_example') or case.data.get('procedure_id') != 'curp-correccion':
        raise HTTPException(422, 'Este ejercicio solo está disponible en la práctica de corrección de CURP.')
    variants = {}
    for row in db.scalars(select(Artifact).where(Artifact.owner_id == owner_id, Artifact.case_id == case.id,
                                                 Artifact.kind == 'documents').with_for_update()):
        if not row.data.get('procedure_sample') or row.data.get('requirement_id') != 'identificacion':
            continue
        variant = row.data.get('identity_scenario')
        if not variant and row.data.get('name') == 'identificacion-vigente.txt':
            variant = 'matching'  # Original exercise in existing accounts.
        if variant:
            variants[variant] = row
    changed = False
    for variant, row in variants.items():
        omit = variant != body.scenario
        if bool(row.data.get('omit_from_procedure')) != omit:
            row.data = {**row.data, 'omit_from_procedure': omit}
            changed = True
    selected = variants.get(body.scenario)
    if not selected:
        content, text = practice_identity_pdf(body.scenario)
        slug = {'matching': 'vigente', 'mismatch': 'apellido-distinto', 'expired': 'vencida'}[body.scenario]
        identifier = str(uuid4())
        data = {'id': identifier, 'case_id': case.id, 'name': f'identificacion-{slug}.pdf',
                'kind': 'identification', 'procedure_sample': True, 'identity_scenario': body.scenario,
                'requirement_id': 'identificacion', 'text': text, 'mime_type': 'application/pdf',
                'size': len(content), 'created_at': datetime.now(timezone.utc).isoformat()}
        selected = Artifact(id=identifier, owner_id=owner_id, case_id=case.id, kind='documents', data=data)
        db.add(selected)
        db.add(DocumentFile(document_id=identifier, owner_id=owner_id, case_id=case.id,
                            mime_type='application/pdf', content=content))
        changed = True
    if changed:
        record_activity(db, owner_id, 'documents.inclusion', 'Elegiste el archivo de práctica ' + selected.data['name'],
                        case.id, resource_id=selected.id)
        db.commit()
    return {'document_id': selected.id}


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
        if slug == 'curp-correccion' and req == 'identificacion':
            document['identity_scenario'] = 'matching'
        db.add(Artifact(id=identifier, owner_id=owner_id, case_id=case_id, kind='documents', data=document))
        db.add(DocumentFile(document_id=identifier, owner_id=owner_id, case_id=case_id, mime_type='text/plain', content=content))
        record_activity(db, owner_id, 'documents.created', 'Archivo de práctica: ' + name, case_id, resource_id=identifier)
    db.commit()
    return {'case_id': case_id, 'created': True}
