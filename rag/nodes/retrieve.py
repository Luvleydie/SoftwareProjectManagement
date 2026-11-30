"""Nodo de Retrieval — Paso 2 del pipeline RAG.

Nodo LangGraph que ejecuta la recuperación híbrida sobre PostgreSQL
(pgvector + FTS) sin intervención del LLM generativo.

Lee del estado
--------------
    query_text          Texto de la consulta o cláusula contractual.
    query_embedding     Vector embedding de la consulta (list[float]).
    country             País del evento (default: 'México').
    state               Estado/entidad federativa del evento.
    municipality        Municipio exacto del evento.
    event_date          Fecha del evento ISO-8601 para filtrar vigencia.
    corpus_type         'regulation' | 'case_contract' | '' (ambos).
    case_id             ID del caso (obligatorio cuando corpus_type='case_contract').
    top_k               Número máximo de fragmentos a devolver (default: 5).
    min_rerank_score    Umbral mínimo de puntuación final (default: 0.0).

Escribe al estado
-----------------
    retrieved_chunks    list[dict] — fragmentos con texto, scores y metadatos.
    sufficient_evidence bool — False si no hay respaldo suficiente.
    potential_conflict  bool — True si hay disposiciones activas contradictorias.
    retrieval_top_k     int — top_k usado efectivamente.
    retrieval_corpus_type str — corpus consultado.
    steps               Paso añadido al historial de ejecución.
    status / error_*    Si falla, marca estado fallido.

Este nodo **no** falla el grafo por resultados vacíos: cuando no hay
evidencia suficiente, devuelve ``sufficient_evidence=False`` y deja al
grafo decidir si abstenerse o continuar.
"""
from __future__ import annotations

import time
from dataclasses import asdict
from datetime import date
from typing import Any

from ..state import RetrievalQuery, RetrievedChunk, RetrievalResult


def retrieve_node(state: dict) -> dict:
    """Nodo de recuperación híbrida.

    Compatible con PipelineState y RetrievalState (TypedDict flexible).
    """
    start = time.monotonic()
    steps = list(state.get("steps", []))

    if state.get("status") == "failed":
        return {}

    # ── Validar inputs obligatorios ───────────────────────────────────────
    query_text: str = state.get("query_text", "").strip()
    query_embedding: list[float] = state.get("query_embedding", [])

    def _fail(msg: str, code: str) -> dict:
        elapsed = round((time.monotonic() - start) * 1000)
        steps.append({"step": "retrieve", "status": "error", "duration_ms": elapsed, "detail": msg})
        return {
            "status": "failed",
            "error_code": code,
            "error_message": msg,
            "sufficient_evidence": False,
            "potential_conflict": False,
            "retrieved_chunks": [],
            "steps": steps,
        }

    if not query_text:
        return _fail("query_text es obligatorio y no puede estar vacío.", "RETRIEVE_NO_QUERY")

    if not query_embedding:
        return _fail(
            "query_embedding es obligatorio. Genera el embedding antes de llamar al nodo retrieve.",
            "RETRIEVE_NO_EMBEDDING",
        )

    # ── Parsear fecha del evento ──────────────────────────────────────────
    event_date: date | None = None
    raw_date: str = state.get("event_date", "")
    if raw_date:
        try:
            event_date = date.fromisoformat(raw_date)
        except (ValueError, TypeError):
            # Fecha inválida: continuar sin filtro temporal y registrar advertencia
            steps.append({
                "step": "retrieve",
                "status": "warning",
                "duration_ms": 0,
                "detail": f"event_date inválido '{raw_date}', se omite filtro temporal.",
            })

    # ── Construir query ───────────────────────────────────────────────────
    top_k: int = int(state.get("top_k", 5))
    min_score: float = float(state.get("min_rerank_score", 0.0))
    corpus_type: str = state.get("corpus_type", "")
    case_id: str | None = state.get("case_id")

    query = RetrievalQuery(
        query_text=query_text,
        query_embedding=query_embedding,
        country=state.get("country", "México"),
        state=state.get("state", ""),
        municipality=state.get("municipality", ""),
        event_date=event_date,
        corpus_type=corpus_type,
        case_id=case_id,
        top_k=top_k,
    )

    # ── Conectar a PostgreSQL ─────────────────────────────────────────────
    try:
        from ..config import database_url
        from sqlalchemy import create_engine
        engine = create_engine(database_url(), pool_pre_ping=True)
    except Exception as exc:
        return _fail(f"No se pudo crear el engine de BD: {exc}", "RETRIEVE_DB_ENGINE_ERROR")

    # ── Ejecutar retrieval ────────────────────────────────────────────────
    try:
        from ..retrieval import retrieve
        result: RetrievalResult = retrieve(query, engine, min_score=min_score)
    except Exception as exc:
        return _fail(f"Error en recuperación híbrida: {exc}", "RETRIEVE_QUERY_ERROR")

    # ── Serializar chunks a dicts ─────────────────────────────────────────
    serialized: list[dict] = []
    for chunk in result.chunks:
        d = {
            "chunk_id": chunk.chunk_id,
            "citation_text": chunk.citation_text,
            "rrf_score": chunk.rrf_score,
            "rerank_score": chunk.rerank_score,
            "final_score": chunk.final_score,
            "source_title": chunk.source_title,
            "article_or_section": chunk.article_or_section,
            "locator": chunk.locator,
            "jurisdiction": chunk.jurisdiction,
            "authority_level": chunk.authority_level,
            "effective_date": chunk.effective_date.isoformat() if chunk.effective_date else None,
            "expiration_date": chunk.expiration_date.isoformat() if chunk.expiration_date else None,
            "version": chunk.version,
            "status": chunk.status,
            "state": chunk.state,
            "municipality": chunk.municipality,
            "corpus_type": chunk.corpus_type,
            "hierarchy": chunk.hierarchy,
        }
        serialized.append(d)

    # ── Registrar paso ────────────────────────────────────────────────────
    elapsed = round((time.monotonic() - start) * 1000)
    detail_parts = [
        f"{len(serialized)}/{top_k} fragmentos recuperados",
        f"corpus={corpus_type or 'todos'}",
    ]
    if result.potential_conflict:
        detail_parts.append("⚠ conflicto normativo detectado")
    if not result.sufficient_evidence:
        detail_parts.append("sin evidencia suficiente")

    steps.append({
        "step": "retrieve",
        "status": "ok",
        "duration_ms": elapsed,
        "detail": " | ".join(detail_parts),
    })

    return {
        "retrieved_chunks": serialized,
        "sufficient_evidence": result.sufficient_evidence,
        "potential_conflict": result.potential_conflict,
        "retrieval_top_k": top_k,
        "retrieval_corpus_type": corpus_type or "all",
        "steps": steps,
    }
