"""Curated chat starters and downloadable fictional documents."""
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from .catalog import PROCEDURES

router = APIRouter(prefix='/api/chat/examples', tags=['ejemplos'])
FILES = Path(__file__).with_name('sample_files')
MEDIA_TYPES = {
    '.pdf': 'application/pdf',
    '.docx': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
    '.txt': 'text/plain',
}


@dataclass(frozen=True)
class ChatExample:
    id: str
    title: str
    prompt: str
    mode: str = 'ai'
    filename: str | None = None
    procedure_id: str | None = None

    def card(self):
        result = {'id': self.id, 'title': self.title, 'prompt': self.prompt, 'mode': self.mode}
        if self.filename:
            result['file'] = {'name': self.filename, 'url': self.file_url}
        return result

    @property
    def file_url(self):
        return f'/api/chat/examples/{self.id}/file'


QUESTIONS = (
    ChatExample('apellido-curp', 'Un apellido distinto', 'Mi apellido aparece distinto en mi CURP y en mi acta de nacimiento. ¿Qué comparo primero y qué llevo al módulo?'),
    ChatExample('organizar-queja', 'Preparar una reclamación', 'Compré una licuadora que no funciona. ¿Cómo organizo las pruebas y el relato para presentar una queja ante PROFECO?'),
    ChatExample('buscar-acta', 'Buscar un acta sin CURP', 'Quiero pedir en línea una copia de mi acta de nacimiento y no tengo mi CURP a la mano. ¿Qué otros datos me sirven?'),
    ChatExample('pedir-aclaracion', 'Redactar una aclaración', 'Aún no sé si autoricé un cargo. Redacta un mensaje para pedir a la tienda el desglose y el comprobante de autorización. Deja espacios para el folio y el importe.'),
    ChatExample('precio-anunciado', 'Precio anunciado y cobro', 'Me cobraron más que el precio de la etiqueta. ¿Qué riesgo hay y qué evidencia debo guardar?', 'risk'),
    ChatExample('segunda-copia', 'Cobro por una segunda copia', 'Ya recibí mi primera copia gratuita del acta de nacimiento. ¿En qué condiciones se puede cobrar otra y cómo verifico la tarifa?', 'risk'),
    ChatExample('servicio-adicional', 'Un cargo que no reconozco', 'Mi recibo incluye un seguro adicional que no recuerdo haber aceptado. ¿Qué debo revisar antes de reclamar ese cargo?', 'risk'),
    ChatExample('cobro-sin-concepto', 'Un pago sin explicación', 'Me piden un pago para un trámite, pero desconozco el concepto y quién lo cobra. ¿Qué información necesito antes de decidir si pago?', 'risk'),
)
ATTACHMENTS = (
    ChatExample('ticket-tienda', 'Ticket y etiqueta de tienda', 'Mira el ticket y la etiqueta. Resta el precio anunciado al importe cobrado, dime la diferencia en pesos y cómo puedo reclamarla.', 'risk', 'ticket-y-etiqueta.pdf'),
    ChatExample('orden-servicio', 'Orden de reparación', 'Según la orden de reparación, ¿cuánto se pagó de anticipo y cuántos pesos quedan por pagar? Calcula el saldo y señala qué quedó por acordar sobre entrega y cancelación.', filename='orden-de-reparacion.docx'),
    ChatExample('cotejo-curp', 'Dos versiones del apellido', 'Transcribe el segundo apellido que aparece en el acta y el que aparece en la constancia CURP del archivo. ¿Qué documentos llevaría al módulo para revisar esa diferencia?', filename='cotejo-de-apellidos.txt'),
    ChatExample('ficha-acta', 'Solicitud de copia del acta', 'Lee la ficha adjunta. ¿Qué dato falta para buscar el acta de nacimiento sin CURP y cuál sería el siguiente paso?', filename='solicitud-de-acta.txt'),
)
GUIDES = tuple(ChatExample(
    'guia-' + p['id'], p['title'],
    f'Para el trámite «{p["title"]}», ¿qué datos y documentos necesito, cuáles son opcionales y qué pasos sigo en México?',
    procedure_id=p['id'],
) for p in PROCEDURES)
EXAMPLES = {e.id: e for e in (*QUESTIONS, *ATTACHMENTS, *GUIDES)}


@router.get('')
def catalog():
    return {
        'questions': [e.card() for e in QUESTIONS],
        'files': [e.card() for e in ATTACHMENTS],
        'procedures': [{**e.card(), 'procedure': p} for e, p in zip(GUIDES, PROCEDURES)],
    }


@router.get('/{example_id}/file')
def download(example_id: str):
    example = EXAMPLES.get(example_id)
    if not example or not example.filename:
        raise HTTPException(404, 'Archivo de ejemplo no disponible.')
    path = FILES / example.filename
    return FileResponse(path, filename=path.name, media_type=MEDIA_TYPES[path.suffix])


@lru_cache(maxsize=len(ATTACHMENTS))
def file_passage(example: ChatExample) -> dict:
    """All four immutable fixtures are short enough to send and cite in full."""
    from rag.nodes.parse import parse_node

    path = FILES / example.filename
    result = parse_node({'raw_content': path.read_bytes(), 'detected_mime': MEDIA_TYPES[path.suffix]})
    sections = result.get('sections', [])
    text = '\n'.join(part for s in sections for part in (s['heading'], s['body']) if part).strip()
    if not text or len(text) > 2200:
        raise ValueError('El archivo de práctica no tiene un pasaje legible del tamaño previsto.')
    return {
        'passage_id': f'sample:{example.id}', 'document_id': f'sample:{example.id}',
        'origin': 'example', 'title': path.name, 'passage': text,
        'locator': 'Página 1' if path.suffix == '.pdf' else 'Texto del archivo',
        'url': example.file_url,
    }
