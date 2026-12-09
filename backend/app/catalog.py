"""Small, reviewed Mexican orientation catalogue, not a comprehensive legal corpus.

The summaries below are editorial paraphrases of the linked official sources.
They are not the complete statutes and do not prove a person's eligibility.
Review manually when the authority changes its requirements.
"""
from copy import deepcopy

REVIEWED_AT = '2026-11-22'

LEGAL_SOURCES = [
    {
        'id': 'constitucion-identidad',
        'title': 'Constitución Política de los Estados Unidos Mexicanos · artículo 4',
        'url': 'https://www.diputados.gob.mx/LeyesBiblio/pdf/CPEUM.pdf',
        'summary': 'El artículo 4 reconoce el derecho a la identidad y al registro inmediato del nacimiento. La primera copia certificada del registro de nacimiento se expide gratuitamente. Esto no convierte automáticamente en gratuitas las copias posteriores solicitadas por internet.',
        'locator': 'Artículo 4, derecho a la identidad; resumen orientativo',
        'last_reform': '2026-10-07', 'reviewed_at': REVIEWED_AT,
        'topics': ['acta', 'nacimiento', 'identidad', 'registro', 'copia', 'gratuita'],
    },
    {
        'id': 'ley-general-poblacion',
        'title': 'Ley General de Población · registro e identidad',
        'url': 'https://www.diputados.gob.mx/LeyesBiblio/pdf/LGP.pdf',
        'summary': 'La Ley General de Población regula el registro de población y la identidad. El artículo 91 prevé la asignación de la CURP al incorporar a una persona al Registro Nacional de Población. La corrección de datos se gestiona ante la autoridad; comparar fotografías en esta aplicación no modifica ni consulta el registro oficial.',
        'locator': 'Artículo 91; resumen orientativo limitado',
        'last_reform': '2025-07-16', 'reviewed_at': REVIEWED_AT,
        'topics': ['curp', 'poblacion', 'correccion', 'identidad', 'registro'],
    },
    {
        'id': 'ley-consumidor-quejas',
        'title': 'Ley Federal de Protección al Consumidor · artículo 99',
        'url': 'https://www.diputados.gob.mx/LeyesBiblio/pdf/LFPC.pdf',
        'summary': 'El artículo 99 establece información para presentar reclamaciones: identificación del reclamante mediante nombre y domicilio, descripción del bien o servicio y de los hechos, nombre y domicilio del proveedor, y lugar o forma solicitada para atender la reclamación. Existen reglas adicionales para reclamaciones grupales. Reunir esta información no asegura admisión ni un resultado favorable.',
        'locator': 'Artículo 99; resumen para quejas individuales',
        'last_reform': '2025-12-12', 'reviewed_at': REVIEWED_AT,
        'topics': ['profeco', 'queja', 'consumidor', 'consumo', 'compra', 'proveedor', 'reclamacion', 'devolucion'],
    },
    {
        'id': 'lfpc-precios-cargos',
        'title': 'Ley Federal de Protección al Consumidor · precios y cargos',
        'url': 'https://www.diputados.gob.mx/LeyesBiblio/pdf/LFPC.pdf#page=3',
        'summary': 'En las relaciones de consumo, el artículo 7 obliga al proveedor a informar y respetar el precio y las condiciones que ofreció o acordó. El artículo 7 Bis exige exhibir el total que se pagará, incluidos los costos adicionales obligatorios. El artículo 10 impide añadir servicios que el consumidor no pidió o aceptó expresamente por escrito o por vía electrónica, y aplicar cargos sin consentimiento previo o ajenos al contrato. Para revisar un cobro, compara la oferta aplicable, la aceptación y el comprobante. El importe por sí solo no establece una infracción.',
        'locator': 'Artículos 7, 7 Bis y 10, párrafo segundo, pp. 3–4',
        'last_reform': '2025-12-12', 'reviewed_at': '2026-12-08',
        'topics': ['precio', 'anunciad', 'etiqueta', 'tarifa', 'cargo', 'cobr', 'recargo', 'comisión', 'servicio adicional', 'seguro adicional'],
    },
]

PROCEDURES = [
    {
        'id': 'curp-correccion', 'title': 'Revisar y preparar una corrección de CURP',
        'matter': 'Trámites e identidad',
        'description': 'Compara tus datos antes de acudir al módulo. Puedes consultar tu CURP en el portal oficial.',
        'authority': 'SEGOB · Registro Nacional de Población',
        'scope': 'México. Guía básica para personas adultas mexicanas por nacimiento que acuden personalmente. Naturalización, extranjería, representación y menores requieren revisar su modalidad con la autoridad.',
        'requirements': [
            {'id': 'acta', 'label': 'Acta de nacimiento', 'description': 'Documento probatorio de identidad para la modalidad seleccionada; lleva original y copia al módulo.', 'required': True, 'accepted_kinds': ['birth_certificate']},
            {'id': 'identificacion', 'label': 'Identificación oficial vigente con fotografía', 'description': 'Por ejemplo, credencial para votar o pasaporte. Lleva original y copia.', 'required': True, 'accepted_kinds': ['identification']},
            {'id': 'curp', 'label': 'Constancia CURP que deseas revisar', 'description': 'Apoyo para comparar el dato posiblemente incorrecto; no sustituye el acta ni la identificación.', 'required': False, 'accepted_kinds': ['curp']},
        ],
        'steps': [
            'Consulta tu CURP en el portal oficial y anota el dato que difiere.',
            'Compara nombre, fecha de nacimiento y CURP con tus documentos; confirma cualquier lectura dudosa.',
            'Consulta el módulo RENAPO y presenta los documentos originales y copias de tu modalidad. La autoridad realiza la corrección.',
        ],
        'sources': [
            {'title': 'RENAPO: preguntas frecuentes y corrección', 'url': 'https://www.gob.mx/segob/renapo/acciones-y-programas/clave-unica-de-registro-de-poblacion-curp-142226'},
            {'title': 'Documentos y modalidades de corrección de CURP', 'url': 'https://www.gob.mx/segob/es/acciones-y-programas/modificacion-o-correccion-de-la-curp'},
            {'title': 'Consulta oficial de CURP', 'url': 'https://www.gob.mx/curp/'},
        ], 'reviewed_at': REVIEWED_AT,
    },
    {
        'id': 'acta-nacimiento', 'title': 'Preparar una copia de acta de nacimiento',
        'matter': 'Trámites e identidad',
        'description': 'Organiza los datos para buscar una copia digital en el portal oficial del Registro Civil.',
        'authority': 'Registro Civil · Plataforma Nacional del Registro Civil',
        'scope': 'México. Copia de un nacimiento ya registrado. No cubre registro por primera vez, rectificación judicial ni actas que no aparecen en el sistema.',
        'preparation': [
            'Acceso a una cuenta Llave MX.',
            'CURP o nombre completo, fecha y lugar de nacimiento de la persona registrada.',
            'Medio de pago en línea para la copia digital. El importe depende de la entidad.',
        ],
        'confirmations': [
            {'id': 'llave-mx', 'label': 'Puedo entrar a mi cuenta Llave MX.'},
            {'id': 'datos-busqueda', 'label': 'Tengo la CURP o el nombre completo, la fecha y el lugar de nacimiento.'},
            {'id': 'medio-pago', 'label': 'Tengo un medio para el pago en línea o ya realicé el pago.'},
        ],
        'requirements': [
            {'id': 'curp-apoyo', 'label': 'Foto de la CURP o del acta', 'description': 'Sirve para comparar la captura de los datos de búsqueda con el documento que tienes a mano.', 'required': False, 'accepted_kinds': ['curp', 'birth_certificate']},
            {'id': 'pago', 'label': 'Comprobante del pago, si ya lo hiciste', 'description': 'Guárdalo como respaldo. Confirma el importe y el medio de pago en el portal oficial de la autoridad.', 'required': False, 'accepted_kinds': ['receipt']},
        ],
        'steps': [
            'Ten a mano la CURP o el nombre completo, fecha y lugar de nacimiento de la persona registrada.',
            'Inicia sesión con Llave MX en la Plataforma Nacional del Registro Civil y revisa los datos antes de continuar.',
            'Confirma el importe indicado por el portal, realiza allí el pago cuando corresponda y descarga la copia. Si no aparece, consulta al Registro Civil de la entidad.',
        ],
        'sources': [{'title': 'Registro Civil: requisitos de acta en línea', 'url': 'https://www.miregistrocivil.gob.mx/public/actas/commons/RequisitosTramites.xhtml?idTramite=1'}],
        'reviewed_at': '2026-12-08',
    },
    {
        'id': 'queja-profeco', 'title': 'Preparar una queja ante PROFECO',
        'matter': 'Derechos del consumidor',
        'description': 'Reúne la información de tu compra y organiza los hechos para presentar una reclamación.',
        'authority': 'Procuraduría Federal del Consumidor',
        'scope': 'México. Preparación de una queja individual de consumo por la propia persona afectada. La competencia, representación y procedencia las determina PROFECO.',
        'requirements': [
            {'id': 'identificacion', 'label': 'Identificación oficial', 'description': 'Documento de la persona consumidora. Confirma la modalidad y los requisitos de presentación con PROFECO.', 'required': True, 'accepted_kinds': ['identification']},
            {'id': 'consumo', 'label': 'Comprobante de la relación de consumo', 'description': 'Reúne ticket, factura, recibo o contrato, según tu caso. No es necesario aportar todos estos tipos.', 'required': True, 'accepted_kinds': ['receipt', 'contract']},
            {'id': 'solicitud', 'label': 'Formato de solicitud y relato de hechos', 'description': 'Prepara el formato FF-PROFECO-2025-002 con datos del consumidor, proveedor y reclamación. Su contenido requiere revisión manual.', 'required': True, 'accepted_kinds': ['other']},
        ],
        'steps': [
            'Describe qué compraste, qué ocurrió, cuándo y qué solución solicitas; reúne los datos de contacto y domicilio del proveedor.',
            'Completa el formato oficial y reúne la documentación disponible que respalde la relación de consumo.',
            'Presenta en una ODECO o revisa si el proveedor participa en Concilianet o Conciliaexprés. Conserva el folio y atiende las indicaciones de PROFECO.',
        ],
        'sources': [
            {'title': 'PROFECO: cómo presentar una queja (2026)', 'url': 'https://www.gob.mx/profeco/documentos/tuviste-algun-problema-de-consumo?state=published'},
            {'title': 'PROFECO: datos y documentos para la queja', 'url': 'https://www.gob.mx/profeco/prensa/orienta-profeco-a-las-y-los-consumidores-sobre-como-presentar-una-queja'},
        ], 'reviewed_at': REVIEWED_AT,
    },
]


def get_procedure(procedure_id: str) -> dict | None:
    value = next((item for item in PROCEDURES if item['id'] == procedure_id), None)
    return deepcopy(value) if value else None


def has_document_requirement(procedure_id: str | None, requirement_id: str) -> bool:
    procedure = get_procedure(procedure_id)
    return bool(procedure and any(item['id'] == requirement_id for item in procedure['requirements']))


def procedure_passage(procedure: dict) -> str:
    lines = [procedure['scope'], *procedure.get('preparation', [])]
    for item in procedure['requirements']:
        kind = 'Requerido en esta modalidad' if item['required'] else 'Apoyo opcional'
        lines.append(f'{kind}: {item["label"]}. {item["description"]}')
    lines.append('Pasos: ' + ' '.join(procedure['steps']))
    return '\n'.join(lines)
