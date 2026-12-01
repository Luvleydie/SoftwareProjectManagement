"""Retrieval Layer — Paso 2 del pipeline RAG.

Servicio determinista de recuperación híbrida y filtrado normativo.
No interviene ningún LLM: toda la lógica usa SQL indexado, Reciprocal
Rank Fusion y un reranker local opcional.

Interfaz principal
------------------
    result = retrieve(query, engine, reranker=None)

Parámetros de consulta
----------------------
Véase ``RetrievalQuery`` en ``rag/state.py``.

Casos borde cubiertos
---------------------
* Baja selectividad HNSW → ``hnsw.iterative_scan = relaxed_order``.
* Corpus separados (normativa vs. contrato del caso).
* Normalización ortográfica via ``unaccent`` en el diccionario FTS.
* Abstención cuando no hay evidencia suficiente.
* Detección de disposiciones activas contradictorias.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import date
from typing import Any, Protocol, runtime_checkable

from sqlalchemy import text
from sqlalchemy.engine import Engine

from .state import RetrievalQuery, RetrievedChunk, RetrievalResult

logger = logging.getLogger(__name__)

# ── Constantes ────────────────────────────────────────────────────────────────

RRF_K: int = 60                     # constante de suavizado RRF
SEMANTIC_CANDIDATES: int = 30       # top-k rama semántica antes de RRF
LEXICAL_CANDIDATES: int = 30        # top-k rama léxica antes de RRF
RERANK_CANDIDATES: int = 20         # candidatos enviados al reranker
MIN_RERANK_SCORE: float = 0.0       # umbral de puntuación del reranker (0 = sin corte)
DEFAULT_TOP_K: int = 5

# Pesos de ajuste por nivel de autoridad (menor nivel = mayor jerarquía = más peso)
# El valor sumado al score RRF evita mezclar escalas; el ajuste es aditivo.
AUTHORITY_BOOST: dict[int, float] = {
    1: 0.04,   # Ley Federal
    2: 0.02,   # Ley Estatal
    3: 0.01,   # Reglamento Municipal
    4: 0.00,   # Guía / Circular
}


# ── Protocolo para reranker opcional ─────────────────────────────────────────

@runtime_checkable
class Reranker(Protocol):
    """Interfaz mínima para un Cross-Encoder local (FlashRank, BGE, etc.)."""

    def rank(
        self,
        query: str,
        passages: list[str],
        top_k: int,
    ) -> list[tuple[int, float]]:
        """Devuelve lista de (índice_original, score) ordenada por score desc."""
        ...


# ── Helpers internos ─────────────────────────────────────────────────────────

def _vec_literal(vector: list[float]) -> str:
    """Convierte una lista de floats al literal '[x,y,...]' de pgvector."""
    return "[" + ",".join(f"{v:.8f}" for v in vector) + "]"


def _build_jurisdiction_filter(query: RetrievalQuery) -> tuple[str, dict]:
    """Construye la cláusula WHERE de jurisdicción y vigencia.

    Incluye normas federales + normas del estado del evento + normas del
    municipio exacto; exige status='active' y vigencia en la fecha del evento.
    """
    params: dict[str, Any] = {}
    clauses: list[str] = ["dc.country = :country"]
    params["country"] = query.country

    # ── Jurisdicción jerárquica ───────────────────────────────────────────
    jur_parts: list[str] = ["dc.jurisdiction = 'federal'"]

    if query.state:
        params["state"] = query.state
        jur_parts.append(
            "(dc.jurisdiction = 'state' AND dc.state = :state)"
        )

    if query.municipality:
        params["municipality"] = query.municipality
        jur_parts.append(
            "(dc.jurisdiction = 'municipal' AND dc.municipality = :municipality)"
        )

    clauses.append(f"({' OR '.join(jur_parts)})")

    # ── Vigencia temporal ─────────────────────────────────────────────────
    if query.event_date:
        params["event_date"] = query.event_date
        clauses.append(
            "dc.status = 'active'"
            " AND (dc.effective_date IS NULL OR dc.effective_date <= :event_date)"
            " AND (dc.expiration_date IS NULL OR dc.expiration_date > :event_date)"
        )
    else:
        clauses.append("dc.status = 'active'")

    # ── Corpus ────────────────────────────────────────────────────────────
    if query.corpus_type:
        params["corpus_type"] = query.corpus_type
        clauses.append("dc.corpus_type = :corpus_type")

        if query.corpus_type == "case_contract" and query.case_id:
            params["case_id"] = query.case_id
            clauses.append("dc.case_id = :case_id")

    if query.corpus_type != "case_contract" or not query.case_id:
        clauses.append("dc.corpus_type <> 'case_contract'")
    return " AND ".join(clauses), params


def _hybrid_query_sql(where: str) -> str:
    """Genera la consulta SQL de recuperación híbrida con RRF.

    Estructura:
      1. CTE ``semantic``: top-30 por similitud coseno (pgvector).
      2. CTE ``lexical``:  top-30 por ts_rank_cd (FTS).
      3. CTE ``rrf``:      fusión de rankings con la fórmula RRF.
      4. SELECT final:     une con la tabla para recuperar todos los campos.
    """
    return f"""
WITH semantic AS (
    SELECT
        dc.id,
        ROW_NUMBER() OVER (ORDER BY dc.embedding <=> CAST(:query_vec AS vector)) AS rank_vec
    FROM document_chunks dc
    WHERE {where}
      AND dc.embedding_status = 'ready'
      AND dc.embedding IS NOT NULL
    ORDER BY dc.embedding <=> CAST(:query_vec AS vector)
    LIMIT {SEMANTIC_CANDIDATES}
),
lexical AS (
    SELECT
        dc.id,
        ROW_NUMBER() OVER (ORDER BY ts_rank_cd(dc.tsv, query) DESC) AS rank_lex
    FROM document_chunks dc,
         to_tsquery('spanish_unaccent', :ts_query) AS query
    WHERE {where}
      AND dc.tsv @@ to_tsquery('spanish_unaccent', :ts_query)
    ORDER BY ts_rank_cd(dc.tsv, query) DESC
    LIMIT {LEXICAL_CANDIDATES}
),
rrf AS (
    SELECT
        COALESCE(s.id, l.id) AS id,
        COALESCE(1.0 / ({RRF_K} + s.rank_vec), 0.0)
            + COALESCE(1.0 / ({RRF_K} + l.rank_lex), 0.0) AS rrf_score
    FROM semantic s
    FULL OUTER JOIN lexical l ON s.id = l.id
)
SELECT
    dc.id,
    dc.citation_text,
    dc.source_title,
    dc.article_or_section,
    dc.locator,
    dc.jurisdiction,
    dc.authority_level,
    dc.effective_date,
    dc.expiration_date,
    dc.version,
    dc.status,
    dc.state,
    dc.municipality,
    dc.corpus_type,
    dc.hierarchy,
    rrf.rrf_score
FROM rrf
JOIN document_chunks dc ON rrf.id = dc.id
ORDER BY rrf.rrf_score DESC
LIMIT {RERANK_CANDIDATES}
"""


def _to_tsquery(text_query: str) -> str:
    """Convierte texto libre en un tsquery AND de términos individuales.

    Elimina stopwords toscas y conecta con ``&``.  Para producción se
    puede usar ``plainto_tsquery`` directamente desde SQL, pero así
    mantenemos el control sobre la consulta inyectada.
    """
    # Quitar caracteres especiales de tsquery
    import re
    clean = re.sub(r"[^\w\s]", " ", text_query, flags=re.UNICODE)
    tokens = [t.strip() for t in clean.split() if len(t.strip()) > 2]
    if not tokens:
        return "AND"  # tsquery inválido controlado; la rama léxica devolverá 0 resultados
    return " & ".join(tokens)


def _apply_authority_boost(chunks: list[RetrievedChunk]) -> list[RetrievedChunk]:
    """Suma un boost determinista al score según el nivel jerárquico."""
    boosted = []
    for chunk in chunks:
        boost = AUTHORITY_BOOST.get(chunk.authority_level, 0.0)
        boosted.append(
            RetrievedChunk(
                chunk_id=chunk.chunk_id,
                citation_text=chunk.citation_text,
                rrf_score=chunk.rrf_score + boost,
                rerank_score=chunk.rerank_score,
                final_score=chunk.final_score,
                source_title=chunk.source_title,
                article_or_section=chunk.article_or_section,
                locator=chunk.locator,
                jurisdiction=chunk.jurisdiction,
                authority_level=chunk.authority_level,
                effective_date=chunk.effective_date,
                expiration_date=chunk.expiration_date,
                version=chunk.version,
                status=chunk.status,
                state=chunk.state,
                municipality=chunk.municipality,
                corpus_type=chunk.corpus_type,
                hierarchy=chunk.hierarchy,
            )
        )
    return sorted(boosted, key=lambda c: c.rrf_score, reverse=True)


def _detect_conflict(chunks: list[RetrievedChunk]) -> bool:
    """Detecta si hay disposiciones activas contradictorias.

    Heurística: si dos chunks distintos comparten la misma
    ``article_or_section`` base pero provienen de jurisdicciones diferentes
    o de versiones distintas de la misma fuente, se considera conflicto
    potencial.  Puede refinarse con un modelo semántico ligero.
    """
    seen: dict[str, str] = {}  # article_or_section → jurisdiction
    for chunk in chunks:
        key = chunk.article_or_section.strip().lower()
        if not key:
            continue
        if key in seen and seen[key] != chunk.jurisdiction:
            return True
        seen[key] = chunk.jurisdiction
    return False


def _run_reranker(
    query_text: str,
    candidates: list[RetrievedChunk],
    reranker: Reranker,
    top_k: int,
) -> list[RetrievedChunk]:
    """Aplica el reranker y devuelve los top_k con final_score actualizado."""
    passages = [c.citation_text for c in candidates]
    ranked = reranker.rank(query_text, passages, top_k=len(candidates))
    # ranked: list[(original_index, score)]
    scored = []
    for original_idx, score in ranked:
        c = candidates[original_idx]
        scored.append(
            RetrievedChunk(
                chunk_id=c.chunk_id,
                citation_text=c.citation_text,
                rrf_score=c.rrf_score,
                rerank_score=score,
                final_score=c.rrf_score + score * 0.5,  # ponderación conservadora
                source_title=c.source_title,
                article_or_section=c.article_or_section,
                locator=c.locator,
                jurisdiction=c.jurisdiction,
                authority_level=c.authority_level,
                effective_date=c.effective_date,
                expiration_date=c.expiration_date,
                version=c.version,
                status=c.status,
                state=c.state,
                municipality=c.municipality,
                corpus_type=c.corpus_type,
                hierarchy=c.hierarchy,
            )
        )
    scored.sort(key=lambda c: c.final_score, reverse=True)
    return scored[:top_k]


# ── Función principal ─────────────────────────────────────────────────────────

def retrieve(
    query: RetrievalQuery,
    engine: Engine,
    *,
    reranker: Reranker | None = None,
    min_score: float = MIN_RERANK_SCORE,
) -> RetrievalResult:
    """Ejecuta la recuperación híbrida y devuelve fragmentos rankeados.

    Parameters
    ----------
    query:
        Consulta con texto, embedding, contexto jurisdiccional y límites.
    engine:
        SQLAlchemy Engine conectado a PostgreSQL+pgvector.
    reranker:
        Cross-Encoder local opcional.  Si es None, el score final = RRF + boost.
    min_score:
        Umbral mínimo de ``final_score`` para incluir un fragmento.
        Si ninguno lo supera, ``sufficient_evidence = False``.

    Returns
    -------
    RetrievalResult
        Lista ordenada de ``RetrievedChunk`` y banderas de control.
    """
    top_k = query.top_k or DEFAULT_TOP_K

    where, params = _build_jurisdiction_filter(query)
    sql = _hybrid_query_sql(where)
    ts_q = _to_tsquery(query.query_text)

    # Preparar parámetros SQL
    vec_literal = _vec_literal(query.query_embedding)
    params["query_vec"] = vec_literal
    params["ts_query"] = ts_q

    candidates: list[RetrievedChunk] = []

    with engine.connect() as conn:
        # Habilitar iterative_scan para evitar resultados insuficientes con HNSW
        # cuando el filtro de jurisdicción deja pocos vectores en el índice.
        conn.execute(text("SET LOCAL hnsw.iterative_scan = relaxed_order"))

        rows = conn.execute(text(sql), params).fetchall()

    for row in rows:
        effective_date = row.effective_date
        expiration_date = row.expiration_date

        # SQLAlchemy puede devolver date o string según el driver
        if isinstance(effective_date, str):
            from datetime import date as _date
            try:
                effective_date = _date.fromisoformat(effective_date)
            except ValueError:
                effective_date = None
        if isinstance(expiration_date, str):
            from datetime import date as _date
            try:
                expiration_date = _date.fromisoformat(expiration_date)
            except ValueError:
                expiration_date = None

        chunk = RetrievedChunk(
            chunk_id=str(row.id),
            citation_text=row.citation_text,
            rrf_score=float(row.rrf_score),
            rerank_score=None,
            final_score=float(row.rrf_score),   # se sobreescribe tras reranker o boost
            source_title=row.source_title or "",
            article_or_section=row.article_or_section or "",
            locator=row.locator or "",
            jurisdiction=row.jurisdiction or "federal",
            authority_level=int(row.authority_level),
            effective_date=effective_date,
            expiration_date=expiration_date,
            version=row.version or "1",
            status=row.status or "active",
            state=row.state or "",
            municipality=row.municipality or "",
            corpus_type=row.corpus_type or "regulation",
            hierarchy=dict(row.hierarchy) if row.hierarchy else {},
        )
        candidates.append(chunk)

    if not candidates:
        logger.info(
            "retrieve: sin candidatos para query=%r jurisdiccion=%s/%s/%s",
            query.query_text[:60],
            query.country,
            query.state,
            query.municipality,
        )
        return RetrievalResult(chunks=[], sufficient_evidence=False, potential_conflict=False)

    # Aplicar boost jerárquico (siempre, antes o después del reranker)
    candidates = _apply_authority_boost(candidates)

    if reranker is not None:
        try:
            candidates = _run_reranker(query.query_text, candidates, reranker, top_k)
        except Exception as exc:
            logger.warning("Reranker falló, usando solo RRF+boost: %s", exc)
            candidates = candidates[:top_k]
    else:
        candidates = candidates[:top_k]

    # Aplicar umbral de puntuación mínima
    approved = [c for c in candidates if c.final_score >= min_score]

    sufficient = len(approved) > 0
    conflict = _detect_conflict(approved) if approved else False

    return RetrievalResult(
        chunks=approved,
        sufficient_evidence=sufficient,
        potential_conflict=conflict,
    )
