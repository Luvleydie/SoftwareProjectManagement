import sys
from pathlib import Path

import httpx
import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from rag.config import embedding_model, ollama_url
from rag.embedder import check_model, embed
from rag.nodes.embed import embed_node
from rag.parser import parse


def test_legacy_embedding_entry_points_reject_without_network(monkeypatch):
    monkeypatch.setenv("JURIDIA_AI_PROVIDER", "ollama")
    monkeypatch.setenv("JURIDIA_EMBED_MODEL", "all-minilm:latest")
    def handle(request):
        pytest.fail('Legacy embeddings must not contact any provider')
    with httpx.Client(transport=httpx.MockTransport(handle)) as client:
        for action in (lambda: check_model(client), lambda: embed(client, 'Documento privado'),
                       ollama_url, embedding_model):
            with pytest.raises(RuntimeError, match='Gemini u OpenAI'):
                action()


def test_embedding_node_rejects_old_flag_before_opening_network(monkeypatch):
    monkeypatch.setattr(httpx, 'Client', lambda **_kwargs: pytest.fail('No network client expected'))
    original = {'status': 'chunked', 'generate_embeddings': True,
                'chunks': [{'text': 'Documento privado'}], 'steps': []}
    result = embed_node(original)
    assert result['status'] == result['embedding_status'] == 'failed'
    assert result['error_code'] == 'LEGACY_EMBEDDING_DISABLED'
    assert result['embedded_count'] == 0
    assert 'embedding_model' not in result
    assert 'autoriza' in result['error_message']
    assert original['chunks'] == [{'text': 'Documento privado'}] and original['steps'] == []


def test_embedding_node_keeps_local_ingestion_available(monkeypatch):
    monkeypatch.setattr(httpx, 'Client', lambda **_kwargs: pytest.fail('No network client expected'))
    result = embed_node({'status': 'chunked', 'generate_embeddings': False,
                         'chunks': [{'text': 'Documento privado'}], 'steps': []})
    assert result['embedding_status'] == 'pending' and result['embedded_count'] == 0
    assert result['steps'][0]['status'] == 'skipped'
    assert 'error_code' not in result and 'status' not in result


def test_full_pipeline_does_not_persist_when_legacy_embedding_requested(monkeypatch):
    from rag import graph
    monkeypatch.setattr(graph, 'persist_node', lambda _state: pytest.fail('Failed embedding cannot be persisted'))
    result = graph.run_pipeline(b'Documento sintetico para comprobar la ingesta.', 'prueba.txt',
                                persist=True, generate_embeddings=True)
    assert result['status'] == 'failed'
    assert result['error_code'] == 'LEGACY_EMBEDDING_DISABLED'
    assert result['chunks'] and result['steps'][-1]['step'] == 'embed'


def test_parser_recognizes_bold_article_headings_and_keeps_preamble():
    units, warnings = parse(
        "Preambulo legal.\n\n"
        "# **TÍTULO PRIMERO Disposiciones generales**\n"
        "## **Capítulo Único**\n"
        "**ARTÍCULO 1.** Texto del primer artículo.\n"
        "# **TÍTULO SEGUNDO**\n"
        "Texto introductorio del segundo título.\n"
        "**ARTÍCULO 7 bis.-** Texto del artículo adicional."
    )

    assert [unit.locator for unit in units] == [
        "Preámbulo",
        "Art. 1",
        "Texto introductorio",
        "Art. 7 bis",
    ]
    assert units[1].hierarchy["titulo"] == "TÍTULO PRIMERO Disposiciones generales"
    assert units[1].hierarchy["capitulo"] == "Capítulo Único"
    assert units[1].citation_text == "Artículo 1. Texto del primer artículo."
    assert units[2].hierarchy["titulo"] == "TÍTULO SEGUNDO"
    assert units[2].citation_text == "Texto introductorio del segundo título."
    assert units[3].citation_text == "Artículo 7 bis. Texto del artículo adicional."
    assert warnings == []
