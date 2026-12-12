"""Мультиагентна система аналізу Python-коду на графі ADK 2.x."""

import os
from collections.abc import Callable

from dotenv import load_dotenv
from google.adk import Context, Workflow
from google.adk.apps import App
from google.adk.models import Gemini
from google.adk.models.base_llm import BaseLlm
from google.adk.workflow import JoinNode
from google.genai import types

from .agents import build_agents
from .nodes import format_check, gate, intake, publish, reject

load_dotenv()

MODEL = os.getenv("GEMINI_MODEL", "gemini-3.8-flash")

KbSearch = Callable[[str], str]


def build_workflow(
    model: BaseLlm | str,
    kb_search: KbSearch | None = None,
) -> Workflow:
    """Створює граф мультиагентної системи аналізу Python-коду."""

    a = build_agents(model)

    reviews = JoinNode(name="reviews")

    def retrieve_context(ctx: Context, node_input):
        """Отримує релевантний контекст із бази знань."""

        request = ctx.state.get("request", "")

        print("=== RETRIEVE CONTEXT ===")
        print("Request:", repr(request))
        print("Request length:", len(request) if isinstance(request, str) else "NOT STRING")

        if not request or not isinstance(request, str) or not request.strip():
            ctx.state["kb_context"] = "NOT_FOUND: empty request"
            print("WARNING: Empty request")
            return node_input

        if kb_search:
            try:
                print("Calling kb_search...")
                result = kb_search(request)
                print("KB result:", repr(result)[:500])

                ctx.state["kb_context"] = result if result else "NOT_FOUND: empty KB result"

            except Exception as e:
                print("KB SEARCH ERROR:", repr(e))
                ctx.state["kb_context"] = f"KB_SEARCH_ERROR: {str(e)}"
        else:
            ctx.state["kb_context"] = "NOT_FOUND: no knowledge base"

        return node_input

    return Workflow(
        name="python_code_reviewer",
        max_concurrency=3,
        edges=[
            ("START", intake),
            (
                intake,
                {
                    "ok": retrieve_context,
                    "reject": reject,
                },
            ),
            (
                retrieve_context,
                (
                    a["style_reviewer"],
                    a["bug_hunter"],
                    a["security_reviewer"],
                ),
            ),
            (a["style_reviewer"], reviews),
            (a["bug_hunter"], reviews),
            (a["security_reviewer"], reviews),
            (reviews, format_check),
            (format_check, gate),
            (
                gate,
                {
                    "retry": (
                        a["style_reviewer"],
                        a["bug_hunter"],
                        a["security_reviewer"],
                    ),
                    "publish": publish,
                },
            ),
        ],
    )


root_agent = build_workflow(
    Gemini(
        model=MODEL,
        retry_options=types.HttpRetryOptions(attempts=3),
    )
)

app = App(
    root_agent=root_agent,
    name="app",
)
