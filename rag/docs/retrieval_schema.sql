-- =============================================================================
-- PASO 2 — Retrieval Layer: DDL para document_chunks
-- =============================================================================
-- Aplica este script UNA VEZ sobre la base juridIA después de haber ejecutado
-- el schema de ingesta (001_rag_schema.sql).
--
-- Requisitos previos:
--   CREATE EXTENSION IF NOT EXISTS vector;
--   CREATE EXTENSION IF NOT EXISTS unaccent;
--   CREATE TEXT SEARCH CONFIGURATION spanish_unaccent ( COPY = spanish );
--   ALTER TEXT SEARCH CONFIGURATION spanish_unaccent
--       ALTER MAPPING FOR hword, hword_part, word
--       WITH unaccent, spanish_stem;
-- =============================================================================

-- ---------------------------------------------------------------------------
-- 1. Tabla principal de fragmentos normativos y contractuales
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS document_chunks (
    id                  UUID PRIMARY KEY,

    -- Referencia al pipeline de ingesta
    ingestion_run_id    UUID        NOT NULL
                            REFERENCES ingestion_runs(id) ON DELETE CASCADE,
    ordinal             INTEGER     NOT NULL,

    -- ── Texto ──────────────────────────────────────────────────────────────
    citation_text       TEXT        NOT NULL,       -- Texto que se mostrará como cita
    embedding_input     TEXT        NOT NULL,       -- Texto contextualizado enviado al modelo
    content_hash        CHAR(64)    NOT NULL,       -- SHA-256 del citation_text
    embedding_input_hash CHAR(64)   NOT NULL,       -- SHA-256 del embedding_input

    -- ── Localización normativa ─────────────────────────────────────────────
    source_title        TEXT        NOT NULL DEFAULT '',
    article_or_section  TEXT        NOT NULL DEFAULT '',
    hierarchy           JSONB       NOT NULL DEFAULT '{}',
    locator             TEXT        NOT NULL DEFAULT '',

    -- ── Jurisdicción y vigencia ────────────────────────────────────────────
    -- country / state / municipality permiten filtrado jerárquico
    country             VARCHAR(100) NOT NULL DEFAULT 'México',
    state               VARCHAR(100) NOT NULL DEFAULT '',
    municipality        VARCHAR(200) NOT NULL DEFAULT '',
    jurisdiction        VARCHAR(50)  NOT NULL DEFAULT 'federal',
        -- Valores: 'federal' | 'state' | 'municipal'
    authority_level     SMALLINT     NOT NULL DEFAULT 1,
        -- 1 = Ley Federal, 2 = Ley Estatal, 3 = Reglamento Municipal, 4 = Guía/Circular
    effective_date      DATE,
    expiration_date     DATE,
    version             VARCHAR(40)  NOT NULL DEFAULT '1',
    status              VARCHAR(20)  NOT NULL DEFAULT 'active',
        -- 'active' | 'repealed' | 'draft'

    -- ── Corpus ────────────────────────────────────────────────────────────
    corpus_type         VARCHAR(30)  NOT NULL DEFAULT 'regulation',
        -- 'regulation' | 'case_contract'
    case_id             UUID,           -- Referencia al caso (si corpus_type = 'case_contract')

    -- ── Embedding ─────────────────────────────────────────────────────────
    embedding           vector(384),
    embedding_status    VARCHAR(20)  NOT NULL DEFAULT 'pending',
        -- 'pending' | 'ready' | 'failed'

    -- ── FTS ───────────────────────────────────────────────────────────────
    -- Columna generada: combina citation_text + source_title + locator
    -- para búsqueda de texto completo con unaccent.
    tsv                 TSVECTOR
                            GENERATED ALWAYS AS (
                                to_tsvector(
                                    'spanish_unaccent',
                                    coalesce(source_title, '') || ' ' ||
                                    coalesce(locator, '') || ' ' ||
                                    coalesce(citation_text, '')
                                )
                            ) STORED,

    CHECK (embedding_status <> 'ready' OR embedding IS NOT NULL),
    UNIQUE (ingestion_run_id, ordinal)
);

-- ---------------------------------------------------------------------------
-- 2. Índices de filtrado exacto (B-Tree compuesto)
-- ---------------------------------------------------------------------------

-- Filtro primario por jurisdicción + vigencia + estado
CREATE INDEX IF NOT EXISTS ix_dc_jurisdiction_status
    ON document_chunks (jurisdiction, status, effective_date, expiration_date);

-- Filtro por corpus y caso (para separar regulación de contratos del caso)
CREATE INDEX IF NOT EXISTS ix_dc_corpus_type
    ON document_chunks (corpus_type, case_id);

-- Filtro por nivel de autoridad (para ponderación post-RRF)
CREATE INDEX IF NOT EXISTS ix_dc_authority_level
    ON document_chunks (authority_level);

-- Filtro territorial compuesto
CREATE INDEX IF NOT EXISTS ix_dc_territory
    ON document_chunks (country, state, municipality);

-- ---------------------------------------------------------------------------
-- 3. Índice vectorial HNSW (similitud coseno)
-- ---------------------------------------------------------------------------
CREATE INDEX IF NOT EXISTS ix_dc_embedding_hnsw
    ON document_chunks
    USING hnsw (embedding vector_cosine_ops)
    WITH (m = 16, ef_construction = 64);

-- ---------------------------------------------------------------------------
-- 4. Índice GIN para búsqueda de texto completo
-- ---------------------------------------------------------------------------
CREATE INDEX IF NOT EXISTS ix_dc_tsv_gin
    ON document_chunks
    USING gin (tsv);

-- ---------------------------------------------------------------------------
-- 5. Comentarios
-- ---------------------------------------------------------------------------
COMMENT ON TABLE  document_chunks IS
    'Fragmentos normativos y contractuales con embedding pgvector y FTS para recuperación híbrida.';
COMMENT ON COLUMN document_chunks.tsv IS
    'tsvector generado con diccionario spanish_unaccent; permite coincidir sin tildes.';
COMMENT ON COLUMN document_chunks.authority_level IS
    '1=Ley Federal, 2=Ley Estatal, 3=Reglamento Municipal, 4=Guía/Circular. Menor = mayor jerarquía.';
COMMENT ON COLUMN document_chunks.corpus_type IS
    '''regulation'': normativa oficial. ''case_contract'': cláusulas del contrato del caso (UC-003).';
