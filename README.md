# Better Call Saul · juridIA México

Aplicación local React + TypeScript + FastAPI, actualizada sobre `origin/main` **3b7526e** del [repositorio original](https://github.com/Luvleydie/SoftwareProjectManagement/commit/3b7526e). Integra perfiles, trámites mexicanos, fotos, PDF/DOCX/TXT, historial privado y una interfaz inspirada en Better Call Saul.

**Configuración actual, 27 de noviembre de 2026:** Gemini por API (`gemini-3.5-flash-lite`) y embeddings `gemini-embedding-001` de **768 dimensiones**, almacenados en MySQL de XAMPP. La API y el arranque admiten exclusivamente Gemini u OpenAI. Ollama se rechaza incluso al arrancar uvicorn directamente; el instalador antiguo ya no descarga modelos locales.

Actualización: corrección manual de lecturas conservando el original, pendientes privados con fecha por expediente y editor de borradores que permanece abierto al guardar. El frontend añade el coche amarillo, el paisaje del desierto y la tarjeta de Saul, con menos texto decorativo. **119 pruebas de backend, 12 de frontend y 14 recorridos de navegador aprobados.** La comprobación real sobre MySQL y Gemini del 27 de noviembre respondió en **3010 ms** con recuperación vectorial y una cita privada validada.

Manual ilustrado de 14 páginas: [PDF](frontend/public/manual/Manual-de-usuario-juridIA.pdf) y [Word editable](frontend/public/manual/Manual-de-usuario-juridIA.docx). También disponible desde **Configuración → Manual de usuario**. Sus capturas utilizan datos ficticios y un proveedor simulado; las comprobaciones reales de IA se documentan por separado.

La prueba real completa con datos sintéticos verificó lectura de foto, diferencias con el perfil, vectorización, recuperación semántica y chat con citas privadas y oficiales. En la última prueba la foto tardó **13,1 s** y la consulta con recuperación **2,7 s**. La latencia depende del proveedor; el modelo anterior tuvo un timeout de 30 s y un error temporal 503, por lo que se seleccionó Flash Lite tras comprobar foto y chat reales. Consulta [la evidencia de verificación](Documentation/VERIFICACION-IMPLEMENTACION.md).

## Iniciar en Windows

En este equipo, con MySQL de XAMPP encendido:

```powershell
cd C:\Users\DiegoLopez\Desktop\bettercallsaul
.\iniciar.cmd
```

Abre **http://127.0.0.1:5173/**. Para detener únicamente los procesos iniciados por la aplicación:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\detener.ps1
```

`iniciar.cmd` ejecuta el script con su ruta completa y el Python de `backend/.venv`. No necesitas activar el entorno virtual ni cambiar permanentemente la política de PowerShell. El error `Unexpected token ')'` del terminal anterior venía de un paréntesis sobrante; usa el comando de arriba desde esta carpeta, no desde `Bautista`.

Puertos: **MySQL 3306**, **frontend 5173**, **API 8000**. Apache conserva **80/443**; no hace falta copiar el proyecto a `htdocs`. API interactiva: http://127.0.0.1:8000/docs. Registros: `tmp/runtime/`. El script registra sus procesos para detenerlos sin afectar XAMPP.

En otro equipo instala Python 3.14 y Node.js 24, ejecuta `preparar.ps1`, inicia MySQL de XAMPP y ejecuta `backend/.venv/Scripts/python.exe backend/scripts/init_mysql.py`. La base usa un usuario dedicado y contraseña privada. Para archivos, `max_allowed_packet=16M` debe estar en `[mysqld]` de XAMPP; aquí ya está configurado. `preparar.ps1` conserva cualquier `.env` existente.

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

OpenAI también está implementado mediante Responses API con `store=false`. Para utilizarlo configura `JURIDIA_AI_PROVIDER=openai`, `JURIDIA_EMBED_PROVIDER=openai`, `OPENAI_API_KEY`, `JURIDIA_OPENAI_MODEL=gpt-4.1-mini` y `JURIDIA_OPENAI_EMBED_MODEL=text-embedding-3-small`. La clave OpenAI suministrada respondió sin saldo disponible en la última comprobación; la configuración funcional actual utiliza Gemini. La suscripción a ChatGPT/Codex no sustituye una clave API con acceso y saldo.

Las respuestas estructuradas y las extracciones se validan con Pydantic. Gemini 3.5 Flash Lite usa razonamiento `LOW`, compatible según la [documentación de Google](https://ai.google.dev/gemini-api/docs/thinking). Se limitan historial, evidencia y longitud de salida. Hay cancelación de la solicitud al alcanzar 30 s en generación o 60 s en visión, sin reintentos automáticos. El chat muestra tiempo transcurrido, proveedor, duración final y método de búsqueda. Un fallo individual no bloquea las nuevas solicitudes durante un minuto; puedes reintentar explícitamente. Los saludos evitan búsquedas y contexto documental innecesarios.

**Se vectorizan textos y fuentes; no se reentrenan los pesos del modelo.** En Documentos, selecciona el expediente y pulsa **Preparar búsqueda semántica** después de autorizar el envío del texto completo al proveedor indicado. Los vectores se guardan en `vector_documents`, junto con propietario, hash del contenido y perfil del modelo. Se reutilizan si el texto no cambió; al borrar un documento se eliminan sus vectores. Cambiar modelo o dimensiones exige preparar de nuevo los documentos.

El catálogo público de seis resúmenes/guías ya está vectorizado en este equipo. Para prepararlo o actualizarlo sin enviar documentos privados:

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
# Con 8000 y 5173 libres; crea y elimina su propia base temporal:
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
