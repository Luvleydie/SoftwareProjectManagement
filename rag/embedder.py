"""Compatibility entry points for the retired local embedding client.

Private documents are indexed only by the authenticated, consented cloud flow
in app.vector_search. Legacy callers fail before any network operation; they
are never silently redirected to an external provider.
"""
from __future__ import annotations

from typing import TYPE_CHECKING

from .config import LEGACY_EMBEDDING_NOTICE

if TYPE_CHECKING:
    import httpx


def check_model(client: httpx.Client) -> str:
    """Reject the legacy model check without contacting a local runtime."""
    raise RuntimeError(LEGACY_EMBEDDING_NOTICE)


def embed(client: httpx.Client, text: str) -> list[float]:
    """Reject legacy embedding without transmitting the supplied text."""
    raise RuntimeError(LEGACY_EMBEDDING_NOTICE)
