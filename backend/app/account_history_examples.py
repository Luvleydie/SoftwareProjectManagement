"""Saved, fictional risk conversations for personal accounts."""
from datetime import datetime, timezone
from uuid import uuid4

from fastapi import APIRouter, Depends, Response

from .chat_examples import EXAMPLES, file_passage
from .legal import retrieve_official_passages
from .main import Artifact, db_session, general_chat_context, identity
from .practice_profiles import PROFILES, claim_history_seed, ensure_practice_history, scripted_risk_turn
from .records import record_activity


router = APIRouter(prefix='/api/workspace', tags=['historial'])

# Each thread starts with a prompt from the public library. Its follow-up
# stays in that same example when the user chooses to continue the chat.
RISK_THREADS = {
    'ticket-tienda': {
        'sources': ('sample:ticket-tienda', 'law:lfpc-precios-cargos'),
        'turns': (
            (None, 'possible_breach', 'medium',
             'La etiqueta marca $500 y el ticket $650 por la misma cafetera. La diferencia es de $150 MXN. La compra cae dentro de las fechas de la oferta.',
             'El precio de caja supera al anunciado',
             'En el ejemplo se pagaron $150 de más por una pieza. El ticket no desglosa ningún otro cargo.',
             'Guarda la etiqueta completa y el ticket CF-014. Pide a la tienda que explique el cobro y que revise la diferencia.'),
            ('¿Qué datos conviene mostrarle a la tienda?', 'possible_breach', 'medium',
             'Empieza por el modelo Brisa B2, las fechas de la oferta y el folio CF-014. Esos tres datos permiten cotejar la oferta con la compra.',
             'Comprobar qué oferta correspondía a la compra',
             'Una foto recortada podría dejar fuera el modelo o la vigencia y dificultar la aclaración.',
             'Presenta copias legibles de ambos comprobantes y conserva los originales y la respuesta del comercio.'),
        ),
    },
    'segunda-copia': {
        'sources': ('law:constitucion-identidad', 'guide:acta-nacimiento'),
        'turns': (
            (None, 'conditional', 'low',
             'Si ya recibiste la primera copia certificada y ahora pides otra, puede corresponder un pago. El importe depende de la entidad.',
             'La tarifa depende de qué copia se solicita',
             'Confundir una copia posterior con la primera puede llevarte a aceptar o reclamar el cobro equivocado.',
             'Confirma que la solicitud es de una copia posterior y consulta la tarifa de la entidad en el portal oficial del Registro Civil.'),
            ('¿Qué guardo si hago el pago en el portal?', 'unclear', 'unknown',
             'Guarda la referencia, el comprobante y el folio de la solicitud. Te servirán para consultar el estado si la descarga queda pendiente.',
             'Un pago pendiente de reflejarse',
             'Pagar otra vez antes de revisar el folio puede duplicar el desembolso.',
             'Consulta primero el estado en el portal. Si sigue pendiente, pide al Registro Civil que rastree el pago con la referencia.'),
        ),
    },
}


def seed_personal_risks(db, user):
    if not claim_history_seed(db, user.id, 'personal-risk-examples-v1'):
        return
    context = general_chat_context()
    for example_id, thread in RISK_THREADS.items():
        example = EXAMPLES[example_id]
        available = retrieve_official_passages(example.prompt + ' ' + example.title, context)
        if example.filename:
            available.append(file_passage(example))
        by_id = {passage['passage_id']: passage for passage in available}
        cited = [by_id[key] for key in thread['sources']]
        thread_id = str(uuid4())
        for question, category, level, answer, title, exposure, mitigation in thread['turns']:
            finding = {'category': category, 'level': level, 'title': title,
                       'exposure': exposure, 'mitigation': mitigation}
            timestamp = datetime.now(timezone.utc).isoformat()
            turn = scripted_risk_turn(question or example.prompt, answer, finding, cited, context=context,
                                      conversation_id=thread_id, created_at=timestamp)
            turn['example_id'] = example_id
            db.add(Artifact(id=turn['id'], owner_id=user.id, case_id='', kind='consultations', data=turn))
            record_activity(db, user.id, 'consultations.created', 'Ejemplo de riesgos · ' + title,
                            resource_id=turn['id'], created_at=timestamp, category='risk')


@router.post('/history-examples', status_code=204)
def prepare_history_examples(auth=Depends(identity), db=Depends(db_session)):
    from .procedure_examples import upgrade_saved_examples

    user = auth[0]
    upgrade_saved_examples(db, user.id)
    demo = PROFILES.get(user.password_hash.removeprefix('!practice:'))
    if demo:
        ensure_practice_history(db, user, demo)
    else:
        seed_personal_risks(db, user)
    db.commit()
    return Response(status_code=204)
