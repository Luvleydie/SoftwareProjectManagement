"""Build the editable user manual from verified, synthetic UI screenshots.

Run with the Codex document runtime's Python (python-docx and Pillow).
Render with documents/render_docx.py --emit_pdf before distributing.
"""
from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / 'Documentation' / 'manual-assets'
OUT = ROOT / 'output' / 'docx' / 'Manual-de-usuario-juridIA.docx'
doc = Document()
section = doc.sections[0]
section.page_width, section.page_height = Inches(8.5), Inches(11)
section.top_margin = section.bottom_margin = Inches(.68)
section.left_margin = section.right_margin = Inches(.75)
section.header_distance = section.footer_distance = Inches(.3)
for name in ('Normal', 'Title', 'Subtitle', 'Heading 1', 'Heading 2', 'Heading 3', 'Caption', 'List Number', 'List Bullet'):
    style = doc.styles[name]
    style.font.name = 'Arial'
    style.font.color.rgb = RGBColor(0, 0, 0)
    for border in style.element.xpath('.//w:pBdr'):
        border.getparent().remove(border)
    style.element.get_or_add_rPr().append(OxmlElement('w:lang'))
    style.element.rPr[-1].set(qn('w:val'), 'es-MX')
    style.paragraph_format.space_after = Pt(7)
    style.paragraph_format.line_spacing = 1.12
doc.styles['Normal'].font.size = Pt(11)
doc.styles['Title'].font.size = Pt(32)
doc.styles['Subtitle'].font.size = Pt(14)
doc.styles['Heading 1'].font.size = Pt(23)
doc.styles['Heading 1'].paragraph_format.space_before = Pt(0)
doc.styles['Heading 1'].paragraph_format.space_after = Pt(14)
doc.styles['Heading 2'].font.size = Pt(13)
doc.styles['Heading 2'].paragraph_format.space_before = Pt(10)
doc.styles['Caption'].font.size = Pt(9)
doc.styles['Caption'].font.bold = False
doc.styles['Caption'].font.color.rgb = RGBColor.from_string('555555')
doc.styles['Caption'].paragraph_format.space_after = Pt(12)
header = section.header.paragraphs[0]
header.text = 'juridIA   /   Manual de usuario'
header.runs[0].font.size = Pt(9)
footer = section.footer.paragraphs[0]
footer.alignment = WD_ALIGN_PARAGRAPH.RIGHT
footer.add_run('Edición del 1 de diciembre de 2026    ·    ')
for field in ('PAGE', 'NUMPAGES'):
    if field == 'NUMPAGES':
        footer.add_run(' / ')
    node = OxmlElement('w:fldSimple'); node.set(qn('w:instr'), field); footer._p.append(node)
for run in footer.runs:
    run.font.size = Pt(8)
doc.core_properties.title = 'Manual de usuario de juridIA'
doc.core_properties.subject = 'Uso de cuentas, trámites, documentos y asistencia con IA'
doc.core_properties.author = 'Proyecto juridIA'
doc.core_properties.keywords = 'manual, juridIA, México, documentos, Gemini, OpenAI'


def p(text, style=None):
    return doc.add_paragraph(text, style)


def heading(text):
    doc.add_heading(text, level=2)


def page(title):
    doc.add_page_break()
    doc.add_heading(title, level=1)


def steps(items):
    numbering = doc.part.numbering_part.element
    nums = [int(n.get(qn('w:numId'))) for n in numbering.findall(qn('w:num'))]
    num_id = max(nums, default=0) + 1
    node = OxmlElement('w:num'); node.set(qn('w:numId'), str(num_id))
    abstract = OxmlElement('w:abstractNumId'); abstract.set(qn('w:val'), '7'); node.append(abstract)
    override = OxmlElement('w:lvlOverride'); override.set(qn('w:ilvl'), '0')
    start = OxmlElement('w:startOverride'); start.set(qn('w:val'), '1'); override.append(start); node.append(override)
    numbering.append(node)
    for item in items:
        para = p(item, 'List Number')
        props = para._p.get_or_add_pPr(); numpr = OxmlElement('w:numPr')
        level = OxmlElement('w:ilvl'); level.set(qn('w:val'), '0'); numpr.append(level)
        nid = OxmlElement('w:numId'); nid.set(qn('w:val'), str(num_id)); numpr.append(nid); props.append(numpr)


def picture(name, caption, max_height=3.6, max_width=7.0):
    path = ASSETS / name
    with Image.open(path) as img:
        ratio = img.width / img.height
    width = min(max_width, max_height * ratio)
    para = p('')
    para.paragraph_format.keep_with_next = True
    para.paragraph_format.space_after = Pt(4)
    para.alignment = WD_ALIGN_PARAGRAPH.CENTER
    para.add_run().add_picture(str(path), width=Inches(width))
    cap = p(caption, 'Caption'); cap.alignment = WD_ALIGN_PARAGRAPH.CENTER


def table(headers, rows, widths):
    tbl = doc.add_table(rows=1, cols=len(headers))
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    tbl.autofit = False
    for col, width in zip(tbl.columns, widths):
        col.width = Inches(width)
    for cell, title in zip(tbl.rows[0].cells, headers):
        cell.text = title
    for values in rows:
        for cell, value in zip(tbl.add_row().cells, values):
            cell.text = str(value)
    for index, row in enumerate(tbl.rows):
        trpr = row._tr.get_or_add_trPr(); trpr.append(OxmlElement('w:cantSplit'))
        if index == 0:
            trpr.append(OxmlElement('w:tblHeader'))
        for cell, width in zip(row.cells, widths):
            cell.width = Inches(width)
            cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
            props = cell._tc.get_or_add_tcPr()
            borders = OxmlElement('w:tcBorders')
            for side in ('top', 'left', 'bottom', 'right'):
                edge = OxmlElement('w:' + side)
                for key, val in [('val', 'single'), ('sz', '5'), ('color', 'D9D9D9')]:
                    edge.set(qn('w:' + key), val)
                borders.append(edge)
            props.append(borders)
            shade = OxmlElement('w:shd'); shade.set(qn('w:fill'), '333333' if index == 0 else ('F5F5F5' if index % 2 == 0 else 'FFFFFF')); props.append(shade)
            margins = OxmlElement('w:tcMar')
            for side in ('top', 'left', 'bottom', 'right'):
                edge = OxmlElement('w:' + side); edge.set(qn('w:w'), '95'); edge.set(qn('w:type'), 'dxa'); margins.append(edge)
            props.append(margins)
            for para in cell.paragraphs:
                para.paragraph_format.space_after = Pt(1)
                para.paragraph_format.line_spacing = 1.08
                for run in para.runs:
                    run.font.size = Pt(10)
                    run.font.bold = index == 0
                    run.font.color.rgb = RGBColor.from_string('FFFFFF' if index == 0 else '000000')
    p('').paragraph_format.space_after = Pt(1)


p('Manual de usuario de juridIA', 'Title')
p('Trámites y documentos con asistencia de IA', 'Subtitle')
p('Guía de la aplicación local para México\nEdición del 1 de diciembre de 2026')
picture('mvp-login.png', 'Pantalla de acceso con el diseño inspirado en Better Call Saul.', max_height=3.8)
heading('Qué aprenderás')
p('Esta guía te acompaña desde la creación de tu cuenta hasta la preparación de un expediente, la lectura de fotos y la consulta de documentos con IA. Está dirigida a las personas que usarán la aplicación, sin necesidad de conocimientos de programación.')
p('El catálogo inicial cubre preparación de correcciones de CURP, copias de actas de nacimiento y quejas de consumo. La aplicación organiza información; no presenta solicitudes ante las autoridades ni acredita la autenticidad de tus documentos.')
p('Las capturas contienen datos ficticios y respuestas simuladas de pruebas de interfaz. El proveedor visible puede diferir del configurado en tu instalación. El diseño es una referencia académica a Better Call Saul, sin afiliación con la serie.', 'Caption')

page('1 Comenzar y encontrar cada función')
p('Abre http://127.0.0.1:5173/ en la computadora donde está instalado el proyecto. Si no carga, sigue el arranque de la página 14. Usa la misma dirección al volver para conservar la sesión del navegador.')
heading('Primer recorrido')
steps(['Crea tu cuenta y completa Mi perfil.', 'En Trámites, elige una guía; también puedes crear un expediente desde Expedientes.', 'Añade los documentos y revisa su lectura. Corrige los errores de transcripción antes de consultar.', 'Prepara la búsqueda semántica, elige documentos en Chat y autoriza su envío al proveedor indicado.', 'Revisa las fuentes, guarda tus pendientes y exporta lo que necesites.'])
table(['Sección', 'Para qué sirve', 'Página'], [
    ('Mi perfil', 'Datos del titular para comparar con las fotos.', '3'),
    ('Trámites y Expedientes', 'Requisitos, contexto y estado de preparación.', '4'),
    ('Documentos', 'Fotos, archivos y lectura corregida.', '5 a 8'),
    ('Chat', 'Preguntas con contexto y fuentes.', '9'),
    ('Borradores', 'Escritos editables y versiones anteriores.', '10'),
    ('Pendientes e Historial', 'Próximos pasos y actividad de tu cuenta.', '11'),
    ('Configuración', 'Conexión, exportación, manual y cierre de sesión.', '12'),
    ('Solución de problemas', 'Errores habituales y cómo continuar.', '13'),
    ('Arranque local', 'Servicios, puertos y proveedores de IA.', '14'),
    ('Documentos de práctica', 'Ejemplos con diferencias e historial de revisión.', '15'),
], [1.65, 4.55, .8])
p('En una pantalla pequeña, la navegación pasa a la parte superior. Los nombres y las funciones son los mismos. Los iconos de lápiz, papelera y marca de verificación tienen etiquetas accesibles al usar teclado o lector de pantalla.')

page('2 Crear tu cuenta y completar el perfil')
steps(['Pulsa ¿Primera vez? Crea una cuenta. Escribe tu nombre, correo y una contraseña de al menos 12 caracteres.', 'Selecciona Crear cuenta. Después podrás entrar con ese correo y contraseña.', 'Abre Mi perfil, completa los datos del titular y pulsa Guardar perfil. Los campos que no tengas pueden quedar vacíos.'])
picture('mvp-profile.png', 'Mi perfil guarda los datos que se contrastan con las fotografías.', max_height=3.2)
heading('Datos que debes revisar')
p('Escribe el nombre tal como aparece en tus documentos. Si introduces una CURP, debe tener 18 caracteres y un formato válido. La fecha de nacimiento debe ser una fecha real y no futura. El domicilio ayuda a comparar comprobantes; las abreviaturas pueden generar avisos que debes revisar.')
p('Guardar el perfil actualiza las comparaciones existentes sin volver a escanear las fotos. No cambia el contenido de los archivos. El nombre de la cuenta que aparece en el menú y el nombre del titular de Mi perfil son datos distintos.')
p('Guarda tu contraseña en un lugar seguro. Esta versión no envía correos de verificación ni ofrece recuperación de contraseña. Cada cuenta tiene su propio espacio; utiliza una cuenta diferente si necesitas separar titulares o proyectos.')

page('3 Preparar trámites y expedientes')
picture('manual-catalog.png', 'El catálogo contiene tres guías iniciales con sus autoridades de referencia.', max_height=1.8)
steps(['Abre Trámites y pulsa Preparar este trámite en la guía que necesitas.', 'Completa el nombre del expediente, estado, municipio y fecha de referencia. Añade contexto si es útil y guarda.', 'Selecciona el expediente en Mis trámites. Revisa los requisitos marcados como requeridos u opcionales.', 'Usa Añadir foto en el requisito correspondiente y revisa las observaciones. Consulta los enlaces oficiales antes de acudir a la autoridad.'])
picture('manual-checklist.png', 'Los requisitos distinguen documentos pendientes, por revisar y sin diferencias detectadas.', max_height=2.35)
p('Para un asunto que no corresponde al catálogo, usa Expedientes → Nuevo expediente. Allí puedes editar el contexto, consultar con IA y abrir Pendientes. Mantén separados los asuntos para evitar mezclar documentos.')
p('El estado En preparación, En revisión o Completado es una marca que tú asignas. No representa aprobación oficial. La fecha de referencia y las fechas de pendientes no calculan plazos legales.')

page('4 Fotografiar y guardar documentos')
steps(['Desde un requisito pulsa Añadir foto, o abre Documentos → Fotografiar documento.', 'Selecciona el expediente y el tipo de documento. Usa Tomar foto o Elegir imagen.', 'Revisa la vista previa y el nombre. Autoriza el envío al proveedor de IA que aparece en pantalla.', 'Pulsa Guardar y analizar foto. Espera a que termine y abre el documento para revisar lo leído.'])
picture('mvp-photo-upload.png', 'Vista previa de una imagen sintética. El consentimiento es necesario para enviarla a la IA.', max_height=3.8)
p('Coloca el documento completo sobre una superficie plana y toma la foto de frente, con buena luz y sin reflejos. Si tiene dos caras, añade cada una como un documento separado con un nombre claro.')
p('Se admiten JPG, PNG y WebP. El selector acepta hasta 20 MB; prepara una copia de hasta 2000 píxeles y comprueba el límite de 6 MB. La copia guardada se normaliza a JPEG y elimina metadatos como la ubicación GPS. Conserva por tu cuenta la foto original si la necesitas.')
p('En computadora, Tomar foto puede abrir el selector de archivos. En un móvil compatible puede abrir la cámara. HEIC necesita convertirse a JPG. Si la IA falla, la foto puede quedar guardada con lectura pendiente; no la subas de nuevo antes de comprobarlo.')

page('5 Interpretar la revisión de una foto')
picture('manual-review.png', 'Ejemplo de una discrepancia entre el nombre del perfil y la lectura de una identificación.', max_height=4.0)
table(['Aviso', 'Qué hacer'], [
    ('Sin diferencias detectadas', 'Comprueba también la imagen. Solo indica que la comparación disponible no encontró diferencias.'),
    ('Revisión pendiente o lectura incierta', 'Revisa los campos y toma una foto más clara si falta texto o hay reflejos.'),
    ('Un dato no coincide', 'Contrasta la foto, Mi perfil y los otros documentos. No cambies un dato solo para quitar el aviso.'),
    ('Foto guardada sin lectura', 'Comprueba la conexión. Autoriza un nuevo envío y pulsa Volver a escanear.'),
], [2.15, 4.85])
p('Comparar con mi perfil recalcula los avisos sin enviar otra vez la foto a la IA. Volver a escanear solicita una lectura nueva al proveedor. Un intento fallido conserva una lectura anterior disponible. Ni la lectura ni el estado del requisito autentican el documento.')

page('6 Corregir una lectura equivocada')
p('La IA o la extracción de un archivo pueden confundir una letra, una fecha o una línea. Usa la corrección para transcribir lo que sí aparece en el documento. Este cambio no modifica la foto ni el archivo original.')
steps(['Abre el documento y pulsa Corregir lectura.', 'Corrige Texto leído. En una foto con campos extraídos también puedes corregir nombre, CURP, nacimiento, domicilio y vigencia.', 'Escribe el Motivo de la corrección y pulsa Guardar corrección.', 'Comprueba la marca Lectura corregida y vuelve a preparar la búsqueda semántica del documento si vas a consultarlo.'])
picture('manual-correction.png', 'El formulario exige un motivo y conserva la lectura previa a la primera corrección.', max_height=3.45)
p('Al guardar, se eliminan el índice semántico y las consultas que dependían de esa lectura para evitar citas desactualizadas. La actividad registra la revisión; el documento muestra el último motivo y permite consultar la lectura anterior a la primera corrección.')
p('Corregir manualmente no aumenta la confianza de la IA ni convierte una foto ilegible en una verificación válida. Una nueva lectura de IA exitosa reemplaza la lectura corregida. Si otra pestaña cambió el documento, cierra y vuelve a abrirlo antes de editar. Puedes corregir hasta 100 000 caracteres por lectura.')

page('7 Importar archivos y preparar la búsqueda')
steps(['En Documentos, selecciona Expediente para el documento.', 'Usa Seleccionar archivo para cargar TXT, PDF o DOCX. Revisa el texto extraído y corrígelo si hace falta.', 'En Búsqueda semántica del expediente, revisa qué documentos están pendientes.', 'Autoriza el envío del texto al proveedor y pulsa Preparar búsqueda semántica. Espera al indicador de documentos preparados.'])
picture('manual-vectors.png', 'El panel muestra los documentos y fragmentos preparados para buscar por significado.', max_height=2.25)
table(['Formato', 'Límite', 'Uso'], [('TXT', '1 MB', 'Texto legible sin contenido binario.'), ('PDF y DOCX', '6 MB', 'Extracción local de texto y descarga del archivo original.'), ('PDF escaneado', 'Sin OCR de PDF', 'Si no contiene texto, fotografía las páginas necesarias.')], [1.3, 1.25, 4.45])
p('La búsqueda semántica transforma fragmentos en vectores para encontrar contenido por significado. Prepararla no entrena ni modifica el modelo de IA. Los índices se guardan por cuenta y expediente; en Chat debes seleccionar qué documentos usar.')
p('Los documentos sin cambios reutilizan su índice. Si hay muchos, se preparan hasta 20 por lote y puedes repetir el proceso. Si la búsqueda semántica no está disponible, la consulta puede usar fragmentos por palabras clave; el detalle de la respuesta indica el método utilizado.')

page('8 Consultar a la IA')
steps(['Abre Chat y crea un Nuevo chat cuando cambies de asunto.', 'Despliega Contexto y documentos. Elige un expediente y marca únicamente los archivos que necesitas consultar.', 'Escribe una pregunta concreta. Autoriza el envío al proveedor indicado y pulsa Enviar; también puedes usar Enter. Mayús y Enter inserta una línea nueva.', 'Lee la respuesta y abre Fuentes y detalles para revisar fragmentos, enlaces, límites y tiempos de respuesta.'])
picture('manual-chat.png', 'Ejemplo de interfaz con una respuesta simulada. Las respuestas reales dependen del proveedor configurado.', max_height=3.5)
heading('Preguntas que ayudan')
p('Para un documento: «¿Qué fecha de entrega aparece en el archivo seleccionado? Cita el fragmento». Para una guía: «¿Qué debo revisar para preparar una corrección de CURP?». Añade los hechos relevantes sin incluir datos personales que no sean necesarios.')
p('Las conversaciones guardadas aparecen en la lista del chat. Exportar respuesta descarga un TXT. Una fuente oficial y un documento privado tienen etiquetas diferentes: un contrato o una fotografía no son una ley.')
p('Mientras la IA responde verás el tiempo transcurrido. Evita reenviar varias veces. Si aparece un error, revisa Configuración y vuelve a intentar cuando el proveedor esté disponible. Revisa cualquier respuesta antes de actuar: el catálogo es limitado y la IA puede equivocarse.')

page('9 Crear y revisar borradores')
steps(['Abre Borradores → Nuevo borrador y selecciona el expediente.', 'Elige Plantilla editable sin IA o Redactar con IA. Indica tipo de escrito, partes y condiciones conocidas. Para usar IA, autoriza el envío del contexto.', 'Crea la ficha o genera el borrador. Revisa el contenido editable y completa los datos pendientes.', 'Pulsa Guardar versión. El editor permanece abierto y muestra la nueva versión. Usa Exportar TXT para descargar el texto.'])
picture('manual-draft.png', 'El historial conserva las versiones anteriores del escrito.', max_height=3.5)
heading('Recuperar contenido anterior')
p('Pulsa Historial de versiones y selecciona una versión para verla. Usar este contenido la lleva al editor; todavía debes pulsar Guardar versión para conservarla como una revisión nueva. La recuperación no borra las versiones posteriores.')
p('La plantilla funciona sin IA. Un borrador generado usa el contexto del expediente, las partes y las condiciones que escribes en el formulario; no debe asumirse que incorpora todos los documentos de la cuenta.')
p('El texto es preliminar. Comprueba personas, fechas, hechos y campos sin resolver antes de entregarlo a una autoridad, firmarlo o utilizarlo. La aplicación no ofrece firma electrónica ni presenta el escrito por ti.')

page('10 Organizar pendientes y consultar actividad')
picture('mvp-tasks.png', 'Un pendiente con fecha elegida por el usuario y acciones para completar, editar o eliminar.', max_height=1.75)
steps(['Abre Pendientes desde la tarjeta de un expediente o al final de su trámite seleccionado.', 'Pulsa Añadir pendiente, escribe el próximo paso y, si quieres, una fecha prevista y notas.', 'Guarda. Usa la marca de verificación para completarlo; Mostrar completados permite verlo y reabrirlo.', 'El lápiz edita el pendiente. La papelera solicita confirmar su eliminación.'])
p('Fecha pasada indica que venció tu fecha personal. No es un cálculo jurídico. Los pendientes aparecen dentro de la aplicación; esta versión no envía avisos por correo ni notificaciones al teléfono. Si otra pestaña modificó uno, usa Actualizar lista antes de volver a guardarlo.')
heading('Historial de la cuenta')
picture('manual-history.png', 'La actividad identifica operaciones de tu cuenta sin mezclar expedientes de otras personas.', max_height=2.1)
p('Historial muestra acciones como guardar documentos, actualizar el perfil o corregir una lectura. La pantalla muestra hasta 500 registros recientes. Para el contenido de una conversación entra en Chat; para las revisiones de un escrito usa Historial de versiones en Borradores.')

page('11 Descargar tus datos y cerrar sesión')
steps(['En Configuración, pulsa Exportar datos. Se descarga un archivo JSON con perfil, expedientes, textos, consultas, borradores, versiones, pendientes e historial.', 'Descarga por separado los archivos desde Documentos. En una foto, Abrir foto guardada permite ver la copia normalizada que conserva la aplicación.', 'Exporta respuestas y borradores en TXT cuando necesites leerlos sin la aplicación.', 'Al terminar en un equipo compartido, pulsa Cerrar sesión en Configuración.'])
picture('mvp-settings.png', 'Configuración reúne la exportación, conexión, manual y cierre de sesión.', max_height=3.0)
heading('Qué guarda la instalación')
p('Los datos se vinculan a tu cuenta en la base local. Recargar el navegador no borra el expediente. El JSON es una exportación de datos, no una copia completa de seguridad: no contiene los archivos binarios y esta versión no tiene un botón para restaurarlo.')
p('La foto se envía al proveedor cuando autorizas su lectura; preparar búsqueda semántica envía el texto; el chat envía el mensaje, contexto, fragmentos elegidos e historial pertinente. La importación de PDF y DOCX extrae texto localmente. Corregir una lectura y comparar con el perfil no llaman a la IA.')
p('Eliminar un documento descarta sus índices y consultas dependientes. Eliminar un expediente también elimina sus documentos, borradores, pendientes y actividad asociada. Exporta antes lo que necesites conservar. La instalación es de desarrollo y todavía no incluye MFA, recuperación de cuenta ni cifrado de archivos en reposo.')

page('12 Resolver problemas habituales')
table(['Qué observas', 'Cómo continuar'], [
    ('La página no abre', 'Ejecuta iniciar.cmd desde bettercallsaul. Usa http://127.0.0.1:5173/ y revisa que MySQL esté encendido.'),
    ('No puedes entrar', 'Comprueba correo y contraseña. Si la sesión terminó, inicia sesión de nuevo. No existe recuperación por correo en esta versión.'),
    ('La IA tarda o devuelve un error', 'Espera al resultado o al aviso. Revisa Configuración y tu conexión a internet. El proveedor puede tener límites, saturación o falta de saldo.'),
    ('Enviar está deshabilitado', 'Escribe un mensaje, comprueba el estado de IA y marca la autorización del proveedor que aparece.'),
    ('La imagen no se admite', 'Usa JPG, PNG o WebP y respeta el tamaño. Convierte HEIC. Para leer texto usa PDF, DOCX o TXT.'),
    ('PDF sin texto extraíble', 'Comprueba que no sea una imagen escaneada o un PDF protegido. Fotografía las páginas necesarias.'),
    ('El nombre o CURP no coincide', 'Revisa el archivo, el perfil y los demás documentos. Corrige una transcripción solo si el original lo justifica.'),
    ('El recurso cambió al guardar', 'Otra pestaña o una operación anterior modificó el dato. Actualiza la lista o vuelve a abrir el documento.'),
    ('La consulta desapareció', 'Si se corrigió o eliminó un documento usado por esa consulta, se descartó para evitar citas antiguas. Consulta de nuevo.'),
    ('El índice vuelve a estar pendiente', 'La lectura cambió o el proveedor de embeddings es diferente. Revisa el texto y prepara otra vez la búsqueda.'),
], [2.15, 4.85])
heading('Antes de reportar un error')
p('Anota la sección, la acción que realizaste y el mensaje mostrado. Si compartes una captura, oculta nombres, CURP, domicilios, documentos y claves API. No publiques tu archivo backend/.env. La persona que mantiene el proyecto puede revisar los registros locales para identificar el fallo.')

page('13 Arrancar la instalación local')
p('Esta sección sirve para la computadora donde ya está preparado el repositorio. La aplicación usa React y FastAPI con MySQL. Apache no sirve estas pantallas durante el desarrollo; sus puertos 80 y 443 pueden permanecer como están en XAMPP.')
steps(['En XAMPP, comprueba que MySQL está funcionando en el puerto 3306.', 'Abre la carpeta bettercallsaul y ejecuta iniciar.cmd. El iniciador utiliza el entorno de Python de esta carpeta y deja los servicios en segundo plano.', 'Abre http://127.0.0.1:5173/. En Configuración, comprueba base de datos y proveedor de IA.', 'Para detener los servicios de esta aplicación, ejecuta detener.ps1 desde PowerShell. No cierra MySQL ni Apache.'])
table(['Servicio', 'Dirección o puerto'], [('Aplicación', 'http://127.0.0.1:5173/'), ('API y estado', 'http://127.0.0.1:8000/api/health'), ('MySQL de XAMPP', '127.0.0.1:3306'), ('Apache de XAMPP', '80 y 443; sin cambios')], [2.6, 4.4])
heading('Comando de arranque desde PowerShell')
p('& "C:\\Users\\DiegoLopez\\Desktop\\bettercallsaul\\iniciar.cmd"')
p('No es necesario activar .venv para usar este iniciador. El error Unexpected token ) se debe a un paréntesis de cierre sin su apertura. Evita copiar las barras invertidas o el texto de History restored que aparecieron en conversaciones anteriores. Usa la carpeta bettercallsaul; la copia Bautista es otra instalación.')
heading('Configuración de IA')
p('Las claves viven únicamente en backend/.env, excluido de Git. Esta instalación está configurada para Gemini; el código también admite OpenAI. No utiliza Ollama. La clave y el modelo deben estar habilitados en la cuenta del proveedor y tener cuota disponible. Configurado indica que existe una clave; Verificado requiere una llamada exitosa.')
p('La búsqueda semántica utiliza un modelo de embeddings y guarda vectores de los textos. No descarga un modelo local ni reentrena ChatGPT o Gemini. Cambiar de proveedor o de modelo puede requerir preparar los índices de nuevo.')
p('Para una instalación nueva o cambios de servidor, consulta README.md y preparar.ps1. Mantén los secretos en el servidor; nunca los pegues en el frontend ni en el manual.')

page('14 Probar documentos y revisar resultados')
p('En Documentos, pulsa Probar con ejemplos. Se crea un expediente privado de práctica con tres imágenes ficticias. Tu perfil no cambia: los ejercicios se comparan con el titular de referencia que aparece en el panel.')
table(['Ejemplo', 'Qué debes comprobar'], [
    ('Datos coincidentes', 'Nombre, CURP y nacimiento coinciden con la referencia; la vigencia no ha pasado.'),
    ('Datos diferentes', 'La revisión debe señalar diferencias de nombre y CURP.'),
    ('Vigencia vencida', 'La fecha impresa está en el pasado y debe aparecer un aviso de vencimiento.'),
], [2.0, 5.0])
steps(['Revisa las imágenes y el resultado esperado de cada ejercicio.', 'Autoriza el envío a Gemini u OpenAI y pulsa Analizar ejemplos con IA. Se leen uno por uno; espera a que termine cada solicitud.', 'Compara el resultado observado con el esperado. Abre un documento para revisar los campos leídos y los avisos concretos.', 'Despliega Historial de revisiones. Comprueba la fecha, el resultado y los datos de cada lectura o comparación. Recarga y vuelve a abrir el documento para confirmar que permanecen guardados.'])
if (ASSETS / 'practice-results.png').exists():
    picture('practice-results.png', 'Ejercicios de práctica con resultados observados y acceso al detalle.', max_height=2.7)
p('El resultado esperado es una guía del ejercicio, no una respuesta de la IA. Si el proveedor falla o no puede leer un campo, la aplicación conserva el aviso; no lo sustituye por una respuesta preparada. Un documento sintético puede recibir observaciones adicionales precisamente porque no es oficial.')
p('Comparar con titular de ejemplo recalcula la comparación sin una llamada nueva a IA. Volver a escanear sí solicita una lectura nueva. El historial permite distinguir lecturas, comparaciones y correcciones manuales; no certifica autenticidad ni aceptación de un trámite.')

OUT.parent.mkdir(parents=True, exist_ok=True)
doc.save(OUT)
print(OUT)
