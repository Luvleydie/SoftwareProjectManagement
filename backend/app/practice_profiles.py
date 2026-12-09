"""Fictional case files for the three browsable practice profiles."""
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from sqlalchemy import Column, String, select
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.exc import IntegrityError

from .catalog import get_procedure
from .database import Base
from .legal import DISCLAIMER, RiskOutput, retrieve_official_passages, validated_result
from .practice_risks import FOLLOWUPS
from .practice_papers import PRACTICE, PROFILE_PAPERS, PROFILE_ADDITIONS, paper_fields, upgrade_plain_paper
from .records import DocumentFile, ProfileRow, record_activity


class HistorySeed(Base):
    __tablename__ = 'practice_history_seeds'
    owner_id = Column(String(36), primary_key=True)
    seed_key = Column(String(60), primary_key=True)


def claim_history_seed(db, owner_id, seed_key):
    """Claim one edition per account in the same transaction as its examples."""
    if db.get(HistorySeed, (owner_id, seed_key)):
        return False
    if db.get_bind().dialect.name == 'sqlite':
        # A first SAVEPOINT on the legacy sqlite3 driver may commit on release.
        stmt = sqlite_insert(HistorySeed).values(owner_id=owner_id, seed_key=seed_key)
        return db.execute(stmt.on_conflict_do_nothing()).rowcount == 1
    try:
        with db.begin_nested():
            db.add(HistorySeed(owner_id=owner_id, seed_key=seed_key))
            db.flush()
    except IntegrityError:
        row = db.get(HistorySeed, (owner_id, seed_key), with_for_update=True)
        if not row:
            raise
        return False
    return True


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
            CaseFile('curp-correccion', 'El apellido de Marina', 'El segundo apellido cambia entre el acta y la constancia CURP de práctica.',
                     (('transcripcion-acta.txt', 'Acta de práctica. Nombre asentado: Marina Torres Vega. Fecha de nacimiento: 14 de febrero de 1993.'),
                      ('transcripcion-curp.txt', 'Constancia de práctica. Nombre impreso: Marina Torres Vera. El segundo apellido termina en «ra».')),
                     'Nota para revisar el apellido',
                     'Solicito orientación para revisar mi segundo apellido. Mi acta dice Vega y la constancia que tengo dice Vera. Adjunto ambos documentos para identificar la diferencia.',
                     (('¿Qué apellido consta en el acta?', 'El segundo apellido asentado en el acta es Vega.'),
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
                'procedure_id': file.procedure, 'practice_profile_case': True}

        def add(kind, data, minute, description):
            db.add(Artifact(id=data['id'], owner_id=user.id, case_id=case_id, kind=kind, data=data))
            record_activity(db, user.id, kind + '.created', description, case_id, resource_id=data['id'],
                            created_at=(started + timedelta(minutes=minute)).isoformat())

        add('cases', case, 0, 'Expediente de práctica: ' + file.title)
        documents = []
        for pos, (key, passage) in enumerate(file.documents, 1):
            fields, content = paper_fields(PROFILE_PAPERS[key], passage)
            document = {'id': str(uuid4()), 'case_id': case_id, **fields, 'created_at': (started + timedelta(minutes=pos)).isoformat()}
            add('documents', document, pos, 'Archivo de práctica: ' + document['name'])
            db.add(DocumentFile(document_id=document['id'], owner_id=user.id, case_id=case_id, mime_type=fields['mime_type'], content=content))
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


def scripted_risk_turn(question, answer, finding, passages, *, context, conversation_id, created_at, document_ids=()):
    """Publish a labeled practice turn using the same citation checks as a live risk review."""
    evidence = {p['passage_id']: p for p in passages}
    ids = list(evidence)
    result = RiskOutput(answer=answer, cited_passage_ids=ids, findings=[{**finding, 'cited_passage_ids': ids}],
                        limitations=[], out_of_scope=False)
    citations, findings = validated_result(result, evidence)
    return {'id': str(uuid4()), 'case_id': context['id'], 'conversation_id': conversation_id,
            'question': question, 'answer': answer, 'context': dict(context), 'created_at': created_at,
            'is_demo_script': True, 'risk_findings': findings, 'citations': citations,
            'input_document_ids': list(document_ids), 'disclaimer': DISCLAIMER,
            'outcome': 'INSUFFICIENT_EVIDENCE' if finding['category'] == 'unclear' else 'DOCUMENT_REVIEW'}


def add_case_followup(db, user, file, case, documents, anchor):
    from .main import Artifact, DraftVersion

    followup = FOLLOWUPS[file.documents[0][0]]
    case_id = case.id
    context = dict(case.data)
    thread_id = str(uuid4())
    passages = [{'passage_id': doc.id, 'document_id': doc.id, 'title': doc.data['name'],
                 'passage': doc.data['text'], 'locator': 'Texto del archivo', 'origin': 'private'} for doc in documents]
    # The cited guide belongs to the original exercise even if the user changed the case's procedure.
    official = retrieve_official_passages(followup.turns[0].question, {'procedure_id': file.procedure})
    official_passage = next(p for p in official if p['passage_id'] == followup.source_id)
    for pos, example in enumerate(followup.turns):
        clock = (anchor + timedelta(minutes=4 + pos * 2)).isoformat()
        finding = asdict(example)
        question, answer = finding.pop('question'), finding.pop('answer')
        turn = scripted_risk_turn(question, answer, finding, [*passages, official_passage], context=context,
                                  conversation_id=thread_id, created_at=clock, document_ids=[d.id for d in documents])
        db.add(Artifact(id=turn['id'], owner_id=user.id, case_id=case_id, kind='consultations', data=turn))
        record_activity(db, user.id, 'consultations.created', 'Chat de riesgos de ejemplo: ' + question,
                        case_id, resource_id=turn['id'], category='risk', created_at=clock)

    clock = (anchor + timedelta(minutes=8)).isoformat()
    task = {'id': str(uuid4()), 'case_id': case_id, 'title': followup.task, 'notes': followup.draft_note,
            'due_date': '', 'revision': 1, 'completed': False, 'created_at': clock,
            'updated_at': clock, 'completed_at': None}
    db.add(Artifact(id=task['id'], owner_id=user.id, case_id=case_id, kind='tasks', data=task))
    record_activity(db, user.id, 'task.created', 'Pendiente de práctica: ' + task['title'], case_id,
                    resource_id=task['id'], created_at=clock)

    original = f'BORRADOR DE PRÁCTICA\n\n{file.draft_text}\n\n'
    legacy_original = original.replace('Adjunto ambos documentos', 'Adjunto las dos transcripciones')
    seed_time = (anchor - timedelta(minutes=1)).isoformat()
    drafts = db.scalars(select(Artifact).where(Artifact.case_id == case_id, Artifact.owner_id == user.id,
                                               Artifact.kind == 'drafts').with_for_update())
    for draft in drafts:
        data = draft.data
        prefix = legacy_original if data['text'].startswith(legacy_original) else original
        if (data['version'] == 1 and data.get('updated_at') == seed_time and data['title'] == file.draft_title
                and data['text'] == data['original_text'] and data['text'].startswith(prefix)):
            clock = (anchor + timedelta(minutes=9)).isoformat()
            revised = {**data, 'version': 2, 'updated_at': clock,
                       'text': data['text'].replace(prefix, original.rstrip() + '\n' + followup.draft_note + '\n\n', 1)}
            draft.data = revised
            db.add(DraftVersion(draft_id=draft.id, version=2, owner_id=user.id, case_id=case_id, data=revised))
            record_activity(db, user.id, 'drafts.updated', 'Borrador de práctica revisado: ' + file.draft_title,
                            case_id, resource_id=draft.id, created_at=clock)
            break


def ensure_case_followups(db, user, profile):
    """Extend existing copies using their original conversations and surviving source IDs."""
    from .main import Artifact

    if not claim_history_seed(db, user.id, 'case-risk-chats-v1'):
        return False
    files = {file.dialogue[0][0]: file for file in profile.cases}
    turns = db.scalars(select(Artifact).where(Artifact.owner_id == user.id, Artifact.kind == 'consultations',
                       Artifact.data['question'].as_string().in_(files))).all()
    original_turns = [turn for turn in turns if turn.data.get('is_demo_script')]
    if original_turns:
        first_turn = min(datetime.fromisoformat(turn.data['created_at']) for turn in original_turns)
        record_activity(db, user.id, 'profile.created', 'Perfil de práctica de ' + profile.name + '.',
                        created_at=(first_turn - timedelta(minutes=12)).isoformat(), category='profile')
    for turn in original_turns:
        file = files[turn.data['question']]
        case = db.scalar(select(Artifact).where(Artifact.id == turn.case_id, Artifact.owner_id == user.id,
                                                Artifact.kind == 'cases').with_for_update())
        if not case:
            continue
        ids = turn.data['input_document_ids']
        docs = db.scalars(select(Artifact).where(Artifact.id.in_(ids), Artifact.owner_id == user.id,
                          Artifact.case_id == case.id, Artifact.kind == 'documents').with_for_update()).all()
        if len(docs) == len(file.documents):
            add_case_followup(db, user, file, case, docs, datetime.fromisoformat(turn.data['created_at']))
    return True


def ensure_practice_history(db, user, profile):
    """Upgrade the original two exhibits in place and add one more per surviving seeded dossier."""
    from .main import Artifact

    changed = ensure_case_followups(db, user, profile)
    if not claim_history_seed(db, user.id, 'profile-visual-documents-v1'):
        return changed
    files = {file.dialogue[0][0]: file for file in profile.cases}
    turns = db.scalars(select(Artifact).where(Artifact.owner_id == user.id, Artifact.kind == 'consultations',
                       Artifact.data['question'].as_string().in_(files))).all()
    upgraded_cases = set()
    renamed = {}
    for turn in turns:
        if not turn.data.get('is_demo_script') or turn.case_id in upgraded_cases:
            continue
        case = db.scalar(select(Artifact).where(Artifact.owner_id == user.id, Artifact.kind == 'cases',
                                               Artifact.id == turn.case_id).with_for_update())
        if not case:
            continue
        upgraded_cases.add(case.id)
        if not case.data.get('practice_profile_case'):
            case.data = {**case.data, 'practice_profile_case': True}
        original = files[turn.data['question']]
        passages = dict(original.documents)
        documents = db.scalars(select(Artifact).where(Artifact.owner_id == user.id, Artifact.case_id == case.id,
                               Artifact.kind == 'documents', Artifact.id.in_(turn.data['input_document_ids'])).with_for_update())
        for doc in documents:
            key = doc.data['name']
            if key in passages:
                if upgrade_plain_paper(db, doc, PROFILE_PAPERS[key], passages[key], PRACTICE + '\n\n' + passages[key]):
                    renamed[doc.id] = doc.data['name']
        paper, passage, note = PROFILE_ADDITIONS[original.documents[0][0]]
        fields, content = paper_fields(paper, passage, note)
        identifier = str(uuid4())
        now = datetime.now(timezone.utc).isoformat()
        data = {'id': identifier, 'case_id': case.id, **fields, 'created_at': now}
        db.add(Artifact(id=identifier, owner_id=user.id, case_id=case.id, kind='documents', data=data))
        db.add(DocumentFile(document_id=identifier, owner_id=user.id, case_id=case.id, mime_type=fields['mime_type'], content=content))
        record_activity(db, user.id, 'documents.created', 'Archivo de práctica: ' + paper.filename, case.id, resource_id=identifier)
    if renamed:
        saved_turns = db.scalars(select(Artifact).where(Artifact.owner_id == user.id, Artifact.case_id.in_(upgraded_cases),
                                 Artifact.kind == 'consultations').with_for_update())
        for turn in saved_turns:
            citations = turn.data.get('citations', [])
            if turn.data.get('is_demo_script') and any(c.get('document_id') in renamed for c in citations):
                turn.data = {**turn.data, 'citations': [dict(c, title=renamed[c['document_id']])
                             if c.get('document_id') in renamed else c for c in citations]}
    return True
