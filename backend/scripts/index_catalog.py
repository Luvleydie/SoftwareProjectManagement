"""Index the six curated public Mexican summaries, never private documents.

Run from backend/: .venv/Scripts/python.exe scripts/index_catalog.py
Uses the configured cloud embedding key; unchanged summaries are reused.
"""
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.main import Base, engine
from app.vector_search import VectorError, index_catalog


if __name__ == '__main__':
    try:
        Base.metadata.create_all(engine)
        print(json.dumps(index_catalog(), ensure_ascii=True))
    except VectorError as error:
        print(str(error), file=sys.stderr)
        raise SystemExit(1)
    finally:
        engine.dispose()
