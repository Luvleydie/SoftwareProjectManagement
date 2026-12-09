"""Scripted follow-ups to the fictional documents in the practice case files."""
from dataclasses import dataclass


@dataclass(frozen=True)
class RiskTurn:
    question: str
    answer: str
    category: str
    level: str
    title: str
    exposure: str
    mitigation: str


@dataclass(frozen=True)
class Followup:
    source_id: str
    task: str
    draft_note: str
    turns: tuple[RiskTurn, RiskTurn]


# The first source file identifies the original exercise even after a case is renamed.
FOLLOWUPS = {
    'transcripcion-acta.txt': Followup(
        'guide:curp-correccion', 'Cotejar Vega y Vera en los originales',
        'Llevaré el acta y la constancia para señalar exactamente dónde cambia la letra.',
        (RiskTurn('¿Qué riesgo corro si presento la CURP que dice Vera?',
                  'Hay una letra que vale la pena aclarar antes de la cita. El acta del expediente dice Vega.',
                  'unclear', 'unknown', 'Dos apellidos para la misma persona',
                  'Las transcripciones difieren. Con ellas solas no sabemos qué apellido figura en el registro.',
                  'Compara los originales y la consulta oficial de CURP. Si la diferencia persiste, pide revisión en el módulo.'),
         RiskTurn('¿Basta con corregir la letra en mi borrador?',
                  'El borrador te sirve para explicar la diferencia y señalar las dos versiones a quien revise el trámite.',
                  'unclear', 'unknown', 'La aclaración sigue pendiente',
                  'El cambio en un escrito personal deja abierta la duda sobre el dato que usará la autoridad.',
                  'Conserva ambos originales y pregunta al módulo qué documento acredita el apellido en tu modalidad.'))),
    'ficha-registro.txt': Followup(
        'guide:acta-nacimiento', 'Comparar la fecha de búsqueda con el acta en papel',
        'Antes de confirmar, comprobaré también la fecha en el ejemplar en papel.',
        (RiskTurn('¿Qué riesgo hay si busco mi acta solo con el lugar de nacimiento?',
                  'La ficha apunta a Durango. Para distinguir tu registro, hace falta cotejar los demás datos.',
                  'unclear', 'unknown', 'La fecha sigue sin cotejarse',
                  'La nota dejó la fecha pendiente. Un dato mal capturado podría llevarte a una búsqueda equivocada.',
                  'Ten el acta a la vista y compara el nombre, la fecha y el lugar que muestra el portal.'),
         RiskTurn('Si aparece alguien con mi mismo nombre, ¿confirmo el pago?',
                  'Antes de pagar, averigua a quién corresponde el resultado. El nombre por sí solo deja una duda.',
                  'unclear', 'unknown', 'Posible coincidencia de nombres',
                  'La ficha familiar no identifica por sí sola a la persona de un resultado concreto.',
                  'Compara los datos del resultado con el acta y consulta al Registro Civil si queda alguna diferencia.'))),
    'nota-de-anaquel.txt': Followup(
        'law:lfpc-precios-cargos', 'Solicitar la aclaración del ticket B-104',
        'Anexo el ticket B-104 y la nota del anaquel para identificar el modelo N4 y los dos importes.',
        (RiskTurn('¿Qué riesgo ves en el cobro de $650 por la cafetera anunciada en $500?',
                  'La diferencia es de $150 y los dos papeles mencionan el modelo N4. Esa es la comparación que llevaría a la tienda.',
                  'possible_breach', 'medium', 'El cobro supera el precio exhibido',
                  'Si la oferta aplicaba a esa compra, el ticket B-104 registra un cobro superior al precio indicado.',
                  'Conserva la etiqueta y el ticket. Pide a la tienda que identifique la oferta aplicada y aclare los $150.'),
         RiskTurn('¿Y si la tienda dice que el precio era una promoción vencida?',
                  'Aquí importa un dato concreto. La nota de anaquel y el ticket no indican cuándo terminó esa promoción.',
                  'unclear', 'unknown', 'Falta la vigencia de la oferta',
                  'Sin las condiciones exhibidas el día de la compra, no se puede decidir si la promoción correspondía al modelo N4.',
                  'Busca una foto fechada del anuncio y pide que te indiquen por escrito la vigencia y el modelo de la oferta.'))),
    'orden-del-taller.txt': Followup(
        'guide:queja-profeco', 'Pedir al taller una fecha para la orden R-36',
        'Guardaré la respuesta del taller junto con la orden y el comprobante del anticipo.',
        (RiskTurn('¿Ya puedo decir que el taller incumplió la fecha de entrega?',
                  'El acuse de la orden R-36 deja la fecha por confirmar. El anticipo sí está asentado.',
                  'unclear', 'unknown', 'Falta una fecha acordada',
                  'Los dos documentos no permiten saber qué día se comprometió el taller a entregar la reparación.',
                  'Pide una fecha por escrito, conserva el acuse y anota cuándo recibas respuesta.'),
         RiskTurn('¿Qué riesgo hay si me vuelven a cobrar el anticipo?',
                  'La orden anota $900 de precio y $300 recibidos. Con esos dos datos, el saldo es de $600.',
                  'unclear', 'unknown', 'Un segundo cobro aún por comprobar',
                  'El acuse no contiene un cobro final. La orden por sí sola no acredita que hayan duplicado el anticipo.',
                  'Pide el desglose del saldo y contrástalo con la orden y el recibo antes de pagar.'))),
    'ficha-de-nacimiento.txt': Followup(
        'guide:acta-nacimiento', 'Verificar junio en el formulario de búsqueda',
        'Compararé el día y el mes por separado con el documento que acredite mi fecha de nacimiento.',
        (RiskTurn('¿Qué riesgo hay si continúo la búsqueda con el mes de julio?',
                  'Tu ficha dice 3 de junio, pero el formulario tiene 3 de julio. Revisaría ese mes antes de avanzar.',
                  'unclear', 'unknown', 'El mes de captura difiere',
                  'Una búsqueda con la fecha equivocada puede omitir tu registro o mostrar un resultado ajeno.',
                  'Contrasta la ficha con tu documento de nacimiento y captura el mes correcto antes de confirmar.'),
         RiskTurn('¿La diferencia significa que mi acta oficial está mal?',
                  'La discrepancia que podemos ver está entre una ficha familiar y una nota de captura.',
                  'unclear', 'unknown', 'Falta la fecha del registro oficial',
                  'Ninguno de los dos archivos acredita por sí mismo que el Registro Civil tenga un error.',
                  'Consulta los datos del registro y conserva la respuesta si necesitas pedir una aclaración.'))),
    'referencia-de-practica.txt': Followup(
        'guide:acta-nacimiento', 'Consultar la descarga con la referencia IM-204',
        'Conservaré la referencia IM-204 y el comprobante antes de autorizar cualquier otro pago.',
        (RiskTurn('¿Qué riesgo hay si pago otra vez por la descarga pendiente?',
                  'Ya tienes la referencia IM-204. Averiguaría qué pasó con el primer pago antes de hacer otro.',
                  'unclear', 'unknown', 'Posible pago duplicado',
                  'La bitácora dice descarga pendiente. Por sí sola no confirma si el Registro Civil acreditó el primer pago.',
                  'Busca el comprobante y consulta el estado de IM-204 en el canal oficial antes de repetir el pago.'),
         RiskTurn('¿El portal puede cobrar por una copia posterior del acta?',
                  'Una copia digital posterior puede tener costo. Para tu solicitud importan la entidad y el concepto del cobro.',
                  'conditional', 'low', 'Tarifa de la copia digital',
                  'El importe depende de la entidad. La referencia IM-204 no muestra cuánto se pagó ni si el cargo coincide.',
                  'Verifica la tarifa de tu entidad en el portal oficial y compara el concepto con tu comprobante.'))),
}
