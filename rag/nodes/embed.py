"""Legacy embedding stage: local inference is retired.

Ingestion remains local. Cloud vectorization requires the application's
separate authenticated flow and explicit consent for the selected documents.
"""
import time

from ..config import LEGACY_EMBEDDING_NOTICE
from ..state import PipelineState


def embed_node(state: PipelineState) -> dict:
    """Skip ordinary ingestion; reject legacy vectorization without network IO."""
    if state.get('status') == 'failed':
        return {}

    start = time.monotonic()
    steps = list(state.get('steps', []))
    elapsed = round((time.monotonic() - start) * 1000)
    if not state.get('generate_embeddings', False):
        steps.append({
            'step': 'embed', 'status': 'skipped', 'duration_ms': elapsed,
            'detail': 'Ingesta local. La búsqueda semántica se prepara por separado con consentimiento.',
        })
        return {'embedding_status': 'pending', 'embedded_count': 0, 'steps': steps}

    steps.append({
        'step': 'embed', 'status': 'error', 'duration_ms': elapsed,
        'detail': LEGACY_EMBEDDING_NOTICE,
    })
    return {
        'status': 'failed', 'embedding_status': 'failed', 'embedded_count': 0,
        'error_code': 'LEGACY_EMBEDDING_DISABLED',
        'error_message': LEGACY_EMBEDDING_NOTICE, 'steps': steps,
    }
