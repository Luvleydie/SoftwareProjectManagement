# Verificación de la integración

## Revisión del proyecto completo, 8 de diciembre de 2026

Se probó el proyecto en Windows con MySQL de XAMPP en el puerto 3306 y Gemini 3.5 Flash-Lite. Con una foto ficticia, Gemini leyó el nombre y la CURP y la aplicación señaló la diferencia con el perfil. La búsqueda vectorial recuperó texto de un archivo privado de prueba y el chat citó tanto documentos como fuentes oficiales en las consultas correspondientes.

| Recorrido | Resultado observado |
| --- | --- |
| Cambiar de sección mientras se escribe o se envía un mensaje | Al volver se conservaron el expediente, el archivo elegido y el texto. El envío pendiente terminó una sola vez. |
| Editar un expediente mientras Gemini responde | La consulta y el borrador detectaron el cambio antes de guardar. Un intento de guardar desde una pestaña antigua tampoco volvió a crear un borrador eliminado. |
| Consultar un expediente con un documento indexado y otro pendiente | El chat encontró el folio del documento pendiente. Cuando la lectura cambió durante la búsqueda, la aplicación pidió actualizar la consulta. |
| Recuperar perfil y borradores | Tras una interrupción se pudo volver a cargar el perfil. Las versiones de un borrador se mantuvieron asociadas a él al abrir otro. |
| Volver a ejecutar el iniciador | Con los mismos archivos reutilizó los dos procesos. Al actualizar la API conservó la dirección de la aplicación y la conexión a MySQL. |

Pasaron 148 pruebas del backend, 24 de la interfaz, 25 recorridos de navegador con IA simulada y 12 con la instalación local. Se comprobó la compilación de producción. Las pruebas de persistencia en MySQL recuperaron la imagen completa, el historial y dos versiones del borrador, y eliminaron sus propios datos ficticios al terminar.

En una cuenta temporal se enviaron también las 15 opciones de la galería a Gemini. Tres necesitaron un segundo intento por indisponibilidad temporal del proveedor. Se recuperaron los 16 turnos, incluida la pregunta de seguimiento, y se comprobó el contenido de las cuatro descargas.

## Ejemplos del chat y requisitos de trámites, 8 de diciembre de 2026

Desde el navegador se probaron las ocho preguntas, los cuatro archivos ficticios y las tres guías con una cuenta temporal y Gemini. Cada clic inició una conversación con el texto elegido. Al volver al historial, el chat conservó el archivo para responder una pregunta de seguimiento. Las cuatro descargas coincidieron byte por byte con los archivos leídos por la aplicación. La prueba dejó 16 mensajes de consulta en la cuenta y ningún expediente ni documento privado.

En el ticket, la diferencia entre el precio anunciado y el cobrado fue de $150 MXN. En la orden de reparación quedaron $600 MXN por pagar. Las guías de corrección de CURP, copia de acta y queja ante PROFECO mostraron sus requisitos antes de abrir un expediente y enlazaron a la autoridad correspondiente.

Durante la prueba con Gemini, una solicitud de la guía de CURP recibió un error temporal y el botón de reintento la completó. Pasaron 144 pruebas del backend, 21 de interfaz y 24 recorridos de navegador con el proveedor de prueba. Estos últimos cubrieron el doble clic, la descarga, el reintento tras una interrupción y la consulta de requisitos. La interfaz compiló para producción.

## Consultas de riesgos con Saul, 8 de diciembre de 2026

Se usaron cuentas temporales de MySQL, datos ficticios y la aplicación conectada a Gemini 3.5 Flash-Lite. Las dos capturas de la exposición provienen de respuestas del proveedor con recuperación vectorial.

| Consulta | Resultado que mostró el chat | Fundamento y acción |
| --- | --- | --- |
| [Etiqueta de $500 y ticket de $650](capturas/riesgo-precio.png) | Posible incumplimiento, riesgo medio. Calculó $150 de diferencia en 3.16 s. | Citó el archivo seleccionado, la Ley Federal de Protección al Consumidor y la guía de PROFECO. Indicó comparar la oferta con el comprobante y preparar la reclamación. |
| [Segunda copia certificada del acta](capturas/riesgo-acta.png) | Permitido bajo condiciones, riesgo bajo. Respondió en 3.33 s. | Citó el artículo 4 constitucional. La persona ya había recibido la primera copia gratuita. Para la posterior, indicó comprobar la tarifa en el portal oficial. |

También se consultó un cobro sin concepto ni autoridad identificados. El chat indicó qué información solicitar y dejó el nivel de riesgo sin determinar. Una pregunta sobre una herencia en Canadá quedó fuera del catálogo. Durante las pruebas Gemini devolvió un error temporal en una solicitud. El chat conservó el texto para reenviarlo.

Se comprobó el saludo sin recuperación documental, la selección de documentos con consentimiento, la reapertura del hallazgo, sus enlaces, su exportación a texto y la separación del historial entre cuentas. Se eliminaron las cuentas temporales. Pasaron 141 pruebas del backend, 21 pruebas de interfaz, 22 recorridos de navegador con proveedor simulado y otros 12 sobre la instalación local con MySQL. La interfaz compiló para producción.

## Archivo de documentos, 8 de diciembre de 2026

Una cuenta nueva abrió su primer expediente desde Documentos. Al arrastrar una foto, el navegador mostró la vista previa y esperó el consentimiento. Se comprobó con los ejemplos que el filtro de observaciones devuelve el cambio de titular y la identificación vencida, que la búsqueda admite nombres sin acentos y que el selector de carga respeta el expediente que se está consultando. El archivo también se probó a 320 píxeles de ancho.

Con una cuenta temporal en MySQL, Gemini 3.5 Flash-Lite leyó el ejemplo coincidente en 3.06 s, detectó las diferencias de nombre y CURP en 2.51 s y el vencimiento en 2.05 s. Las tres lecturas dejaron historial. El chat recuperó el folio `MX-7281` con una cita privada y vectores de 768 dimensiones en 3.38 s al primer intento. La cuenta temporal se eliminó al terminar.

Pasaron 132 pruebas del backend y 21 de la interfaz. El navegador completó 21 recorridos con un proveedor de prueba y 11 contra la instalación con MySQL. También se compiló la interfaz para producción.

## Sellos de revisión y navegación móvil, 8 de diciembre de 2026

En una cuenta temporal con MySQL y Gemini 3.5 Flash-Lite se compararon los tres ejemplos. El coincidente conservó una nota sobre la imagen ficticia (2.55 s), el segundo señaló el nombre y la CURP distintos (2.35 s) y el tercero señaló el vencimiento (7.97 s). Cada lectura dejó una revisión. El chat recuperó el folio sintético con una cita privada en 7.74 s y se eliminó la cuenta al terminar.

En el navegador se comprobó el sello al recibir una comparación, la marca roja en los campos distintos y la versión estática al abrir un resultado guardado o activar movimiento reducido. Se simuló además una lista que fallaba al recargarse después de guardar una foto. El segundo intento recuperó la lista con una sola llamada al escáner. Pasaron 132 pruebas del backend, 20 de la interfaz, 19 recorridos de navegador con un proveedor de prueba y 11 contra MySQL.

## Revisión del iniciador y del piloto comercial, 8 de diciembre de 2026

Con el puerto 5173 ocupado por otra aplicación, se inició Better Call Saul en 5174 y su API en 8001. MySQL de XAMPP siguió en 3306. Se comprobó que una segunda ejecución reutiliza los procesos, que se pueden detener y volver a iniciar desde esta carpeta y que el navegador llega a la base a través de la web. Un error de conexión al servidor tiene un mensaje propio en el formulario de acceso.

Con una cuenta temporal, Gemini 3.5 Flash-Lite leyó los tres documentos de ejemplo. El primero coincidió con la referencia (2.12 s), el segundo señaló el nombre y la CURP distintos (2.49 s) y el tercero detectó el vencimiento (2.43 s). Cada revisión dejó una entrada en el historial. En otro expediente, el chat recuperó el folio `MX-7281` y citó el archivo seleccionado en 1.95 s al primer intento. La búsqueda usó vectores de 768 dimensiones. Se eliminó la cuenta temporal al terminar.

Pasaron 132 pruebas del backend y 18 de la interfaz. El navegador completó 18 recorridos con un proveedor de prueba y 11 contra la instalación con MySQL. En estos últimos, la comprobación automática de accesibilidad de la pantalla evaluada registró cero infracciones. También se compiló la interfaz para producción.

## Prueba del 8 de diciembre de 2026

Se reinició la aplicación con MySQL de XAMPP en el puerto 3306 y se procesaron tres imágenes de práctica con Gemini. Los datos del primer documento coincidieron con la referencia. El segundo señaló diferencias de nombre y CURP. El tercero señaló la vigencia vencida. El historial conservó las tres revisiones y el intento fallido que precedió a la primera lectura.

En un expediente temporal, el chat recuperó el folio `MX-7281` mediante el índice de 768 dimensiones y citó el documento seleccionado. La consulta tomó 28.57 s en total, incluidos dos reintentos explícitos tras fallos temporales de Gemini. Se eliminó la cuenta de prueba al terminar.

## Better Call Saul, 7 de diciembre de 2026

La prueba de la instalación local usó una cuenta temporal, MySQL de XAMPP y Gemini 3.5 Flash Lite. Se abrieron de nuevo el historial y los resultados de las tres imágenes ficticias.

| Imagen | Resultado guardado | Tiempo observado |
| --- | --- | ---: |
| Titular de referencia | Coincidieron los datos leídos. Gemini agregó una observación sobre la imagen. | 2.14 s |
| Otra persona | Se señalaron el nombre y la CURP distintos. El historial conservó también el intento que falló durante una interrupción del proveedor. | 6.99 s con un reintento |
| Vigencia vencida | Se señaló la fecha vencida. | 2.83 s |

El chat recuperó el folio solicitado de un documento de prueba mediante búsqueda vectorial de 768 dimensiones. Respondió en 2.53 s e incluyó una cita del documento. La cuenta y sus datos de prueba se eliminaron al terminar.

El recorrido de navegador también comprobó que el logotipo y las imágenes cargan, que los enlaces del manual entregan archivos PDF y Word, y que el chat conserva la pregunta cuando el proveedor devuelve un error temporal.

## Comprobación del 2 de diciembre de 2026

La revisión partió de `main` en `46e6d45`. Con Gemini y MySQL en ejecución, cada imagen produjo una revisión guardada. Se usaron datos ficticios y se eliminó la cuenta temporal al terminar.

| Ejemplo | Resultado de la comparación | Tiempo |
| --- | --- | ---: |
| Titular de referencia | Coinciden los datos leídos. Se conservó una nota del proveedor. | 2.39 s |
| Otra persona | Se señalaron las diferencias de nombre y CURP. | 1.97 s |
| Vigencia vencida | Se señaló la fecha de vencimiento. | 2.37 s |

El chat recuperó un fragmento privado con vectores de 768 dimensiones y devolvió el folio solicitado con su cita en 2.33 s. Las pruebas automatizadas pasaron con 132 casos del backend, 15 del frontend y 17 recorridos del navegador. El recorrido de práctica comprueba que el panel, el detalle y la revisión histórica muestran la misma comparación y conservan la observación del proveedor.

## Integración del 1 de diciembre de 2026

Se incorporaron los tres cambios de main hasta e56cedf. La validación previa de archivos, sus metadatos y el adjunto del chat utilizan la misma ingesta privada. La aplicación guarda los vectores en el MySQL de XAMPP. El módulo adicional de PostgreSQL/pgvector del repositorio está disponible por separado.

### Prueba con el proveedor real

Se crearon una cuenta y expedientes temporales en la aplicación en ejecución. Gemini leyó el contenido de cada imagen con la referencia del ejercicio y la aplicación registró una revisión por documento. El perfil conservó sus valores iniciales.

| Imagen | Resultado observado | Tiempo completo |
| --- | --- | ---: |
| Datos coincidentes | Nombre, CURP y nacimiento coincidieron. Gemini añadió una observación de lectura. | 2.75 s |
| Nombre y CURP diferentes | La comparación señaló ambos campos y registró una observación de lectura adicional. | 3.38 s |
| Vigencia vencida | La comparación marcó la vigencia vencida. | 2.16 s |

El chat con un documento sintético indexado obtuvo una cita privada y devolvió el folio solicitado en 4.78 s. La generación utilizó `gemini-3.5-flash-lite` con recuperación vectorial de 768 dimensiones. Los tiempos corresponden a estas solicitudes. La comprobación eliminó únicamente la cuenta y los datos creados para la prueba.

Pasaron las 132 pruebas del backend, las 12 del frontend y los 17 recorridos del navegador. La compilación de producción terminó correctamente. Estas pruebas usan datos aislados. Las capturas del manual proceden de esos recorridos con IA simulada. Para reproducir las lecturas reales, abre **Documentos → Probar con ejemplos**, autoriza al proveedor, analiza las imágenes y abre el historial de cada documento.

## Verificaciones anteriores

## Verificación actual · 27 de noviembre de 2026

Se mantuvo la base de `origin/main` 3b7526e, confirmada con fetch. No se descartaron cambios locales ni se publicó al repositorio remoto.

- Backend: **119 pruebas aprobadas** en bases temporales, incluidos aislamiento, CSRF, fechas inválidas, conflictos de revisión, exportación/borrado de pendientes y correcciones de texto/fotos con original preservado. Las consultas e índices dependientes se descartan al corregir; una lectura fallida conserva la corrección anterior.
- Frontend: **12 pruebas aprobadas** y compilación TypeScript/Vite correcta. **14 recorridos de navegador aprobados**, con persistencia tras recargar, índice semántico, citas, corrección de lectura, pendientes y recuperación de borradores como versión nueva. Sin errores JavaScript en esos recorridos; sin desbordamiento en las pantallas comprobadas a 390 y 320 píxeles.
- IA real sobre la instalación MySQL: Gemini `gemini-3.5-flash-lite`, embeddings de **768 dimensiones**, recuperación vectorial del folio sintético, cita privada validada y respuesta en **3010 ms**. Frontend HTTP 200 y proveedor verificado. La cuenta temporal y sus registros se eliminaron al finalizar. No se enviaron documentos reales del usuario.
- Frontend: ilustración SVG original del coche amarillo con puerta roja y desierto; tarjeta de Saul; menos frases decorativas; funciones y límites plegables. Los cuatro textos retirados siguen fuera de la interfaz.
- Manual: PDF y Word de 14 páginas, capturas de datos sintéticos, instrucciones de uso, privacidad, solución de problemas y arranque. Generado con el runtime de documentos y revisado tras renderizar; acceso desde Configuración.
- Servicios: MySQL 3306, API 8000 y frontend 5173. Apache conserva 80/443. Arranque con `iniciar.cmd`, sin activar manualmente el entorno ni usar Ollama.

Evidencia local: `tmp/nov27-backend.log`, `tmp/nov27-browser.log`, `tmp/mvp-browser-results.json`, `tmp/nov27-live-gemini.log` y `tmp/manual-render/`. Capturas reproducibles en `Documentation/manual-assets/`; generador editable en `Documentation/build_user_manual.py`. Los avisos de deprecación de LangGraph continúan; no son fallos de prueba. Los tiempos de IA son una medición, no una garantía de latencia. Cámara física, carga concurrente de producción, MFA y recuperación de cuentas quedan fuera de lo comprobado.

## Verificación anterior · 25 de noviembre de 2026

Configuración activa: Gemini `gemini-3.5-flash-lite` con razonamiento `LOW`; embeddings `gemini-embedding-001` de 768 dimensiones. Inicio con `iniciar.cmd`, sin Ollama. Se retiró también el adaptador local y el instalador; la API rechaza proveedores locales incluso iniciada directamente. MySQL de XAMPP conserva el puerto 3306 y Apache 80/443; frontend 5173 y API 8000.

| Comprobación | Resultado observado |
| --- | --- |
| Backend | 112 pruebas aprobadas en base temporal; proveedores externos simulados; rechazo de Ollama, reintento inmediato, lotes de más de 20 documentos y bloqueo de embeddings legados |
| Migración de vectores | 9 pruebas de migración repetidas con índices públicos y privados; copia íntegra, idempotencia y conflictos |
| Frontend | 12 pruebas aprobadas; TypeScript y Vite compilaron |
| Navegador | 11 recorridos aprobados; índice con consentimiento y consulta vectorial incluidos; cero errores JavaScript; proveedores simulados |
| Gemini real | Foto sintética: nombre, CURP y fechas extraídos; discrepancia al cambiar perfil; 13053 ms |
| Embeddings reales | Catálogo de 6 resúmenes/guías y 2 documentos sintéticos preparados; 768 dimensiones |
| Chat RAG real | Recuperó el folio sintético MX-7281, produjo cita privada y cita oficial validadas y persistió la consulta; 2746 ms incluyendo recuperación |
| Prueba real completa | 14 comprobaciones aprobadas, SQLite temporal eliminada; duración total 20628 ms |
| Aplicación encendida con MySQL real | Frontend HTTP 200; cuenta temporal, documento TXT, índice 768, chat vectorial con cita privada y consulta persistida. Gemini 3.5 Flash Lite verificado; 2428 ms. Cuenta y registros sintéticos eliminados al terminar |
| MySQL y catálogo | Tabla vector_documents creada y 6 entradas públicas indexadas con Gemini; no se indexaron documentos privados del usuario automáticamente |
| Aislamiento | Solo documentos seleccionados del propietario; cambios de contenido/modelo invalidan índices; borrado elimina vectores; publicación atómica |
| Latencia y errores | Plazo absoluto de 30 s para generación, 60 s para foto, 8 s para embedding de consulta; sin reintentos automáticos |

Evidencia local excluida de Git: `tmp/gemini-lite-running-app-verified.log`, `tmp/gemini-lite-full.log`, `tmp/cloud-latency-check.json`, `tmp/cloud-only-suite.log`, `tmp/cloud-only-browser.log`, `tmp/backend-final-nov25.log`, `tmp/vector-tests.log`, `tmp/gemini-complete-nov25.log`, `tmp/catalog-index-nov25.log`, `tmp/running-app-nov25.log`, `tmp/mvp-browser-results.json` y capturas `tmp/mvp-*.png`. Los ensayos de proveedor real enviaron únicamente datos sintéticos y los resúmenes públicos del catálogo.

El modelo gemini-3.5-flash tuvo un timeout de 30 s y un error temporal 503 en la comprobación final. Se eligió gemini-3.5-flash-lite después de probar generación breve, foto y chat RAG reales; manteniendo razonamiento LOW y evidencia acotada. La comprobación posterior con MySQL y Gemini tardó 3487 ms y validó el folio y la cita privada. Los tiempos indicados corresponden a mediciones, no a una garantía del servicio externo. OpenAI continúa integrado, pero la última comprobación de su clave devolvió saldo insuficiente; no se usa como respaldo automático. Permanecen advertencias de deprecación de LangGraph en Python 3.14, sin fallos de las pruebas.

El índice usa similitud coseno sobre vectores JSON en MySQL para un corpus pequeño; no requiere PostgreSQL ni pgvector. Vectorizar documentos no entrena los pesos del modelo. No se verificaron una cámara física, un despliegue remoto ni carga concurrente de producción.

La interfaz ya no muestra «ORIENTACIÓN LEGAL CON IA», «IDENTIDAD · CONSUMO · DOCUMENTOS», «TU DESPACHO DIGITAL · MÉXICO» ni «PAPELES EN ORDEN / MENOS ENREDOS». El tema Better Call Saul se conserva.

Se comprobó el cierre y arranque consecutivo mediante Windows PowerShell 5. Se corrigió la enumeración del arreglo JSON de procesos, se conserva su identificador y hora exacta de inicio y se espera su salida antes de reiniciar. Ambos puertos quedaron libres después del cierre; la aplicación final se dejó encendida. El comando absoluto de iniciar.cmd también se probó desde la carpeta Bautista sin modificar esa copia antigua.

## Historial de verificaciones

Las secciones siguientes describen estados anteriores y no la configuración activa.


Repositorio actualizado de `e4287a6` a `3b7526e` (`origin/main`). Se preservó una copia Git de los cambios locales previos a la combinación; no se publicó ni se envió ningún commit. Los cambios incluyen el pipeline de ingesta y RAG recibido, adaptado al MySQL de esta instalación. Las claves solo están en `backend/.env`, excluido de Git.

| Comprobación | Resultado observado |
| --- | --- |
| Backend | 86 pruebas aprobadas; base temporal y proveedores simulados |
| Frontend | 12 pruebas aprobadas; TypeScript y Vite compilaron |
| Navegador | 10 recorridos aprobados, cero errores JavaScript; IA simulada |
| PDF y DOCX | Extracción local, sesión y CSRF, aislamiento, descarga original exacta, texto seleccionable en chat y eliminación de registros asociados |
| Importación | Archivo máximo 6 MB; PDF hasta 200 páginas; rechazo de tipo falso, PDF sin texto y DOCX excesivo al descomprimir |
| MySQL real | MariaDB 10.4, `juridia`, 3306; perfil, archivo, historial, versiones, Unicode y textos mayores a 64 KB persistidos |
| API con MySQL real | Cuenta sintética, perfil, expediente, PDF, descarga, consulta documental, historial y borrado correctos; datos de prueba limpiados |
| Migración | SQLite vacío conservado; copia de tablas actuales incluida ingesta; pruebas de conflictos, rollback y repetición idempotente |
| Diseño | Better Call Saul revisado en acceso, trámites, documentos y chat; móvil de 390 px y chat de 320 px sin desbordamiento |
| OpenAI real | Generación 429, `credit_balance_exhausted` / `insufficient_quota` |
| Gemini real | Lista de modelos 200; generación `gemini-flash-latest` 503/UNAVAILABLE o timeout; foto sintética guardada con error explícito, sin simular lectura |
| Proveedor activo | Ollama `qwen3.5:4b-q4_K_M`; las claves de nube se conservan para activación explícita |
| Ollama real, repetición actual | 10 comprobaciones aprobadas: foto sintética leída en 60918 ms, nombre/CURP/fechas correctos, discrepancia de perfil detectada y consulta de 567 caracteres con dos citas oficiales validadas en 34342 ms |
| Dependencias | Nuevas dependencias del pipeline instaladas y lock actualizado; `pip check` correcto |
| Secretos | 182 archivos versionados o pendientes escaneados: ninguna clave ni contraseña local encontrada |

XAMPP mantiene Apache en 80/443 y MySQL en 3306. El límite MySQL `max_allowed_packet` se elevó de 1 MB a 16 MB para archivos privados; respaldo anterior: `tmp/backups/xampp-my-20261122-231812.ini`. Frontend 5173, backend 8000. La aplicación usa un usuario de base dedicado, sin permisos globales ni DROP.

Evidencia excluida de Git: `tmp/backend-tests.log`, `tmp/live-ollama-verification.log`, `tmp/mvp-browser-results.json` y capturas `tmp/mvp-*.png`. Las pruebas reales de nube usaron datos sintéticos; no se enviaron documentos personales. Las pruebas del navegador simulan únicamente IA, no autenticación, almacenamiento ni extracción PDF. La prueba real de Ollama usó y eliminó una base SQLite aislada; MySQL quedó sin cuentas sintéticas.

No se verificó generación exitosa en OpenAI ni Gemini. No se activó pgvector ni se convirtió el catálogo limitado en un corpus jurídico completo. Las dependencias LangGraph heredadas emiten advertencias de deprecación con Python 3.14. No se probó una cámara física, despliegue remoto ni carga concurrente de producción.

## Verificación anterior del MVP México · 22 de noviembre de 2026

La siguiente sección describe el estado anterior a la integración de XAMPP, PDF/DOCX y Gemini.

| Comprobación | Resultado observado |
| --- | --- |
| Backend, `python -m pytest -q` | 56 pruebas aprobadas en SQLite temporal; proveedor de IA simulado |
| Frontend, `npm test` | 4 pruebas aprobadas |
| `npm run build` | Compilación TypeScript y Vite correcta |
| `node scripts/verify-mvp.mjs` | 9 recorridos aprobados con navegador, API, autenticación, archivos y base temporal reales; IA simulada |
| Flujo de fotos | Vista previa, consentimiento, carga, extracción simulada, comparación con perfil, alerta tras cambiar nombre y persistencia al recargar |
| Aislamiento | Acceso entre cuentas rechazado; archivos requieren sesión; cambios exigen CSRF; administración requiere lista explícita |
| Errores y concurrencia | Imagen inválida rechazada; foto conservada ante fallo de IA; lectura previa conservada ante reintento fallido; respuestas obsoletas rechazadas |
| Borrado | Fotos y consultas dependientes eliminadas; comparaciones cruzadas recalculadas |
| Navegador | 0 errores JavaScript; Trámites y Chat sin desbordamiento a 390 px |
| Inspección visual | Escritorio, móvil y diálogo con alerta revisados a partir de capturas |
| Dependencias | `pip check` sin incompatibilidades |
| Secretos | Clave únicamente en `backend/.env`, ignorado por Git; ningún secreto detectado en archivos versionados o pendientes de versionar |
| OpenAI real: acceso al modelo | HTTP 200 para `gpt-4.1-mini` |
| OpenAI real: generación | HTTP 429: `credit_balance_exhausted` / `insufficient_quota`; el adaptador muestra el mensaje de saldo agotado |
| Ollama real: visión | `qwen3.5:4b-q4_K_M` extrajo nombre, CURP, nacimiento y vigencia correctos de la imagen sintética; 175702 ms en el primer uso |
| Ollama real: discrepancias | Cambiar el perfil produjo `PROFILE_FULL_NAME`; la ficha sintética no se confundió con una identificación oficial |
| Ollama real: chat | Consulta generada y guardada, 595 caracteres y una cita oficial validada; 32760 ms |
| Prueba real aislada | `scripts/verify_local_ai.py`: 10 comprobaciones, incluyendo persistencia de foto y consulta; SQLite temporal eliminada al terminar |
| Inicio local | `iniciar.ps1 -SegundoPlano` inicia SQLite, FastAPI y Vite; no necesita XAMPP |

Evidencia local excluida de Git: `tmp/mvp-browser-results.json`, `tmp/mvp-desktop.png`, `tmp/mvp-mobile.png` y `tmp/mvp-document-review.png`. Las fotos de prueba son sintéticas y las respuestas de IA de los recorridos están marcadas como simuladas. No se enviaron documentos personales en la prueba de la clave real.

**Límite de verificación:** OpenAI no completó generación por falta de saldo. Ollama sí completó visión y chat reales con datos sintéticos; esto comprueba el flujo, no establece una tasa de precisión con documentos reales o fotos difíciles. No se probó una cámara física de teléfono, despliegue remoto, PostgreSQL, carga concurrente real ni certificación de accesibilidad. Persiste una advertencia de deprecación de Starlette sobre su cliente de pruebas httpx.

## Evidencia histórica · 15 de octubre de 2026

Incremento 0.3: historial persistente de borradores y recuperación como nueva revisión; búsqueda documental y plantillas sin IA seleccionables; navegación por URL; mejoras de sesión y conexión; interfaz refinada en escritorio y móvil; arranque local con cuentas por defecto y parada de procesos registrados.

| Comprobación | Resultado |
|---|---|
| `npm run build` | TypeScript y compilación correctos |
| `npm test` | 4 pruebas de dominio aprobadas |
| `python -m pytest -q` | 12 pruebas de API aprobadas; SQLite temporal aislado |
| `python scripts/verify_browser.py` | 12 recorridos aprobados contra la API real con MySQL, incluida la exportación del historial |
| Historial persistente | Crear, editar, recargar, consultar y recuperar una versión como v3 |
| Aislamiento y borrado de versiones | Historial privado; conflicto de revisión rechazado; limpieza al eliminar borrador o expediente |
| Consultas sin IA | No invocan al proveedor; solo documentos seleccionados; borrado invalida también entradas sin citas |
| Generación simulada en pruebas | Citas válidas admitidas; citas inventadas y fallos del proveedor rechazados sin guardar |
| Navegador | 0 errores JavaScript; 0 infracciones axe WCAG 2 A/AA en inicio y acceso |
| Móvil | Sin desbordamiento a 390 y 320 px en las pantallas comprobadas |
| Dependencias Python | `pip check` sin incompatibilidades; PyMySQL y python-dotenv incorporados al lock |
| Modelo local real | `verify_ai.py`: qwen3.5:4b-q4_K_M generó una revisión con 2 citas literales verificadas en 148.8 s, incluyendo la carga inicial |
| Inicio y parada | Se verificó la liberación de 5173, 8000 y 11434 al detener los procesos propios, incluidos sus hijos |
| Estado final | Reinicio correcto; frontend HTTP 200; API 0.3.0 en estado `ok`, MySQL conectado y modelo local disponible |

Las comprobaciones de navegador crean una cuenta temporal y eliminan únicamente sus propios registros al terminar. Capturas: `tmp/juridia-desktop-verified.png`, `tmp/juridia-mobile-390.png`, `tmp/juridia-mobile-320.png`, `tmp/juridia-login.png` y las variantes móviles del acceso. Informe: `tmp/browser-results.json`. Se inspeccionaron visualmente escritorio, acceso y móvil.

La suite Python conserva un aviso de deprecación del cliente de pruebas Starlette/httpx. No afecta al resultado. La inspección automática no certifica accesibilidad completa. PDF/DOCX/OCR, corpus jurídico, MFA y despliegue productivo siguen pendientes. Las versiones históricas que no se almacenaron en entregas anteriores no se pueden reconstruir; se conserva la versión disponible al comenzar a editar con esta base.

## Evidencia histórica de la primera implementación

Fecha: 7 de octubre de 2026. Esta evidencia corresponde al código inicial, no a la certificación de los 24 criterios de aceptación del diseño completo.

Publicación privada confirmada por Sites con estado `succeeded`: https://bautista-legal.dtm123.chatgpt.site. Commit del frontend: `0f02aec595974bab2c5d73c37eea99f6aeb73bc1`. El empaquetador se ejecutó con Git Bash y rutas POSIX por incompatibilidad del comando Bash predeterminado de Windows; se conservó el mismo código compilado y enviado.

## Comprobaciones ejecutadas

| Comprobación | Resultado | Cobertura |
|---|---|---|
| `npm run build` | Correcto | TypeScript y compilación Vite de la interfaz |
| `npm test` | 4 pruebas aprobadas | Abstención, citas privadas literales, filtro por expediente, contexto histórico y avisos en plantilla |
| `python -m pytest -q` | 8 pruebas aprobadas | Sesión, CSRF, origen, acceso entre cuentas, límites, borrado dependiente, conflicto de revisiones y validación de documentos |
| `node scripts/verify-browser.mjs` | 7 recorridos aprobados | Crear/buscar expediente; cargar/revisar TXT; consultar/citar/exportar; crear/editar/exportar borrador; eliminación dependiente; móvil a 390 y 320 px |
| axe-core, pantalla inicial | 0 infracciones detectadas en reglas WCAG 2 A/AA | Comprobación automatizada en Chromium; no certifica accesibilidad completa |
| Errores JavaScript durante los recorridos | 0 | Navegador Chromium en modo de pruebas |
| Revisión visual | Realizada en escritorio; capturas móviles generadas | Capturas en `tmp/`, fuera del paquete publicado |

Se corrigieron dos casos negativos durante la revisión del backend: CSRF con caracteres no ASCII (rechazado con 403) e intento de reutilizar un UUID documental de otra cuenta (404 sin confirmar existencia).

El único aviso de la suite de Python es una deprecación de Starlette sobre el uso de `httpx` en su cliente de pruebas. No se presentaron fallos de pruebas.

Los adjuntos original y reenviado son idénticos por SHA-256: `49A4BE576E2E545B477CAADED752A428D55483A4B6109C479EAC8B0E7A65BE89`.

## Alcance y límites

- Se comprobó la API mediante su cliente de pruebas y SQLite. La interfaz se recorrió en modo demostración. PostgreSQL y un despliegue remoto de FastAPI no se han verificado.
- El navegador integrado no estaba disponible. La revisión visual y de interacción se realizó con Chromium local de Playwright.
- WebMCP tiene registro opcional con validación de entrada y un único comando para preparar una consulta; no envía la consulta. La API experimental del navegador no estaba disponible para validación nativa. Su ausencia no afecta las funciones normales.
- La carga activa admite exclusivamente TXT UTF-8, hasta 1 MB. No se ejecutan archivos ni instrucciones contenidas en documentos.
- La búsqueda de fragmentos es determinista. No se midieron generación, calidad de embeddings, recuperación vectorial o evaluación de un LLM porque no están conectados.
- No se realizaron pruebas de carga, restauración, antivirus, MFA, OCR, compatibilidad multinavegador ni certificación WCAG.
- La exportación descargada ya está bajo control del usuario. El borrado interno no elimina archivos previamente descargados.
- Las revisiones de borrador conservan el texto original y el número de la última versión; no existe todavía un historial recuperable de todas las versiones.
- Conservación, acceso administrativo, corpus, RAG, cifrado y operación productiva siguen pendientes conforme a `README.md` y al diseño original.

## Trazabilidad de este incremento

| Área del diseño | Estado de esta base |
|---|---|
| M01 Identidad | Registro, acceso, sesión, CSRF, Argon2id y aislamiento local; recuperación/MFA pendientes |
| M02 Expedientes | Crear, editar, buscar, contexto territorial/temporal y borrado asociado |
| M03 Documentos | TXT, visualización, validación básica y borrado; no ingesta binaria/worker |
| M04 Consultas | Contexto, referencias privadas, abstención y exportación; sin modelo ni corpus |
| M05 Borradores | Plantilla, edición, versión actual y exportación TXT |
| M06 Fuentes | Vista informativa de estado; no administración ni fuentes cargadas |
| M07 Privacidad | Exportación del espacio y eliminación local de artefactos; flujos de cuenta/retención pendientes |
| M08 Auditoría/evaluación | Pruebas automatizadas y correlación HTTP; auditoría completa y evaluación RAG pendientes |
