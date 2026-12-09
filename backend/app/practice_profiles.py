"""Fictional case files for the three browsable practice profiles."""
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from .catalog import get_procedure
from .legal import DISCLAIMER
from .records import ActivityRow, DocumentFile, ProfileRow


@dataclass(frozen=True)
class CaseFile:
    procedure: str
    title: str
    context: str
    documents: tuple[tuple[str, str], ...]
    draft_title: str
    draft_text: str
    # Each answer describes the same-position source file.
    dialogue: tuple[tuple[str, str], ...]


@dataclass(frozen=True)
class PracticeProfile:
    name: str
    description: str
    state: str
    city: str
    birth_date: str
    address: str
    cases: tuple[CaseFile, ...]


PROFILES = {
    'marina': PracticeProfile(
        'Marina Torres Vega', 'Un apellido distinto en la CURP y una copia para cotejarlo.',
        'Durango', 'Durango', '1993-02-14', 'Calle del Taller 12, colonia ficticia Los Arcos',
        (
            CaseFile('curp-correccion', 'El apellido de Marina', 'El segundo apellido cambia entre dos transcripciones de práctica.',
                     (('transcripcion-acta.txt', 'Acta de práctica. Nombre asentado: Marina Torres Vega. Fecha de nacimiento: 14 de febrero de 1993.'),
                      ('transcripcion-curp.txt', 'Constancia de práctica. Nombre impreso: Marina Torres Vera. El segundo apellido termina en «ra».')),
                     'Nota para revisar el apellido',
                     'Solicito orientación para revisar mi segundo apellido. Mi acta dice Vega y la constancia que tengo dice Vera. Adjunto las dos transcripciones para identificar la diferencia.',
                     (('¿Qué apellido consta en el acta?', 'El segundo apellido transcrito en el acta es Vega.'),
                      ('¿Qué cambia en la constancia?', 'La constancia dice Vera. Cambia la tercera letra del segundo apellido: en el acta es g y en la constancia es r.'))),
            CaseFile('acta-nacimiento', 'Localizar la copia de respaldo', 'Marina organiza sus datos para localizar su registro de nacimiento.',
                     (('ficha-registro.txt', 'Registro de práctica. Nombre: Marina Torres Vega. Lugar de nacimiento: Durango, Durango.'),
                      ('nota-de-busqueda.txt', 'Pendiente: comparar la fecha que se capture con el acta en papel antes de confirmar la búsqueda.')),
                     'Lista para cotejar la búsqueda',
                     'Antes de confirmar la búsqueda, cotejaré mi nombre, fecha y lugar de nacimiento con el ejemplar que tengo en papel.',
                     (('¿Qué lugar indica mi ficha?', 'La ficha indica el municipio de Durango, en el estado de Durango.'),
                      ('¿Qué dato dejé pendiente de comparar?', 'Anotaste revisar la fecha capturada contra tu acta en papel.'))),
        )),
    'bruno': PracticeProfile(
        'Bruno Salas Ríos', 'Una diferencia en caja y una reparación con anticipo.',
        'Jalisco', 'Guadalajara', '1988-09-21', 'Andador del Cobre 7, colonia ficticia El Molino',
        (
            CaseFile('queja-profeco', 'La cafetera y el precio de caja', 'Bruno compara la oferta de una cafetera con el importe pagado.',
                     (('nota-de-anaquel.txt', 'Tienda ficticia La Esquina. Cafetera Nube, modelo N4. Precio de anaquel: $500 MXN.'),
                      ('ticket-cafetera.txt', 'Ticket de práctica B-104. Cafetera Nube N4. Importe cobrado: $650 MXN.')),
                     'Aclaración del precio cobrado',
                     'Solicito revisar el ticket B-104 por la compra de la cafetera Nube N4. El anaquel indicaba $500 y el cobro fue de $650. Agradezco que me expliquen la diferencia de $150.',
                     (('¿Qué precio aparece en la nota?', 'La nota de anaquel indica $500 MXN para la cafetera Nube N4.'),
                      ('¿Qué ticket tengo que mencionar?', 'El comprobante tiene el folio B-104 y registra un cobro de $650 MXN.'))),
            CaseFile('queja-profeco', 'Seguimiento al taller', 'Bruno necesita una fecha de entrega por escrito para su reparación.',
                     (('orden-del-taller.txt', 'Taller ficticio Manivela. Orden R-36. Precio acordado: $900 MXN. Anticipo recibido: $300 MXN.'),
                      ('acuse-de-recepcion.txt', 'Orden R-36 recibida por el taller. Fecha de entrega: por confirmar. Medio de aviso elegido: teléfono.')),
                     'Solicitud de fecha de entrega',
                     'Sobre la orden R-36, les pido confirmar por escrito una fecha estimada de entrega y el saldo de $600 que resulta de descontar mi anticipo.',
                     (('¿Cuánto queda por pagar según la orden?', 'El total de $900 menos el anticipo de $300 deja un saldo de $600 MXN.'),
                      ('¿Ya hay una fecha de entrega?', 'El acuse dice «por confirmar» y señala el teléfono como medio para avisarte.'))),
        )),
    'ines': PracticeProfile(
        'Inés Lara Montes', 'La búsqueda de un acta y el seguimiento de una copia ya pagada.',
        'Puebla', 'Tehuacán', '1997-06-03', 'Calle del Azulejo 18, barrio ficticio Los Olmos',
        (
            CaseFile('acta-nacimiento', 'Buscar el registro de Inés', 'Inés copia los datos de una ficha familiar para preparar su búsqueda.',
                     (('ficha-de-nacimiento.txt', 'Ficha familiar. Nombre: Inés Lara Montes. Fecha de nacimiento: 3 de junio de 1997. Lugar de nacimiento: Tehuacán, Puebla.'),
                      ('nota-de-captura.txt', 'En el formulario de práctica se escribió 03/07/1997. Falta cotejar el mes antes de continuar.')),
                     'Nota de cotejo para la búsqueda',
                     'La fecha asentada en mi ficha familiar es el 3 de junio de 1997. Revisaré el mes en la captura, donde escribí julio por error.',
                     (('¿En qué municipio dice que nací?', 'La ficha familiar dice Tehuacán, Puebla.'),
                      ('¿Qué fecha escribí en el formulario?', 'En tu nota aparece 03/07/1997. El mes capturado es julio.'))),
            CaseFile('acta-nacimiento', 'Seguimiento del pago de la copia', 'Inés conserva la referencia de su solicitud y su nota de seguimiento.',
                     (('referencia-de-practica.txt', 'Referencia ficticia de pago: IM-204. Concepto anotado: copia del acta de nacimiento.'),
                      ('bitacora-de-descarga.txt', 'Consulta de práctica. Estado anotado después del pago: descarga pendiente. Próximo paso: revisar el estado de la solicitud.')),
                     'Consulta sobre la descarga',
                     'Quisiera conocer el estado de la solicitud de copia vinculada a la referencia IM-204. En mi última revisión, la descarga figuraba pendiente.',
                     (('¿Qué referencia guardé?', 'Anotaste IM-204 para identificar el pago de la copia.'),
                      ('¿Qué paso anoté después del pago?', 'Tu bitácora indica volver a revisar el estado de la solicitud porque la descarga quedó pendiente.'))),
        )),
}


def seed_profile(db, user, profile):
    """Create complete, editable artifacts in the caller's single transaction."""
    from .main import Artifact, DraftVersion

    db.add(ProfileRow(owner_id=user.id, data={
        'full_name': profile.name, 'curp': '', 'birth_date': profile.birth_date,
        'address': profile.address, 'state': profile.state, 'phone': '',
    }))
    now = datetime.now(timezone.utc)
    for index, file in enumerate(profile.cases):
        started = now - timedelta(days=index + 1)
        case_id = str(uuid4())
        thread_id = str(uuid4())
        procedure = get_procedure(file.procedure)
        case = {'id': case_id, 'name': file.title, 'country': 'México', 'region': profile.state,
                'locality': profile.city, 'date': started.date().isoformat(), 'matter': procedure['matter'],
                'context': file.context, 'status': 'En revisión' if index == 0 else 'En preparación',
                'procedure_id': file.procedure}

        def add(kind, data, minute, description):
            db.add(Artifact(id=data['id'], owner_id=user.id, case_id=case_id, kind=kind, data=data))
            db.add(ActivityRow(id=str(uuid4()), owner_id=user.id, case_id=case_id, action=kind + '.created',
                               description=description, created_at=(started + timedelta(minutes=minute)).isoformat()))

        add('cases', case, 0, 'Expediente de práctica: ' + file.title)
        documents = []
        for pos, (name, passage) in enumerate(file.documents, 1):
            text = 'DOCUMENTO DE PRÁCTICA · DATOS FICTICIOS\n\n' + passage
            content = text.encode('utf-8')
            document = {'id': str(uuid4()), 'case_id': case_id, 'name': name, 'text': text, 'size': len(content),
                        'mime_type': 'text/plain', 'kind': 'other', 'created_at': (started + timedelta(minutes=pos)).isoformat()}
            add('documents', document, pos, 'Archivo de práctica: ' + name)
            db.add(DocumentFile(document_id=document['id'], owner_id=user.id, case_id=case_id, mime_type='text/plain', content=content))
            documents.append(document)

        text = f'BORRADOR DE PRÁCTICA\n\n{file.draft_text}\n\n{profile.name}'
        draft = {'id': str(uuid4()), 'case_id': case_id, 'title': file.draft_title, 'kind': 'Escrito de aclaración',
                 'text': text, 'original_text': text, 'version': 1, 'updated_at': (started + timedelta(minutes=10)).isoformat()}
        add('drafts', draft, 10, 'Borrador de práctica: ' + file.draft_title)
        db.add(DraftVersion(draft_id=draft['id'], version=1, owner_id=user.id, case_id=case_id, data=draft))
        for pos, ((question, answer), document) in enumerate(zip(file.dialogue, documents, strict=True), 1):
            turn = {'id': str(uuid4()), 'case_id': case_id, 'conversation_id': thread_id, 'is_demo_script': True,
                    'question': question, 'answer': answer, 'context': case, 'created_at': (started + timedelta(minutes=10 + pos)).isoformat(),
                    'input_document_ids': [doc['id'] for doc in documents], 'outcome': 'DOCUMENT_REVIEW', 'disclaimer': DISCLAIMER,
                    'citations': [{'document_id': document['id'], 'title': document['name'], 'passage': document['text'],
                                   'locator': 'Texto del archivo', 'origin': 'private'}]}
            add('consultations', turn, 10 + pos, 'Conversación de ejemplo: ' + question)
