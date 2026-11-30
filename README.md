# juridIA · Asistente jurídico preliminar para eventos

Base local actualizada el 26 de noviembre de 2026. React + TypeScript + FastAPI, con persistencia por cuenta y chat legal con Gemini. OpenAI y Ollama siguen disponibles como proveedores opcionales. El diseño de referencia se conserva en `docs/`; esta base no pretende implementar todavía todos sus requisitos de producción.

Publicación histórica anterior al cambio de nombre (no actualizada): [Demostración privada](https://bautista-legal.dtm123.chatgpt.site). La publicación contiene únicamente la interfaz en modo demo; las cuentas y la persistencia se ejecutan localmente con FastAPI.

## Qué se puede usar

- Interfaz en español con escritorio, expedientes, documentos, consultas, borradores, fuentes y configuración; adaptable a móvil.
- Crear y editar expedientes con país, estado, municipio, materia, fecha y contexto.
- Incorporar PDF y Word DOCX de hasta 10 MB y TXT UTF-8 de hasta 1 MB. La extracción admite hasta 1 MB de texto y 200 páginas por PDF; muestra advertencias para páginas sin texto. OCR pendiente.
- Conversar con Gemini, GPT u Ollama según la configuración, adjuntar documentos desde el chat y seleccionar fuentes por expediente. Las respuestas presentan pasajes literales con página del PDF o párrafo del DOCX/TXT. La API conserva además la búsqueda por palabras clave sin IA.
- Preparar fichas de acuerdos a partir de plantillas o con IA; editar, consultar el historial y recuperar una versión anterior como una nueva revisión. Las versiones previas a este incremento que ya fueron sobrescritas no pueden recuperarse.
- Exportar borradores y consultas a TXT editable, y el espacio completo a JSON.
- Eliminar documentos y las consultas que los citan; eliminar expedientes con sus recursos asociados.
- API local con registro, acceso, contraseñas Argon2id, sesiones opacas revocables en cookies HttpOnly, CSRF, validación de origen, límites de intentos y aislamiento por usuario.

**Gemini requiere una clave de Google AI Studio; GPT requiere una clave de OpenAI. No hay un corpus jurídico verificado.** El asistente se configura con instrucciones jurídicas y recuperación de fragmentos; no se ha realizado fine-tuning ni entrenamiento con leyes. La recuperación es léxica, sin embeddings, limitada a 8 fragmentos y 6500 caracteres por consulta; no es una revisión exhaustiva. Las referencias se validan en el servidor. Si la generación falla se muestra el error, sin sustituirla por una plantilla.

## Conectar Gemini

Desde la raíz del proyecto:

```powershell
./scripts/configurar-gemini.ps1
./detener.ps1
./iniciar.ps1 -SegundoPlano
```

El primer comando solicita tu clave de [Google AI Studio](https://aistudio.google.com/apikey) de forma oculta y conserva la configuración de MySQL existente. No pegues la clave en el chat ni en variables `VITE_*`. Guarda estas variables únicamente en `backend/.env`, ignorado por Git:

```dotenv
JURIDIA_AI_PROVIDER=gemini
GEMINI_API_KEY=tu-clave-de-google
JURIDIA_GEMINI_MODEL=gemini-3.5-flash-lite
```

El modelo se puede cambiar con `./scripts/configurar-gemini.ps1 -Modelo gemini-3.8-flash` o con `JURIDIA_GEMINI_MODEL`. Se eligió [Gemini 3.5 Flash-Lite](https://aistudio.google.com/docs/models/gemini-3.5-flash-lite) como modelo inicial configurable. «Gemini configurado» solo indica que hay una clave; el acceso al modelo y la cuota se comprueban al consultar. Sin clave, la aplicación sigue permitiendo gestionar expedientes y documentos, pero no puede generar respuestas.

### Cómo está integrada la IA y dónde está el código

Flujo: **chat React → `POST /api/consultations` → preparación de contexto → API de Gemini → validación → MySQL → respuesta en el chat**.

| Archivo | Responsabilidad |
|---|---|
| `frontend/src/ConsultationView.tsx` | Recoge el mensaje, el expediente, los documentos seleccionados y la conversación; muestra respuesta y citas. |
| `frontend/src/api.ts` | `api.consult()` envía la solicitud al backend local con la sesión y el token CSRF. No llama directamente a Google. |
| `backend/app/main.py` | `consult()` comprueba la sesión y la propiedad de los documentos, recupera el historial y guarda la respuesta validada. |
| `backend/app/legal.py` | `SYSTEM` contiene las instrucciones del asistente; `retrieve_passages()` selecciona fragmentos y `prepare_answer()` prepara los datos y valida sus citas. `prepare_draft()` utiliza el mismo adaptador para borradores. |
| `backend/app/ai.py` | `generate_json()` elige el proveedor. `_gemini_generate()` envía el POST HTTPS a `https://generativelanguage.googleapis.com/v1beta/models/{modelo}:generateContent`, usando `x-goog-api-key`. |
| `backend/app/database.py` | Carga `backend/.env` al arrancar. Las variables del proceso tienen prioridad. |
| `frontend/src/ServiceStatus.tsx` | Muestra el proveedor y cómo configurarlo sin exponer la clave. |
| `scripts/configurar-gemini.ps1` | Guarda la clave y el modelo sin reemplazar la conexión a la base de datos. |

La llamada separa las instrucciones en `systemInstruction` de los datos en `contents`. `generationConfig.responseFormat.text` solicita JSON con el esquema de `ConsultationOutput` o `DraftOutput`. Pydantic valida ese JSON y `legal.py` comprueba que las citas correspondan a los fragmentos enviados. No se publican respuestas bloqueadas, incompletas o inválidas, y no hay cambio automático a otro proveedor si Gemini falla. Referencia: [API generateContent de Google](https://aistudio.google.com/api-reference/generate-content).

Se transmiten a Google la pregunta, el contexto, hasta cuatro turnos anteriores y los fragmentos seleccionados. Los archivos originales se extraen en el backend y no se envían al proveedor; el texto extraído se guarda localmente. Es una integración por API con instrucciones y recuperación de texto, no un entrenamiento propio de Gemini.

## Conectar GPT con tu cuenta (opcional)

Desde la raíz ejecuta `./scripts/configurar-gpt.ps1`. Introduce tu clave de [OpenAI API](https://platform.openai.com/api-keys) en el aviso oculto de PowerShell, nunca en el chat ni en variables `VITE_*`. El script conserva la configuración de la base de datos y guarda en `backend/.env` (ignorado por Git):

```dotenv
JURIDIA_AI_PROVIDER=openai
OPENAI_API_KEY=tu-clave-api
JURIDIA_OPENAI_MODEL=gpt-5.4-mini
```

Reinicia con `./detener.ps1` y `./iniciar.ps1 -SegundoPlano`. «GPT configurado» significa que existe una clave; acceso al modelo, saldo y límites se verifican al enviar la consulta. No se extraen cookies ni credenciales de ChatGPT. La API utiliza el saldo de tu organización de OpenAI. Los planes elegibles pueden [reclamar créditos de API](https://developers.openai.com/api/docs/guides/chatgpt-api-credits).

Al enviar una consulta se transmiten a `https://api.openai.com/v1/responses` la pregunta, contexto, historial acotado y fragmentos seleccionados. Se usa `store: false`; esto no constituye una promesa de retención cero del proveedor. Los archivos originales se procesan en memoria y no se envían a OpenAI ni se conservan; el texto extraído se guarda en tu base local. La clave nunca se entrega al navegador. Para usar Ollama, configura explícitamente `JURIDIA_AI_PROVIDER=ollama`.

## Inicio rápido

Con las dependencias instaladas y la base de datos configurada:

```powershell
./iniciar.ps1 -SegundoPlano
```

Abre **http://127.0.0.1:5173/**. El inicio normal levanta cuentas y persistencia y comprueba la API. Solo arranca Ollama portable cuando se elige ese proveedor y está instalado. No descarga modelos automáticamente. Registros: `tmp/runtime/`. Para detener únicamente los procesos de esta ejecución: `./detener.ps1`.

No necesitas ejecutar `Activate.ps1`: `iniciar.ps1` utiliza directamente el Python de `backend/.venv`. Si tu terminal muestra `Unexpected token ')'`, cancela el comando incompleto con Ctrl+C y ejecuta únicamente `./iniciar.ps1 -SegundoPlano`, sin paréntesis adicionales. Si los servicios ya están activos, abre la dirección anterior.

Para acceder usa la cuenta creada en esta instalación de juridIA. Si todavía no tienes una, pulsa «¿Primera vez? Crea una cuenta». Las cuentas nuevas requieren contraseñas de 12 a 128 caracteres; al iniciar sesión se comprueba la contraseña existente sin aplicar el mínimo del registro.

También puedes usar `./iniciar.ps1` en primer plano (Ctrl+C para detener), `-Demo` para ejemplos en memoria o `-SinIA` para no arrancar Ollama. `-ConCuenta` sigue siendo compatible y equivale al inicio normal. Los puertos ocupados producen un mensaje explícito.

## Ejecutar la demostración

Requisitos utilizados: Node.js 24 y Python 3.14. Las dependencias JavaScript están fijadas en `frontend/package-lock.json`; las de Python en `backend/requirements.lock.txt`.

Desde PowerShell, en esta carpeta:

```powershell
cd frontend
npm ci
$env:VITE_DATA_MODE = 'demo'
npm run dev
```

Abre `http://127.0.0.1:5173/`. Esta modalidad usa ejemplos ficticios y mantiene todos los cambios únicamente en memoria. Recargar reinicia la demostración. Los archivos cargados no se envían al servidor ni a proveedores de IA. Usa la exportación si quieres conservarlos.

## Ejecutar con cuentas y persistencia

Terminal 1, desde la raíz:

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.lock.txt
# Solo si no existe una configuración local:
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Terminal 2, desde la raíz (detén antes cualquier servidor que use 5173):

```powershell
cd frontend
npm ci
$env:VITE_DATA_MODE = 'api'
npm run dev
```

Abre `http://127.0.0.1:5173/`, crea una cuenta y un expediente. La API lee `backend/.env` automáticamente. El ejemplo utiliza SQLite en `backend/juridia.db`; esta instalación usa MySQL de XAMPP. No reemplaces un `.env` existente. Sin `JURIDIA_DATABASE_URL`, se usan las variables `JURIDIA_MYSQL_*` y el puerto 3306. La clave de sesión nunca se guarda en el almacenamiento del navegador. La contraseña debe tener entre 12 y 128 caracteres. La sesión dura 12 horas.

API interactiva: `http://127.0.0.1:8000/docs`. Estado: `http://127.0.0.1:8000/api/health`.

El script no cambia la política de ejecución de PowerShell. Para instalar el runtime y el modelo opcional, usa `./scripts/setup-ai.ps1`; requiere descargar varios GB. El modelo y la dirección local se configuran con `JURIDIA_AI_MODEL` y `JURIDIA_OLLAMA_URL`.

## Base de datos y siguientes incrementos

**Base de datos objetivo: PostgreSQL + pgvector.** Esta decisión está registrada en [`docs/decision-arquitectonica.md`](docs/decision-arquitectonica.md). El prototipo 0.3 usa MySQL/XAMPP en desarrollo local; la migración a PostgreSQL es el primer paso del siguiente incremento.

SQLAlchemy admite PostgreSQL mediante `JURIDIA_DATABASE_URL`, por ejemplo `postgresql+psycopg://usuario:clave@localhost:5432/juridia`. No se incluyen credenciales. Puedes establecer las variables en `backend/.env` o en el proceso; las del proceso tienen prioridad.

El DDL PostgreSQL para las tablas que usa actualmente la aplicación está en [`db/schema.postgresql.sql`](db/schema.postgresql.sql). Para crear las tablas manualmente en una base ya creada: `psql -d juridia -f db/schema.postgresql.sql`. Al iniciar, SQLAlchemy también crea las tablas que falten. Este esquema no incluye pgvector: los embeddings todavía se guardan como JSON y la dimensión vectorial está pendiente de decidir (ver `docs/decision-arquitectonica.md` §Decisión 4).

El esquema `users`, `sessions`, `artifacts`, `draft_versions` es una simplificación de desarrollo, con recursos JSON y controles de propietario en la API. La nueva tabla de versiones se crea al arrancar, conservando los datos existentes. Aún no implementa el diccionario relacional completo, Alembic, RLS, pgvector, embeddings, S3, extracción aislada, trabajos persistentes ni SSE.

Orden propuesto para continuar:

1. Migraciones y esquema relacional definitivo de PostgreSQL; MFA administrativo, recuperación y privacidad completa.
2. Almacenamiento privado, antivirus/aislamiento del extractor, OCR, trabajos y borrado consistente.
3. Elegir jurisdicciones y fuentes primarias, revisar su vigencia y habilitar administración del corpus.
4. Incorporar embeddings locales y ampliar la evaluación del adaptador de modelo y sus citas.
5. Evaluación RAG, pruebas de seguridad, carga, accesibilidad ampliada y recuperación antes de producción.

## Validación

```powershell
# Desde frontend/
npm run build
npm test
npx playwright install chromium
# Prueba integral aislada, con Gemini simulado; requiere libres 5173 y 8000:
node scripts/verify-legal-chat.mjs
# Para repetir con OpenAI simulado:
# $env:JURIDIA_BROWSER_TEST_PROVIDER = 'openai'
# node scripts/verify-legal-chat.mjs
# Remove-Item Env:JURIDIA_BROWSER_TEST_PROVIDER
# Con la demo ejecutándose en 127.0.0.1:5173
node scripts/verify-browser.mjs

# Desde backend/
.\.venv\Scripts\python.exe -m pytest -q
# Con la aplicación completa ejecutándose; crea y limpia una cuenta de prueba:
.\.venv\Scripts\python.exe scripts/verify_browser.py
# Opcional para incluir llamadas reales al proveedor configurado:
# $env:JURIDIA_E2E_LIVE_AI = '1' (usa la cuota del proveedor configurado)
# Opcional: generación real con el proveedor configurado; limpia la cuenta temporal:
.\.venv\Scripts\python.exe scripts/verify_ai.py
```

Evidencias y límites de las comprobaciones: [`Documentation/VERIFICACION-IMPLEMENTACION.md`](Documentation/VERIFICACION-IMPLEMENTACION.md).

## Documentación del proyecto

- `Documentation/` — entregables académicos: requisitos, arquitectura de referencia, verificación y planes de incremento.
- `docs/` — documentación técnica de trabajo: decisiones arquitectónicas, backlog Must, trazabilidad, diagramas y guía de herramientas.
- Guía de herramientas y estado del stack: [`docs/herramientas.md`](docs/herramientas.md).
- Decisiones confirmadas de arquitectura: [`docs/decision-arquitectonica.md`](docs/decision-arquitectonica.md).

Validación actual: 70 pruebas de backend y 4 del frontend; compilación TypeScript/Vite; pruebas integrales de chat con proveedores simulados, carga PDF/DOCX, citas, historial, errores, clave ausente, accesibilidad WCAG automatizada y anchuras de 390/320 px. Además, 11 recorridos contra FastAPI y MySQL reales, incluyendo contraseña incorrecta, reintento y acceso correcto. No se ha probado una respuesta real de Google porque no hay una clave Gemini configurada en esta instalación.

La presentación del espacio de trabajo y el acceso está en `frontend/src/workspace.css`, usando las capturas anteriores del proyecto como referencia. `simple.css` se conserva como archivo histórico, pero ya no se importa: sus reglas globales ocultaban iconos y sustituían tarjetas, navegación y colores por una vista plana.

## Límites de despliegue

La versión compartida con Sites contiene únicamente la demostración estática de React. No publica FastAPI, cuentas, documentos de usuarios ni los archivos originales de diseño. El código fuente del frontend queda en el repositorio privado de ese Site.

La API es una base local de desarrollo: aún no dispone de TLS, cifrado de documentos en reposo, copias verificadas, políticas de conservación, MFA, auditoría completa, límites distribuidos o tratamiento seguro de archivos binarios. Se usan borrados transaccionales de registros activos; no se promete borrado forense del archivo SQLite ni eliminación de exportaciones ya descargadas. No desplegar esta API para datos confidenciales sin completar esas etapas.

Los límites de extracción son decisiones reversibles del prototipo, no cambios a los requisitos. Las 54 exigencias y 24 criterios originales siguen siendo la referencia; esta entrega no afirma cumplirlos todos.

Referencias técnicas consultadas: [Vite](https://vite.dev/guide/), [cookies de respuesta de FastAPI](https://fastapi.tiangolo.com/advanced/response-cookies/). No son fuentes jurídicas.

## Revisión del 16 de octubre de 2026

- Acceso en una sola tarjeta y escritorio simplificado: consulta y expedientes recientes, sin estadísticas ni paneles promocionales repetidos.
- Navegación con fondo claro y fuentes del sistema, sin descarga de tipografías externas.
- Los clics en el margen interior de un diálogo ya no lo cierran; el fondo exterior y el botón de cierre conservan su función.
- El filtro de documentos se limpia si su expediente deja de existir.
- Se conserva el inicio local con cuentas, MySQL y Ollama mediante `./iniciar.ps1 -SegundoPlano`.

El proyecto se llama **juridIA**. Las variables de configuración usan el prefijo `JURIDIA_`. Se conservan los identificadores de la base de datos existente en `.env` para mantener cuentas y documentos.

## Chat de IA

El inicio abre el chat legal de juridIA. Cada mensaje usa Gemini, OpenAI u Ollama según `JURIDIA_AI_PROVIDER`; no hay sustitución por plantillas ante un error. La demostración estática no genera respuestas y admite solo carga TXT.

Puedes iniciar un chat sin expediente. En «Contexto y documentos» puedes asociar un expediente antes del primer mensaje, seleccionar archivos existentes o usar «Adjuntar documento». Se pueden añadir documentos después, manteniendo el expediente. Las conversaciones se guardan por cuenta: el modelo recibe hasta cuatro turnos anteriores, con longitud limitada. Los turnos basados en documentos solo se reutilizan si esos documentos siguen seleccionados. «Nuevo chat» empieza un historial independiente.

PDF: se extrae texto y se conserva el número de página. Los PDF protegidos, vacíos y escaneos sin texto se rechazan con una indicación clara. DOCX: se extraen párrafos y tablas del cuerpo; imágenes, comentarios, encabezados y notas no se incluyen. No se ejecutan macros, enlaces ni instrucciones de los documentos. Los archivos se validan y limitan, pero el extractor aún no está aislado en un servicio dedicado; no publicar esta base local sin completar los controles de producción.

La interfaz conserva un formato sencillo, con lista de conversaciones, mensajes y cuadro de escritura. Enter envía; Mayús + Enter añade una línea. No hay transmisión de tokens: la respuesta aparece cuando termina la generación. El corpus jurídico oficial sigue pendiente; usar un modelo real no implica verificar la vigencia de sus afirmaciones.
