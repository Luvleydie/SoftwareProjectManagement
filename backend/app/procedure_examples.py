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
from .practice_papers import Paper, paper_fields, render_paper, upgrade_plain_paper
from .records import DocumentFile, record_activity


router = APIRouter(prefix='/api/procedures', tags=['ejemplos'])
PROFILE = {'full_name': 'Ana López García', 'curp': 'LOGA900101MDFPRN09', 'birth_date': '1990-01-01',
           'address': 'Calle de Práctica 23', 'state': 'Durango', 'phone': ''}
IDENTITY = 'Titular: Ana López García. CURP: LOGA900101MDFPRN09. Nacimiento: 1990-01-01.'
SAMPLES = {
    'curp-correccion': ('Corrección del apellido en la CURP',
        'Ana reúne su acta y su identificación para solicitar la corrección de una transcripción de su apellido.',
        [('acta-de-nacimiento.txt', 'Acta de nacimiento. ' + IDENTITY + ' Registro de nacimiento: Durango, Durango.'),
         ('identificacion-vigente.txt', 'Identificación oficial con fotografía. ' + IDENTITY + ' Vigencia hasta el 31 de diciembre de 2099.')]),
    'acta-nacimiento': ('Solicitar una copia de acta', 'Ana tiene sus datos de búsqueda y va a solicitar otra copia digital.',
        [('constancia-curp.txt', 'Constancia de CURP. ' + IDENTITY + ' Lugar de nacimiento: Durango, Durango.')]),
    'queja-profeco': ('La cafetera de Casa Fresno', 'Ana compara un cobro de $650 con el precio exhibido de $500. Le falta preparar la solicitud de queja.',
        [('identificacion-vigente.txt', 'Identificación oficial con fotografía. ' + IDENTITY + ' Vigencia hasta el 31 de diciembre de 2099.'),
         ('ticket-de-la-cafetera.txt', 'Ticket CF-014. Tienda ficticia Casa Fresno. Una cafetera Brisa B2. Precio exhibido: $500 MXN. Total cobrado: $650 MXN. Fecha de compra: 8 de diciembre de 2026.')]),
}

PAPERS = {
    'acta-de-nacimiento.txt': Paper('acta-de-nacimiento.pdf', 'Acta de nacimiento', 'birth_certificate', 'acta',
        (('Persona registrada', PROFILE['full_name']), ('Nacimiento', '1 de enero de 1990'), ('Municipio y entidad', 'Durango, Durango'))),
    'identificacion-vigente.txt': Paper('identificacion-vigente.pdf', 'Identificación de práctica', 'identification', 'identificacion',
        (('Titular', PROFILE['full_name']), ('CURP de ejercicio', PROFILE['curp']), ('Nacimiento', PROFILE['birth_date']), ('Vigencia', '31/12/2099'))),
    'constancia-curp.txt': Paper('constancia-curp.pdf', 'Constancia de CURP', 'curp', 'curp-apoyo',
        (('Titular', PROFILE['full_name']), ('CURP de ejercicio', PROFILE['curp']), ('Nacimiento', PROFILE['birth_date']))),
    'ticket-de-la-cafetera.txt': Paper('ticket-de-la-cafetera.pdf', 'Ticket de compra', 'receipt', 'consumo',
        (('Folio', 'CF-014 · Casa Fresno'), ('Producto', 'Cafetera Brisa B2'), ('Precio exhibido', '$500 MXN'), ('Total cobrado', '$650 MXN'))),
}


class PracticeIdentityChoice(BaseModel):
    model_config = ConfigDict(extra='forbid')
    scenario: Literal['matching', 'mismatch', 'expired']


def practice_identity_pdf(scenario):
    name = 'Ana López Garza' if scenario == 'mismatch' else PROFILE['full_name']
    expiry = '31 de diciembre de 2020' if scenario == 'expired' else '31 de diciembre de 2099'
    paper = Paper('identificacion.pdf', 'Identificación de práctica', 'identification', 'identificacion',
                  (('Nombre', name), ('CURP de ejercicio', PROFILE['curp']), ('Fecha de nacimiento', PROFILE['birth_date']),
                   ('Vigencia hasta', expiry)))
    return render_paper(paper, f'Identificación oficial con fotografía simulada. Titular: {name}. Vigencia hasta el {expiry}.')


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
        if not variant and row.data.get('name') in ('identificacion-vigente.txt', 'identificacion-vigente.pdf'):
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


def upgrade_existing_example(db, row, owner_id, slug):
    if row.owner_id != owner_id or row.kind != 'cases' or not row.data.get('procedure_example') or row.data.get('procedure_id') != slug:
        raise HTTPException(409, 'No se pudo abrir la práctica.')
    if row.data.get('practice_files_version'):
        return
    row = lock_case(db, row.id, owner_id)
    bodies = dict(SAMPLES[slug][2])
    for document in db.scalars(select(Artifact).where(Artifact.case_id == row.id, Artifact.owner_id == owner_id,
                                                       Artifact.kind == 'documents').with_for_update()):
        key = document.data.get('name')
        if key in bodies and document.data.get('procedure_sample'):
            expected = 'DOCUMENTO DE PRÁCTICA · DATOS FICTICIOS · SIN VALIDEZ OFICIAL\n\n' + bodies[key]
            upgrade_plain_paper(db, document, PAPERS[key], bodies[key], expected)
    row.data = {**row.data, 'practice_files_version': 1}


def upgrade_saved_examples(db, owner_id):
    for slug in SAMPLES:
        row = db.get(Artifact, str(uuid5(NAMESPACE_URL, f'better-call-saul:procedure-sample:{owner_id}:{slug}')))
        if row is not None and row.data.get('procedure_example'):
            upgrade_existing_example(db, row, owner_id, slug)


@router.post('/{slug}/example')
def open_procedure_example(slug: str, auth=Depends(identity), db=Depends(db_session)):
    procedure = get_procedure(slug)
    if not procedure or slug not in SAMPLES:
        raise HTTPException(404, 'No existe esta práctica.')
    owner_id = auth[0].id
    case_id = str(uuid5(NAMESPACE_URL, f'better-call-saul:procedure-sample:{owner_id}:{slug}'))
    existing = db.get(Artifact, case_id)
    if existing:
        upgrade_existing_example(db, existing, owner_id, slug)
        db.commit()
        return {'case_id': case_id, 'created': False}
    title, context, files = SAMPLES[slug]
    case = {'id': case_id, 'name': 'Práctica · ' + title, 'country': 'México', 'region': 'Durango',
            'locality': 'Durango', 'date': date.today().isoformat(), 'matter': procedure['matter'],
            'context': context, 'status': 'En preparación', 'procedure_id': slug,
            'procedure_example': True, 'example_profile': PROFILE, 'practice_files_version': 1}
    db.add(Artifact(id=case_id, owner_id=owner_id, case_id=case_id, kind='cases', data=case))
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        winner = db.get(Artifact, case_id)
        if winner is None:
            raise
        upgrade_existing_example(db, winner, owner_id, slug)
        db.commit()
        return {'case_id': case_id, 'created': False}
    record_activity(db, owner_id, 'cases.created', 'Abriste la práctica «' + title + '».', case_id, resource_id=case_id)
    for key, body in files:
        fields, content = paper_fields(PAPERS[key], body)
        identifier = str(uuid4())
        document = {'id': identifier, 'case_id': case_id, **fields, 'created_at': datetime.now(timezone.utc).isoformat()}
        if slug == 'curp-correccion' and fields['requirement_id'] == 'identificacion':
            document['identity_scenario'] = 'matching'
        db.add(Artifact(id=identifier, owner_id=owner_id, case_id=case_id, kind='documents', data=document))
        db.add(DocumentFile(document_id=identifier, owner_id=owner_id, case_id=case_id, mime_type=fields['mime_type'], content=content))
        record_activity(db, owner_id, 'documents.created', 'Archivo de práctica: ' + document['name'], case_id, resource_id=identifier)
    db.commit()
    return {'case_id': case_id, 'created': True}
