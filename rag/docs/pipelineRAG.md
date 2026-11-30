**PASO 2**
La tarea de **recuperación híbrida y filtrado normativo (Retrieval Layer)** es un servicio determinista en el backend (invocado como herramienta o nodo por LangGraph) cuyo objetivo es consultar PostgreSQL (`pgvector` + búsqueda de texto completo) para extraer únicamente los fragmentos legales o contractuales **vigentes, jurisdiccionalmente aplicables y verificables** que respaldan una consulta o el análisis de una cláusula.

En esta capa tampoco interviene el LLM generativo: toda la lógica se resuelve mediante consultas SQL indexadas, fusión de rankings y un modelo *reranker* local para evitar que normas derogadas, de otra jurisdicción o irrelevantes lleguen al contexto del modelo.

---

### Contrato de Entrada y Salida (I/O)

* **Entrada:**
* Consulta normalizada (texto de la duda legal o texto de una cláusula contractual) y su vector embedding.
* Contexto obligatorio del caso (`EventCase`): jurisdicción jerárquica (país, estado, municipio), fecha del evento (`event_date`) y tipo de evento.
* Alcance de búsqueda (`corpus_type`: normativa oficial vs. documentos del propio caso) y límite `top_k`.


* **Salida:**
* Lista ordenada de objetos `RetrievedChunk`, cada uno con el texto del fragmento, su puntuación final y sus metadatos completos de citación (`source_title`, `article_or_section`, `jurisdiction`, `authority_level`, `effective_date`, `version`, `status`).
* Banderas de control para el grafo: `sufficient_evidence` (`bool`) y `potential_conflict` (`bool`).



---

### Desglose Técnico de la Tarea

1. **Indexación Dual y Metadatos Relacionales en PostgreSQL**
* Estructurar la tabla de fragmentos (`document_chunks`) separando las columnas de filtrado exacto (`jurisdiction`, `authority_level`, `effective_date`, `expiration_date`, `status`, `version`, `corpus_type`) con índices `B-Tree` compuestos.
* Mantener un índice vectorial `HNSW` (distancia coseno `<=>`) sobre la columna `embedding` (`vector`) para similitud semántica.
* Mantener una columna `tsvector` (generada con diccionario `'spanish'` + `unaccent`) con índice `GIN` para coincidencias léxicas exactas de artículos, fracciones y términos técnicos (ej. *"licencia de funcionamiento"*, *"protección civil"*, *"fuerza mayor"*).


2. **Pre-filtrado Estricto por Jurisdicción, Vigencia y Estado**
* Aplicar las reglas de negocio directamente en la cláusula `WHERE` **antes** de ejecutar el ranking final (nunca filtrar después de recuperar los *top-k* globales):
* **Jurisdicción:** Incluir normas federales, estatales correspondientes al estado del evento y municipales correspondientes al municipio exacto.
* **Vigencia temporal:** Exigir `status = 'active'` y `effective_date <= event_date` (y `expiration_date IS NULL OR expiration_date > event_date`) para impedir citar reglamentos abrogados o que aún no entran en vigor en la fecha del evento.




3. **Búsqueda Híbrida con Reciprocal Rank Fusion (RRF)**
* Ejecutar en una sola consulta SQL (mediante CTEs) dos búsquedas paralelas sobre el subconjunto ya pre-filtrado:
* **Rama Semántica:** Top 30 fragmentos más cercanos por distancia vectorial en `pgvector`.
* **Rama Léxica:** Top 30 fragmentos con mayor relevancia en `ts_rank_cd` sobre `tsvector`.


* Combinar ambas listas mediante **Reciprocal Rank Fusion (RRF)**:

$$\text{score}_{\text{RRF}}(d) = \frac{1}{k + r_{\text{vec}}(d)} + \frac{1}{k + r_{\text{lex}}(d)} \quad (k = 60)$$


* Esto asegura recuperar tanto obligaciones descritas con lenguaje distinto al de la ley como artículos citados por número exacto.


4. **Reranking Semántico y Ponderación por Jerarquía Normativa**
* Tomar los primeros 15–20 candidatos del RRF y evaluarlos con un *Cross-Encoder* local (`FlashRank` o `BAAI/bge-reranker-v2-m3`) frente a la consulta original para calcular su relevancia real.
* Aplicar un ajuste determinista según `authority_level` (por ejemplo: Ley Federal > Ley Estatal > Reglamento Municipal > Guía Operativa) para que, ante puntuaciones cercanas, las fuentes de mayor jerarquía prevalezcan sobre criterios secundarios.


5. **Control de Abstención y Detección de Conflictos**
* **Umbral de suficiencia:** Si ningún fragmento supera el puntaje mínimo de relevancia del reranker o el filtro devuelve cero registros para esa jurisdicción, marcar `sufficient_evidence = False` y retornar una lista vacía para obligar al grafo a abstenerse de responder sin respaldo.
* **Detección de contradicciones:** Si entre los fragmentos aprobados coexisten disposiciones activas con reglas divergentes sobre el mismo parámetro (por ejemplo, límites de horario o aforo distintos entre dos ordenamientos vigentes), marcar `potential_conflict = True` y conservar ambos fragmentos para que la respuesta exponga la discrepancia sin ocultarla.



---

### Casos Borde que Debe Cubrir la Implementación

* **Baja selectividad en índices HNSW:** Cuando el filtro por municipio deja pocos registros en la tabla, una búsqueda HNSW estándar puede devolver menos resultados de los esperados; habilitar `hnsw.iterative_scan = relaxed_order` en la sesión de PostgreSQL para garantizar que el índice continúe explorando hasta completar el `top_k` válido.
* **Aislamiento de espacios de búsqueda:** En el análisis de contratos (**UC-003**), ejecutar consultas separadas contra `corpus_type = 'regulation'` (leyes) y `corpus_type = 'case_contract'` (cláusulas del contrato subido) para evitar que el texto del propio contrato desplace a la normativa oficial en el ranking.
* **Normalización ortográfica:** Configurar el diccionario de búsqueda de texto completo con `unaccent` para que consultas sin tildes (*"clausula"*, *"poliza"*, *"inspeccion"*) coincidan sin pérdida de recall con el texto normativo acentuado.

