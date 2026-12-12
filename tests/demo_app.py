"""Демонстраційний режим без API-ключа:
підмінні моделі та лексичні ембединги.

Запуск:
uv run streamlit run tests/demo_app.py
"""

import shutil
import tempfile
from pathlib import Path

import chromadb
import streamlit as st

from app.agent import build_workflow
from app.kb_assistant import build_kb_assistant
from google.adk.models import Gemini
from google.genai import types
from kb.embedder import HashEmbedder
from kb.indexer import index_vault
from kb.store import KnowledgeStore
from kb.tools import KnowledgeTools
from tests.fixtures import STYLE, BUGS, SECURITY
from tests.scripted import ScriptedLlm, ToolCallingLlm
from workbench.service import WorkbenchService
from workbench.storage import HistoryStore


ROOT = Path(__file__).resolve().parents[1]


@st.cache_resource
def demo_service() -> WorkbenchService:
    """Створює демонстраційний сервіс без звернень до Gemini API."""

    tmp = Path(tempfile.mkdtemp())

    vault = tmp / "vault"
    shutil.copytree(ROOT / "tests" / "vault", vault)

    store = KnowledgeStore(
        HashEmbedder(),
        "demo_kb",
        client=chromadb.PersistentClient(
            path=str(tmp / "chroma")
        ),
    )

    index_vault(vault, store)

    tools = KnowledgeTools(
        store,
        vault,
        top_k=3,
        max_distance=0.9,
    )

    team_model = ScriptedLlm(
        model="demo",
        script={
            "style reviewer": [STYLE],
            "bug hunter": [BUGS],
            "security reviewer": [SECURITY],
        },
    )

    kb_model = ToolCallingLlm(
        model="demo",
        calls=[
            (
                "search_knowledge",
                {"query": "архітектура проєкту"},
            )
        ],
        answer=(
            "Проєкт використовує мультиагентну архітектуру "
            "для перевірки Python-коду."
        ),
    )

    team_agent = build_workflow(
        team_model,
        kb_search=tools.search_knowledge,
    )

    kb_agent = build_kb_assistant(
        kb_model,
        tools,
    )

    history = HistoryStore(tmp / "history.db")

    return WorkbenchService(
        team_agent=team_agent,
        kb_agent=kb_agent,
        history=history,
        vault=vault,
    )


st.session_state["service"] = demo_service()

exec((ROOT / "streamlit_app.py").read_text(encoding="utf-8"))