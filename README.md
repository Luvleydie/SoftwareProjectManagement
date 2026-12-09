# Better Call Saul

<img src="frontend/public/series/better-call-saul-logo.svg" alt="Logotipo de Better Call Saul" width="205">

Better Call Saul te ayuda a preparar una corrección de CURP, solicitar una copia de tu acta de nacimiento o reunir la evidencia para una queja individual ante PROFECO. Puedes fotografiar un documento, revisar qué leyó la IA y comprobar si el nombre, la CURP y la vigencia concuerdan con tu expediente.

Cada cuenta conserva sus documentos, consultas e historial en MySQL de XAMPP. La aplicación usa React, FastAPI y un proveedor de IA en la nube.

La entrega A7 incluye el informe de cierre y el presupuesto. [Entrega académica](Software_Project/README.md) · [Presentación original de cierre](Software_Project/05_Project_Closure/Better_Call_Saul_Presentation.pptx) · [Créditos de las imágenes de la serie](frontend/public/series/SOURCES.md).

La presentación A7 reúne en 12 diapositivas dos consultas de riesgos, una captura del índice semántico y un ejemplo de cómo Gemini recupera y cita un documento. Compara tres tamaños de servidor y desglosa los precios de instalación, desarrollo y operación. Las notas identifican las fuentes y explican los supuestos del presupuesto. [PowerPoint editable](Software_Project/05_Project_Closure/Better_Call_Saul_A7_Exposicion_ampliada.pptx) · [Ver en PDF](Software_Project/05_Project_Closure/Better_Call_Saul_A7_Exposicion_ampliada.pdf)

## Explorar perfiles de práctica

En la pantalla de acceso, pulsa **Explorar perfiles de práctica** y elige a Marina (corrección de CURP), Bruno (compra y garantía) o Inés (copia de acta). Cada perfil abre su propio espacio con expedientes, documentos, borradores, conversaciones de ejemplo e historial. Puedes editar sus datos y retomarlos desde el mismo navegador mientras conserves las cookies de la aplicación. **Cambiar de perfil**, debajo del nombre en el menú, te devuelve al selector. Para entrar a tu cuenta habitual, pulsa **Volver al acceso**.

En **Expedientes**, pulsa **Ver documentos** para abrir los PDF adjuntos a cada caso. Por ejemplo, el acta de Marina dice **Vega** y su constancia de CURP dice **Vera**. Los documentos llevan una marca de ficción en la página. Las seis notas adicionales de los perfiles se redactaron con Gemini 3.5 Flash-Lite a partir de los datos inventados de cada caso.

Con tu propia cuenta puedes elegir **Expedientes → Trámite de ejemplo → Abrir ejemplo**. Elige CURP, acta o PROFECO para ver los archivos de esa práctica y pulsa **Revisar este trámite** para comprobar sus requisitos.

En **Historial**, elige **Chats de riesgo** y pulsa **Abrir chat** para ver la pregunta, el hallazgo, la medida sugerida y sus fuentes. Cada perfil de práctica incluye dos conversaciones de riesgo sobre sus propios expedientes, además de consultas documentales, pendientes y versiones de borradores. Las cuentas personales reciben dos ejemplos identificados como tales sobre una diferencia de precio y el cobro de una segunda copia del acta. Puedes leerlos sin enviar datos a Gemini.

Para seguir un expediente, selecciónalo en el filtro de **Historial**. También puedes consultar documentos y revisiones, borradores, pendientes o cambios de perfil por separado. **Cargar actividad anterior** muestra los movimientos más antiguos.

Los turnos iniciales se identifican como **Consulta de ejemplo** y **Respuesta de ejemplo**. Para hacer una pregunta nueva a Gemini, elige el expediente y los documentos que quieres compartir y autoriza el envío en el chat.

## Consultar a Saul o revisar un riesgo

En **Chat** elige **Consulta con Saul** para conversar sobre tus trámites. En **Revisar riesgos** puedes describir un cobro, una condición o una discrepancia. Si la pregunta depende de un archivo, abre **Contexto y documentos**, elige su expediente y marca el archivo. Autoriza el envío a Gemini y pulsa **Enviar**.

Cada hallazgo explica a quién afecta, qué se puede hacer y qué pasaje lo respalda. El chat distingue entre un posible incumplimiento, una práctica permitida bajo condiciones y un caso donde faltan datos. Puedes volver a la conversación desde el historial del chat o exportar la respuesta desde sus detalles. [Ejemplo con un ticket](Documentation/capturas/riesgo-precio.png) · [Ejemplo con una segunda copia del acta](Documentation/capturas/riesgo-acta.png)

En **Ejemplos para el chat**, pulsa **Enviar** para consultar una muestra con Gemini. En **Archivos** puedes descargar el PDF ficticio de un ticket con su etiqueta, una orden de reparación, un cotejo de apellidos o una solicitud de copia de acta. El archivo elegido se conserva como referencia para las preguntas de seguimiento. También puedes abrir esta sección desde **Documentos → Archivos de ejemplo para el chat**.

En **Trámites**, pulsa **Ver qué necesitas** para consultar los datos, documentos requeridos y apoyos opcionales de cada guía, o **Enviar** para pedir al chat que explique los pasos. Las guías cubren corrección de CURP, copia de acta de nacimiento y quejas ante PROFECO. Puedes leer los requisitos antes de crear un expediente. [RENAPO](https://www.gob.mx/segob/renapo/acciones-y-programas/clave-unica-de-registro-de-poblacion-curp-142226) · [Registro Civil](https://www.miregistrocivil.gob.mx/public/actas/commons/RequisitosTramites.xhtml?idTramite=1) · [PROFECO](https://www.gob.mx/profeco/documentos/tuviste-algun-problema-de-consumo)

La personalidad de Saul Goodman se configura mediante instrucciones y ejemplos de diálogo para Gemini 3.5 Flash-Lite. Las fuentes mexicanas se recuperan por separado y los borradores conservan un registro formal. La API de Gemini utilizada aquí permite esta personalización mediante el contexto de la solicitud. [Documentación de Google sobre ajuste de modelos](https://aistudio.google.com/docs/model-tuning)

## Preparar un trámite y revisar sus documentos

**Trámites** ofrece tres recorridos: corrección de CURP, copia digital del acta de nacimiento y queja individual ante PROFECO. En cada tarjeta, **Probar con un ejemplo** abre un expediente ficticio y **Preparar este trámite** inicia uno propio. Puedes añadir una foto o subir un PDF, DOCX o TXT junto al requisito correspondiente. Para la copia de acta también puedes confirmar si tienes acceso a Llave MX, los datos de búsqueda y el medio de pago.

El resumen indica cuántos requisitos obligatorios has reunido. Su botón te lleva al siguiente punto pendiente. Para cotejar el contenido, autoriza la revisión y pulsa **Revisar con IA**. **Ver evidencia** muestra el fragmento que respalda cada hallazgo. Si tienes una identificación vencida y otra actual, puedes apartar la anterior de la revisión y conservar el original en Documentos. Después de un cambio, solicita una nueva revisión. La autoridad decide si acepta el trámite.

**Borradores** sirve para escribir una aclaración, pedir seguimiento o redactar el relato de una queja. Elige un expediente, describe los hechos y escribe qué quieres pedir. Puedes empezar con una plantilla local o autorizar a la IA para redactar el texto. **Completar aquí** te permite rellenar los campos pendientes. **Guardar versión** conserva los cambios y **Añadir a mis documentos** archiva una copia de esa versión. Cuando edites el escrito más tarde, podrás consultar la copia que habías preparado.

En **Documentos** puedes ampliar una foto, recorrer las páginas de un PDF o leer el texto de un TXT o Word. En el texto leído puedes buscar un nombre, un importe o un folio y saltar entre coincidencias. **Descargar original** conserva el archivo que subiste.

Para probar un error en **Trámites → Corrección de CURP**, abre el ejemplo y elige **Probar otra identificación**. Compara la revisión del apellido distinto o de la identificación vencida con la de los datos coincidentes. En la práctica de **PROFECO**, el comprobante de la cafetera ya está en el expediente. Revisa qué falta, descarga la solicitud ficticia completada, súbela y vuelve a revisar. Para un trámite propio, el botón junto al requisito lleva al formato y a las indicaciones de PROFECO.

### Probar tres fotografías de ejemplo

1. Inicia sesión y abre **Documentos → Probar con ejemplos**. Aparecerán tres imágenes ficticias y su titular de referencia.
2. Autoriza el envío al proveedor indicado y pulsa **Analizar ejemplos con IA**. La primera imagen tiene los datos de referencia, la segunda cambia el nombre y la CURP y la tercera tiene la vigencia vencida.
3. Selecciona **Revisar documento → Historial de revisiones** para consultar la lectura, sus campos y los avisos. **Historial** muestra también la actividad por expediente. Al volver a abrir la práctica se recuperan los resultados guardados.

El sello verde indica que los datos leídos coinciden. La marca de lápiz roja señala observaciones y el reloj identifica una lectura interrumpida. Si activas «Reducir movimiento» en tu dispositivo, los avisos se muestran fijos.

En **Documentos** puedes crear tu primer expediente y arrastrar una foto para revisar la vista previa antes de autorizar el análisis. En **Archivo de documentos**, elige **Con observaciones** para encontrar las discrepancias o **Por leer** para retomar una lectura pendiente o interrumpida. Los filtros se combinan con el expediente y el nombre del archivo.

El servidor de esta instalación usa Gemini Flash Lite y vectores de 768 dimensiones. En las pruebas del 7 y 8 de diciembre, el chat recuperó el folio correcto y citó el documento. La primera consulta tomó 2.53 s. La segunda tomó 28.57 s en total e incluyó dos reintentos por interrupciones de Gemini. [Resultados de las pruebas con los documentos de ejemplo](Documentation/VERIFICACION-IMPLEMENTACION.md).

El manual ilustrado se abre desde **Configuración → Manual de usuario**. [Descargar PDF](frontend/public/manual/Manual-de-usuario-Better-Call-Saul.pdf) · [Descargar Word editable](frontend/public/manual/Manual-de-usuario-Better-Call-Saul.docx).

## Iniciar en Windows

Desde la carpeta del proyecto, con MySQL de XAMPP encendido, ejecuta el iniciador.

```powershell
.\iniciar.cmd
```

El iniciador abre la aplicación y muestra su dirección. Si ya está corriendo, reutiliza esa instancia. Si actualizaste el código de la API, el RAG, los archivos de práctica o la configuración de `backend/.env`, vuelve a ejecutar `iniciar.cmd` para cargar la nueva versión. El iniciador intenta conservar la dirección que ya usabas. Para detener los procesos de esta carpeta, ejecuta el siguiente comando.

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\detener.ps1
```

`iniciar.cmd` ejecuta el script con su ruta completa y el Python de `backend/.venv`. No necesitas activar el entorno virtual ni cambiar permanentemente la política de PowerShell.

XAMPP usa **3306 para MySQL** y **80/443 para Apache**. La web y la API prefieren **5173 y 8000**. Si un puerto está ocupado, el iniciador busca el siguiente par libre (por ejemplo, **5174 y 8001**). Sigue las direcciones que muestra para la web y para la documentación de la API en `/docs`. Los registros y los puertos activos están en `tmp/runtime/`.

En otro equipo instala Python 3.14 y Node.js 24, ejecuta `preparar.ps1`, inicia MySQL de XAMPP y ejecuta `backend/.venv/Scripts/python.exe backend/scripts/init_mysql.py`. La base usa un usuario dedicado y contraseña privada. Para archivos, `max_allowed_packet=16M` debe estar en `[mysqld]` de XAMPP; aquí ya está configurado. `preparar.ps1` conserva cualquier `.env` existente.

## Compartir una demostración con historial

La demostración para visitas sirve el frontend compilado y la API en el mismo puerto **8217**. La cuenta de visita comparte expedientes ficticios e historial entre quienes usan ese acceso. Para guardar tus propios datos, pulsa **Registrar nuevo usuario** debajo de **Entrar a mi espacio**. También puedes compartir la dirección de la demo con `/?registro=1` para abrir el formulario de alta.

Para mostrarla desde GitHub Codespaces, abre el repositorio con su dev container y configura `GEMINI_API_KEY` en el entorno privado del servidor. La preparación de la cuenta y el arranque usan estos archivos:

- `backend/scripts/prepare_shared_demo.py` crea la cuenta con expedientes, documentos, versiones y chats de riesgo. En una instalación local conserva el acceso en `tmp/shared-demo/acceso.json`.
- `backend/scripts/serve_shared_demo.py --origin https://TU-ORIGEN` inicia la API y los archivos de `frontend/dist`. El origen debe coincidir con el enlace HTTPS que se compartirá.
- En Codespaces, `bash .devcontainer/start-demo.sh` inicia o retoma la demostración con su origen público. En la pestaña **Puertos**, selecciona **8217 → Visibilidad → Público** y copia la dirección HTTPS. Cuando el Codespace se suspende, el propietario puede reanudarlo para activar de nuevo el enlace.

## Funciones

- Registro, sesión con cookies HttpOnly y protección CSRF; expedientes, archivos y consultas privados por cuenta.
- Perfil con nombre, CURP, fecha de nacimiento y domicilio; historial, exportación y borradores editables con versiones.
- Tres guías mexicanas: corrección de CURP, copia de acta de nacimiento y queja individual ante PROFECO. Requisitos, pasos y enlaces oficiales.
- Fotos JPG/PNG/WebP desde cámara o archivo, consentimiento, lectura con Gemini, comparación de datos y alertas. El servidor retira metadatos EXIF; la revisión no autentica documentos ni garantiza aceptación del trámite.
- Importación local PDF/DOCX hasta 6 MB y TXT hasta 1 MB; original privado descargable y texto utilizable en el chat. Un PDF escaneado sin texto requiere fotografías de sus páginas.
- Búsqueda semántica explícita por expediente, estado por documento y citas verificadas contra los fragmentos enviados. Solo se consultan los documentos seleccionados por el usuario.
- Corrección del texto extraído y de campos de fotos con motivo, control de revisión y conservación de la lectura inicial. El archivo original no cambia; se invalidan índices y consultas dependientes. La corrección no aumenta la confianza de la IA.
- Pendientes por expediente con notas, fecha personal, completar/reabrir, edición y borrado confirmado. Incluidos en la exportación; no calculan plazos jurídicos ni envían avisos externos.

## IA y búsqueda semántica

Las claves están exclusivamente en **backend/.env**, excluido de Git. Los archivos `.env.example` no contienen secretos. Configuración principal:

```dotenv
JURIDIA_DATABASE_URL=
JURIDIA_MYSQL_HOST=127.0.0.1
JURIDIA_MYSQL_PORT=3306
JURIDIA_AI_PROVIDER=gemini
GEMINI_API_KEY=tu_clave_privada
JURIDIA_GEMINI_MODEL=gemini-3.5-flash-lite
JURIDIA_EMBED_PROVIDER=gemini
JURIDIA_GEMINI_EMBED_MODEL=gemini-embedding-001
JURIDIA_EMBED_DIMENSIONS=768
JURIDIA_AI_TIMEOUT_SECONDS=30
JURIDIA_AI_VISION_TIMEOUT_SECONDS=60
```

OpenAI también está implementado mediante Responses API con `store=false`. Para utilizarlo configura `JURIDIA_AI_PROVIDER=openai`, `JURIDIA_EMBED_PROVIDER=openai`, `OPENAI_API_KEY`, `JURIDIA_OPENAI_MODEL=gpt-4.1-mini` y `JURIDIA_OPENAI_EMBED_MODEL=text-embedding-3-small`.

El prefijo de configuración `JURIDIA_`, el nombre de la base y la cookie de sesión dan continuidad a las instalaciones anteriores. El cambio de marca funciona con los expedientes y las cuentas que ya existen.

Las respuestas estructuradas y las extracciones se validan con Pydantic. Gemini 3.5 Flash Lite usa razonamiento `LOW`, compatible según la [documentación de Google](https://ai.google.dev/gemini-api/docs/thinking). Se limitan historial, evidencia y longitud de salida. Hay cancelación de la solicitud al alcanzar 30 s en generación o 60 s en visión, sin reintentos automáticos. El chat muestra tiempo transcurrido, proveedor, duración final y método de búsqueda. Un fallo individual no bloquea las nuevas solicitudes durante un minuto; puedes reintentar explícitamente. Los saludos evitan búsquedas y contexto documental innecesarios.

**Se vectorizan textos y fuentes; no se reentrenan los pesos del modelo.** En Documentos, selecciona el expediente y pulsa **Preparar búsqueda semántica** después de autorizar el envío del texto completo al proveedor indicado. Los vectores se guardan en `vector_documents`, junto con propietario, hash del contenido y perfil del modelo. Se reutilizan si el texto no cambió; al borrar un documento se eliminan sus vectores. Cambiar modelo o dimensiones exige preparar de nuevo los documentos.

### Cuánto Gemini puede procesar y cuánto cuesta

Better Call Saul usa **Gemini 3.5 Flash-Lite** para leer fotos, extraer campos y redactar respuestas breves. Su rapidez y su precio encajan con tareas repetidas como revisar varias identificaciones. Google admite hasta 1,048,576 tokens de entrada y 65,536 de salida por solicitud. La aplicación configura topes de salida menores para el chat (1,400), los borradores (2,500) y la lectura de fotos (3,000). [Ficha del modelo](https://aistudio.google.com/docs/models/gemini-3.5-flash-lite)

La cuota efectiva depende del plan y del proyecto de Google. Todos los perfiles de la aplicación comparten las solicitudes por minuto y por día, además de los tokens de entrada por minuto. Analizar dos fotos por separado y solicitar una revisión conjunta consume tres solicitudes de generación. Volver a abrir un informe guardado permite leerlo sin consumir otra. [Consultar los límites activos de tu proyecto](https://aistudio.google.com/rate-limit)

Con la tarifa estándar de pago consultada el 8 de diciembre de 2026, un millón de tokens de entrada cuesta US$0.30 y un millón de salida cuesta US$2.50. Mil consultas que consuman 3,000 tokens de entrada y 600 de salida facturable cada una costarían **US$2.40** en generación. El alojamiento y las llamadas para crear vectores se presupuestan aparte. [Tarifas de Gemini](https://aistudio.google.com/docs/pricing#gemini-3.5-flash-lite)

El catálogo público incluye cuatro resúmenes jurídicos y tres guías de trámites. Para actualizar su índice de vectores en este equipo, ejecuta el siguiente comando.

```powershell
cd backend
.\.venv\Scripts\python.exe scripts/index_catalog.py
```

El chat compara vectores normalizados por similitud coseno dentro de la selección autorizada. Reutiliza embeddings de consultas durante cinco minutos, separados por cuenta y configuración. Nunca indexa documentos completos durante una respuesta. Si faltan índices o falla el servicio de embeddings, continúa con búsqueda por palabras clave y lo muestra en los detalles; los fallos de generación se muestran como errores, sin respuestas simuladas. Si configuras proveedores distintos para chat y embeddings, el chat usa palabras clave para respetar el proveedor autorizado.

Esta implementación es apropiada para un MVP pequeño y funciona en MySQL sin pgvector. Límite por lote: 20 documentos, 128 fragmentos por documento y 256 en total; no guarda índices parciales. Los expedientes pueden contener más de 20 documentos: cada clic prepara el siguiente lote pendiente y conserva los anteriores. La consulta de embeddings tiene un plazo de 8 s y la preparación de 60 s. La base SQLite original se conservó; `scripts/migrate_sqlite.py` incluye los índices en la migración a MySQL.

## Uso

1. Crea tu cuenta y completa **Mi perfil**.
2. Elige un trámite y crea su expediente.
3. Añade fotos o importa documentos, revisa la lectura y los avisos.
4. Prepara la búsqueda semántica desde **Documentos**.
5. En **Chat**, selecciona expediente y documentos, autoriza el proveedor y pregunta. Revisa las fuentes y los detalles de la respuesta.
6. Retoma tus consultas desde el historial y exporta lo que necesites. La presentación del trámite se realiza en el portal u oficina oficial.

## Verificar

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest tests -q
cd ../frontend
npm test
npm run build
# La prueba del navegador utiliza puertos y una base temporales propios.
node scripts/verify-mvp.mjs
```

Las pruebas anteriores simulan solo los servicios externos de IA. Para comprobar Gemini real con fotos y texto sintéticos, en una base temporal que se elimina al terminar (consume cuota):

```powershell
cd backend
.\.venv\Scripts\python.exe scripts/verify_cloud_ai.py --vectors
```

## Estructura y límites

`backend/app/ai.py` conecta los proveedores; `legal.py` selecciona evidencia y valida citas; `vector_search.py` prepara y recupera vectores; `vector_routes.py` exige sesión y consentimiento. `catalog.py` contiene el alcance mexicano. `workflows.py` gestiona perfil, fotos e historial. `pipeline_routes.py` y `rag/` extraen PDF/DOCX/TXT localmente, sin trazas de documentos en servicios externos. `frontend/src/` contiene la interfaz.

El catálogo contiene resúmenes editoriales de la Constitución, Ley General de Población y Ley Federal de Protección al Consumidor, más las tres guías. No es una colección completa ni una actualización automática de leyes. Las citas se verifican contra los pasajes proporcionados; eso no certifica la interpretación jurídica.

Aplicación local de desarrollo: no incluye firma electrónica, validación con RENAPO/SAT, presentación automática ni análisis forense. Un despliegue para terceros requiere HTTPS, gestión de secretos, cifrado en reposo, conservación y copias verificadas. Los datos y claves locales no deben publicarse. Las claves compartidas en el chat deben reemplazarse antes de un despliegue.
