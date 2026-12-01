"""Tests never use the developer's database or real OpenAI credential."""
import os
import tempfile
import sys
from pathlib import Path
from uuid import uuid4

import pytest

# Allow the same test command from the repository root and from backend/.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

os.environ['JURIDIA_DATABASE_URL'] = f'sqlite:///{tempfile.gettempdir().replace(chr(92), "/")}/juridia-suite-{uuid4()}.db'
os.environ['JURIDIA_AI_PROVIDER'] = 'gemini'
os.environ['OPENAI_API_KEY'] = ''
os.environ['GEMINI_API_KEY'] = ''
os.environ['JURIDIA_ALLOWED_ORIGINS'] = 'http://testserver,http://127.0.0.1:5173'


@pytest.fixture(autouse=True)
def isolated_ai_configuration(monkeypatch):
    monkeypatch.setenv('JURIDIA_AI_PROVIDER', 'gemini')
    monkeypatch.setenv('OPENAI_API_KEY', '')
    monkeypatch.setenv('GEMINI_API_KEY', '')
