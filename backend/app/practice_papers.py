"""One-page fictional exhibits for the dossiers, with searchable text and private PDF originals."""
from dataclasses import dataclass
from functools import lru_cache

import pymupdf

from .records import DocumentFile


WARNING = 'FICTICIO · SIN VALIDEZ OFICIAL'
PRACTICE = 'DOCUMENTO DE PRÁCTICA · DATOS FICTICIOS'


@dataclass(frozen=True)
class Paper:
    filename: str
    title: str
    kind: str
    requirement: str
    fields: tuple[tuple[str, str], ...]


# Keys identify the original seeded exercises, including copies created before PDF support.
PROFILE_PAPERS = {
    'transcripcion-acta.txt': Paper('acta-de-nacimiento.pdf', 'Acta de nacimiento', 'birth_certificate', 'acta',
        (('Persona registrada', 'Marina Torres Vega'), ('Fecha de nacimiento', '14 de febrero de 1993'), ('Lugar', 'Durango, Durango'))),
    'transcripcion-curp.txt': Paper('constancia-curp.pdf', 'Constancia de CURP', 'curp', 'curp',
        (('Nombre impreso', 'Marina Torres Vera'), ('Fecha de nacimiento', '14 de febrero de 1993'), ('Referencia de ejercicio', 'CURP-FICTICIA-MARINA'))),
    'ficha-registro.txt': Paper('ficha-del-registro.pdf', 'Ficha del registro de nacimiento', 'birth_certificate', 'curp-apoyo',
        (('Nombre', 'Marina Torres Vega'), ('Municipio', 'Durango'), ('Entidad', 'Durango'))),
    'nota-de-busqueda.txt': Paper('solicitud-de-busqueda.pdf', 'Solicitud de búsqueda', 'other', '',
        (('Solicitante', 'Marina Torres Vega'), ('Modalidad', 'Copia de nacimiento'), ('Fecha capturada', 'Pendiente de cotejo'))),
    'nota-de-anaquel.txt': Paper('precio-de-anaquel.pdf', 'Precio de anaquel', 'other', '',
        (('Comercio', 'La Esquina · tienda ficticia'), ('Producto', 'Cafetera Nube N4'), ('Precio exhibido', '$500 MXN'))),
    'ticket-cafetera.txt': Paper('ticket-de-compra.pdf', 'Ticket de compra', 'receipt', 'consumo',
        (('Folio', 'B-104'), ('Producto', 'Cafetera Nube N4'), ('Cantidad', '1 pieza'), ('Total cobrado', '$650 MXN'))),
    'orden-del-taller.txt': Paper('orden-del-taller.pdf', 'Orden de reparación', 'contract', 'consumo',
        (('Taller', 'Manivela · negocio ficticio'), ('Orden', 'R-36'), ('Servicio contratado', '$900 MXN'), ('Anticipo', '$300 MXN'))),
    'acuse-de-recepcion.txt': Paper('acuse-de-recepcion.pdf', 'Acuse de recepción', 'other', '',
        (('Orden', 'R-36'), ('Fecha de entrega', 'Pendiente de confirmar'), ('Medio de aviso', 'Teléfono'))),
    'ficha-de-nacimiento.txt': Paper('ficha-de-nacimiento.pdf', 'Ficha de nacimiento', 'birth_certificate', 'curp-apoyo',
        (('Persona registrada', 'Inés Lara Montes'), ('Fecha de nacimiento', '3 de junio de 1997'), ('Lugar', 'Tehuacán, Puebla'))),
    'nota-de-captura.txt': Paper('formulario-de-busqueda.pdf', 'Formulario de búsqueda', 'other', '',
        (('Solicitante', 'Inés Lara Montes'), ('Fecha capturada', '03/07/1997'), ('Estado', 'Pendiente de cotejo'))),
    'referencia-de-practica.txt': Paper('referencia-de-pago.pdf', 'Referencia de pago', 'receipt', 'pago',
        (('Solicitante', 'Inés Lara Montes'), ('Referencia', 'IM-204'), ('Concepto', 'Copia del acta de nacimiento'))),
    'bitacora-de-descarga.txt': Paper('seguimiento-de-solicitud.pdf', 'Seguimiento de solicitud', 'other', '',
        (('Referencia', 'IM-204'), ('Estado de la descarga', 'Pendiente'), ('Gestión siguiente', 'Revisar el estado de la solicitud'))),
}


# The six first-person notes were generated once with Gemini using only these fictional facts.
PROFILE_ADDITIONS = {
    'transcripcion-acta.txt': (
        Paper('identificacion-de-practica.pdf', 'Identificación de práctica', 'identification', 'identificacion',
              (('Titular', 'Marina Torres Vega'), ('Nacimiento', '14/02/1993'), ('Vigencia', '31/12/2099'))),
        'Identificación vigente de la titular para cotejar los apellidos del acta y de la constancia.',
        'Presento mi acta con el nombre Marina Torres Vega y mi constancia de CURP con el nombre Marina Torres Vera.'),
    'ficha-registro.txt': (
        Paper('constancia-curp-de-apoyo.pdf', 'Constancia de CURP', 'curp', 'curp-apoyo',
              (('Titular', 'Marina Torres Vega'), ('Nacimiento', '14/02/1993'), ('Lugar', 'Durango, Durango'))),
        'Se conservó esta constancia como apoyo para la búsqueda de una copia del acta.',
        'Adjunto mi copia en papel que indica que nací el 14 de febrero de 1993 en Durango, Durango.'),
    'nota-de-anaquel.txt': (
        Paper('etiqueta-de-oferta.pdf', 'Etiqueta de oferta', 'other', '',
              (('Comercio', 'La Esquina · tienda ficticia'), ('Modelo', 'Cafetera Nube N4'), ('Precio por pieza', '$500 MXN'))),
        'La etiqueta exhibida junto a la cafetera identifica el modelo N4. El comprador la conservó para comparar el cobro.',
        'Entrego el ticket B-104 por seiscientos cincuenta pesos para la cafetera Nube N4 cuyo precio de anaquel es quinientos pesos.'),
    'orden-del-taller.txt': (
        Paper('recibo-de-anticipo.pdf', 'Recibo de anticipo', 'receipt', 'consumo',
              (('Taller', 'Manivela · orden R-36'), ('Recibido', '$300 MXN'), ('Saldo del servicio', '$600 MXN'))),
        'Bruno Salas Ríos entregó el anticipo. La fecha en que podrá recoger la reparación sigue pendiente.',
        'Presento la orden R-36 del taller Manivela con precio de novecientos pesos, anticipo de trescientos pesos y entrega pendiente.'),
    'ficha-de-nacimiento.txt': (
        Paper('constancia-de-busqueda.pdf', 'Constancia de búsqueda', 'other', '',
              (('Solicitante', 'Inés Lara Montes'), ('Fecha de la ficha', '03/06/1997'), ('Fecha de la captura', '03/07/1997'))),
        'La solicitud de práctica queda pendiente mientras la solicitante coteja el mes antes de continuar.',
        'Adjunto la ficha familiar ficticia donde mi fecha real es 03/06/1997 frente a la fecha capturada 03/07/1997.'),
    'referencia-de-practica.txt': (
        Paper('comprobante-de-pago.pdf', 'Comprobante de pago', 'receipt', 'pago',
              (('Referencia de práctica', 'IM-204'), ('Concepto', 'Copia de acta de nacimiento'), ('Estado del pago', 'Anotado'))),
        'Respaldo de la anotación de pago para consultar la solicitud de copia de Inés Lara Montes.',
        'Muestro la referencia IM-204 correspondiente a la copia solicitada con pago anotado y descarga aún pendiente.'),
}


@lru_cache(maxsize=48)
def render_paper(paper, passage, gemini_note=''):
    """Only fixed public fixtures enter this cache; never render personal uploads here."""
    burgundy, ink, muted = (.43, .08, .12), (.14, .14, .15), (.32, .32, .32)
    with pymupdf.open() as pdf:
        page = pdf.new_page(width=490, height=640)
        page.draw_rect((0, 0, 490, 44), color=None, fill=burgundy)
        page.insert_text((28, 29), WARNING, fontname='hebo', fontsize=13, color=(1, 1, 1))
        page.insert_text((28, 77), PRACTICE, fontsize=9, color=muted)
        page.insert_text((28, 117), paper.title, fontsize=24, fontname='hebo', color=ink)
        page.draw_line((28, 134), (462, 134), color=burgundy, width=2)
        top = 159
        for label, value in paper.fields:
            page.insert_text((30, top), label.upper(), fontsize=9, color=muted)
            page.insert_text((30, top + 20), value, fontsize=14, fontname='hebo', color=ink)
            page.draw_line((28, top + 31), (462, top + 31), color=(.84, .83, .80), width=.6)
            top += 49
        page.insert_text((30, top + 6), 'DETALLE DEL DOCUMENTO', fontsize=9, color=burgundy)
        if page.insert_textbox((30, top + 16, 460, top + 86), passage, fontsize=11, color=ink) < 0:
            raise ValueError('El detalle no cabe en el documento de práctica: ' + paper.filename)
        if gemini_note:
            page.draw_rect((28, 477, 462, 565), color=None, fill=(.98, .95, .87))
            page.insert_text((40, 498), 'NOTA DEL EXPEDIENTE · GEMINI 3.5 FLASH-LITE', fontsize=9, fontname='hebo', color=burgundy)
            if page.insert_textbox((40, 509, 452, 557), gemini_note, fontsize=10.5, color=ink) < 0:
                raise ValueError('La nota no cabe en el documento de práctica: ' + paper.filename)
        page.draw_line((28, 588), (462, 588), color=burgundy)
        page.insert_text((28, 610), 'Uso didáctico. Este archivo no acredita identidad, registro ni pago.', fontsize=10, color=muted)
        pdf.set_metadata({'title': paper.title, 'subject': WARNING, 'author': 'Better Call Saul · Proyecto académico'})
        content = pdf.tobytes(deflate=True, garbage=4)
    # Preserve the original searchable passage for citations in existing chat history.
    text = '\n\n'.join(filter(None, (PRACTICE, passage, WARNING, paper.title,
                                      '\n'.join(f'{k}: {v}' for k, v in paper.fields), gemini_note)))
    return content, text


def paper_fields(paper, passage, gemini_note=''):
    content, text = render_paper(paper, passage, gemini_note)
    data = {'name': paper.filename, 'kind': paper.kind, 'requirement_id': paper.requirement,
            'procedure_sample': True, 'mime_type': 'application/pdf', 'text': text, 'size': len(content)}
    if gemini_note:
        data['sample_note_model'] = 'gemini-3.5-flash-lite'
    return data, content


def upgrade_plain_paper(db, record, paper, passage, expected):
    """An edited extraction or replacement is user data, even in a demonstration dossier."""
    data = record.data
    if (data.get('mime_type') != 'text/plain' or data.get('text') != expected or data.get('correction')
            or data.get('extraction_revision') or data.get('original_extraction')):
        return False
    blob = db.get(DocumentFile, record.id)
    if not blob or blob.owner_id != record.owner_id or blob.case_id != record.case_id or blob.content != expected.encode():
        return False
    fields, content = paper_fields(paper, passage)
    blob.content, blob.mime_type = content, fields['mime_type']
    record.data = {**data, **fields}
    return True
