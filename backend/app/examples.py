"""Private practice documents. Creation never calls AI or invents an extraction."""
import io
from datetime import date, datetime, timezone
from functools import lru_cache
from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, ConfigDict
from PIL import Image, ImageDraw, ImageFont
from sqlalchemy import select

from .main import Artifact, UserRow, db_session, identity
from .records import DocumentFile, record_activity

router = APIRouter(prefix='/api', tags=['ejemplos'])
KIT_VERSION = 'identity-v1'
REFERENCE_PROFILE = {'full_name': 'Ana López García', 'curp': 'LOGA900101MDFPRN09',
                     'birth_date': '1990-01-01', 'address': 'Calle Uno 23',
                     'state': 'Durango', 'phone': ''}
EXAMPLES = [
    {'scenario': 'matching', 'title': 'Datos coincidentes', 'expected': 'Coincidencia de datos'},
    {'scenario': 'mismatch', 'title': 'Nombre y CURP diferentes', 'expected': 'Nombre y CURP diferentes'},
    {'scenario': 'expired', 'title': 'Documento vencido', 'expected': 'Vigencia vencida'},
]


class ExampleInput(BaseModel):
    model_config = ConfigDict(extra='forbid')


def example_fields(scenario):
    """Text printed on the fixture, not an AI result or persisted extraction."""
    data = {**REFERENCE_PROFILE, 'expiry_date': '2099-12-31'}
    if scenario == 'mismatch':
        data.update(full_name='Beatriz Torres Pérez', curp='TOPB920202MDFRRT08')
    elif scenario == 'expired':
        data['expiry_date'] = '2020-12-31'
    return data


def font(size, bold=False):
    candidates = [Path('C:/Windows/Fonts') / ('arialbd.ttf' if bold else 'arial.ttf'),
                  Path('/usr/share/fonts/truetype/dejavu') / ('DejaVuSans-Bold.ttf' if bold else 'DejaVuSans.ttf')]
    for path in candidates:
        if path.is_file():
            return ImageFont.truetype(str(path), size)
    return ImageFont.load_default(size=size)


@lru_cache(maxsize=len(EXAMPLES))
def make_example_image(scenario):
    fields = example_fields(scenario)
    image = Image.new('RGB', (1600, 1000), '#fffdf1')
    draw = ImageDraw.Draw(image)
    draw.rectangle((30, 30, 1570, 970), outline='#a92025', width=8)
    draw.text((80, 70), 'IDENTIFICACIÓN DE PRÁCTICA', font=font(60, True), fill='#a92025')
    draw.text((80, 160), 'DATOS FICTICIOS · SIN VALIDEZ LEGAL', font=font(40, True), fill='#30291f')
    for y, label, value in [(285, 'Nombre', fields['full_name']), (395, 'CURP', fields['curp']),
                            (505, 'Nacimiento', fields['birth_date']), (615, 'Domicilio', fields['address']),
                            (725, 'Vigencia', fields['expiry_date'])]:
        draw.text((85, y), label + ':', font=font(40, True), fill='#30291f')
        draw.text((410, y), value, font=font(46), fill='#30291f')
    draw.text((85, 880), 'Ejercicio de lectura. No es una identificación oficial.', font=font(32), fill='#6b6256')
    output = io.BytesIO()
    image.save(output, format='JPEG', quality=95)
    return output.getvalue()


@router.get('/examples/photos/{scenario}')
def preview_example_photo(scenario: str):
    if not any(item['scenario'] == scenario for item in EXAMPLES):
        raise HTTPException(404, 'Foto de práctica desconocida.')
    return Response(make_example_image(scenario), media_type='image/jpeg')


@router.post('/examples')
def create_examples(body: ExampleInput, auth=Depends(identity), db=Depends(db_session)):
    user = auth[0]
    # Serialize kit creation per account, including two simultaneous browser tabs.
    db.scalar(select(UserRow).where(UserRow.id == user.id).with_for_update())
    existing = next((row for row in db.scalars(select(Artifact).where(
        Artifact.owner_id == user.id, Artifact.kind == 'cases').with_for_update()) if row.data.get('example_kit') == KIT_VERSION), None)
    if existing:
        case_id, case = existing.id, existing.data
        rows = db.scalars(select(Artifact).where(
            Artifact.owner_id == user.id, Artifact.case_id == case_id, Artifact.kind == 'documents').with_for_update())
        by_scenario = {row.data['example']['scenario']: row.data for row in rows if row.data.get('example')}
    else:
        by_scenario = {}
        case_id = str(uuid4())
        case = {'id': case_id, 'name': 'Práctica de revisión de documentos', 'country': 'México',
                'region': 'Durango', 'locality': 'Durango', 'date': date.today().isoformat(),
                'matter': 'Práctica con datos ficticios', 'context': 'Tres ejercicios independientes de lectura. Todos son ficticios y sin validez legal.',
                'status': 'En preparación', 'procedure_id': None, 'example_kit': KIT_VERSION,
                'example_profile': dict(REFERENCE_PROFILE)}
        db.add(Artifact(id=case_id, case_id=case_id, owner_id=user.id, kind='cases', data=case))
    now = datetime.now(timezone.utc).isoformat()
    documents = []
    from .document_review import compare_document
    added = 0
    for index, example in enumerate(EXAMPLES, 1):
        if example['scenario'] in by_scenario:
            documents.append(by_scenario[example['scenario']])
            continue
        added += 1
        content = make_example_image(example['scenario'])
        document_id = str(uuid4())
        data = {'id': document_id, 'case_id': case_id, 'name': f'ejemplo-{index}-{example["scenario"]}.jpg',
                'kind': 'identification', 'mime_type': 'image/jpeg', 'size': len(content),
                'created_at': now, 'text': '', 'scan': None, 'scan_error': None,
                'extraction_revision': 0, 'example': dict(example)}
        data['review'] = compare_document(data, REFERENCE_PROFILE, [])
        db.add(Artifact(id=document_id, case_id=case_id, owner_id=user.id, kind='documents', data=data))
        record_activity(db, user.id, 'documents.created', 'Se añadió una foto de práctica.', case_id,
                        resource_id=document_id)
        db.add(DocumentFile(document_id=document_id, case_id=case_id, owner_id=user.id,
                            mime_type='image/jpeg', content=content))
        documents.append(data)
    if added:
        record_activity(db, user.id, 'examples.created' if not existing else 'examples.restored',
                        f'Se añadieron {added} documentos ficticios de práctica pendientes de lectura.', case_id)
    db.commit()
    return {'case_id': case_id, 'case': case, 'documents': documents,
            'reference_profile': dict(REFERENCE_PROFILE), 'created': existing is None}
