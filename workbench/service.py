"""Сервісний шар AI Code Review Workspace.

Сервіс координує інтерфейс Streamlit, ADK-агентів, експортери,
історію запусків та сховище Obsidian. Інтерфейс не повинен напряму
викликати ці компоненти.
"""

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .exporters import (
    save_to_vault,
    to_markdown_report,
    to_sarif,
    to_vault_note,
)
from .runner import OnEvent, RunResult, run_agent
from .storage import HistoryStore


@dataclass
class KnowledgeAnswer:
    """Результат відповіді асистента бази знань."""

    run_id: str
    text: str
    result: RunResult


@dataclass
class ReviewRun:
    """Результат одного запуску мультиагентного Code Review."""

    run_id: str
    filename: str
    source_code: str
    agent_results: dict[str, Any]
    report: str
    sarif: str
    result: RunResult


class WorkbenchService:
    """Надає методи для сценаріїв використання робочого місця."""

    def __init__(
        self,
        team_agent: Any,
        kb_agent: Any,
        history: HistoryStore,
        vault: Path | None = None,
    ) -> None:
        self.team_agent = team_agent
        self.kb_agent = kb_agent
        self.history = history
        self.vault = Path(vault) if vault else None
        self._reviews: dict[str, ReviewRun] = {}

    def ask(
        self,
        question: str,
        on_event: OnEvent | None = None,
    ) -> KnowledgeAnswer:
        """Сценарій: поставити запитання до бази знань."""

        if not question.strip():
            raise ValueError("Питання не може бути порожнім.")

        result = run_agent(self.kb_agent, question, on_event)

        run_id = self.history.add(
            "knowledge_question",
            question,
            result.final_text,
            sum(result.llm_calls.values()),
            result.tokens,
            result.seconds,
            details={"tool_outputs": result.tool_outputs},
        )

        return KnowledgeAnswer(
            run_id=run_id,
            text=result.final_text,
            result=result,
        )

    def run_review(
        self,
        source_code: str,
        filename: str = "uploaded_code.py",
        request: str = "",
        on_event: OnEvent | None = None,
    ) -> ReviewRun:
        """Сценарій: перевірити Python-код трьома агентами."""

        if not source_code.strip():
            raise ValueError("Немає Python-коду для перевірки.")

        prompt = (
            "Виконай Code Review наданого Python-файлу. "
            "Використай контекст бази знань проєкту, якщо він доступний. "
            "Окремо проаналізуй стиль і читабельність, логічні та runtime "
            "помилки, а також безпеку. Не вигадуй проблем, яких немає в коді. "
            "Для кожного знайденого зауваження вкажи опис, рівень важливості, "
            "рекомендацію та номер рядка, якщо його можна визначити.\n\n"
            f"Файл: {filename}\n"
        )

        if request.strip():
            prompt += f"Додатковий запит розробника: {request.strip()}\n"

        prompt += f"\nКод для перевірки:\n```python\n{source_code}\n```"

        result = run_agent(self.team_agent, prompt, on_event)
        state = result.state or {}
        print("\n========== DEBUG AGENT STATE ==========")
        print(json.dumps(state, ensure_ascii=False, indent=2, default=str))
        print("=======================================\n")

        agent_results = {
            "style_review": state.get("style_review", {}),
            "bug_review": state.get("bug_review", {}),
            "security_review": state.get("security_review", {}),
        }

        # Якщо workflow формує власний підсумковий звіт, передаємо його
        # експортеру як додаткові дані, не втрачаючи результатів агентів.
        if state.get("report"):
            agent_results["team_report"] = state["report"]

        report = to_markdown_report(agent_results, filename)
        if not report.strip():
            report = result.final_text or "Агенти не повернули текстового звіту."

        sarif_data = to_sarif(agent_results, filename)
        sarif_text = (
            sarif_data
            if isinstance(sarif_data, str)
            else json.dumps(sarif_data, ensure_ascii=False, indent=2)
        )

        run_id = self.history.add(
            "code_review",
            prompt,
            report,
            sum(result.llm_calls.values()),
            result.tokens,
            result.seconds,
            state.get("stop_reason", ""),
            details={
                "filename": filename,
                "agent_results": agent_results,
                "llm_calls": result.llm_calls,
            },
        )

        review = ReviewRun(
            run_id=run_id,
            filename=filename,
            source_code=source_code,
            agent_results=agent_results,
            report=report,
            sarif=sarif_text,
            result=result,
        )
        self._reviews[run_id] = review
        return review

    def get_report(self, run: ReviewRun) -> str:
        """Сценарій: отримати Markdown-звіт Code Review."""

        return run.report

    def export_sarif(self, run: ReviewRun) -> str:
        """Сценарій: експортувати результати перевірки у SARIF 2.1.0."""

        return run.sarif

    def save_review(
        self,
        run: ReviewRun,
        reviewer: str,
        approved: bool = False,
    ) -> Path:
        """Сценарій: зберегти схвалений звіт у Inbox сховища Obsidian."""

        if not approved:
            raise ValueError("Перед збереженням потрібно підтвердити звіт.")
        if self.vault is None:
            raise RuntimeError("Шлях до Obsidian Vault не налаштовано.")
        if not reviewer.strip():
            raise ValueError("Необхідно вказати ім'я користувача, який схвалив звіт.")

        note = to_vault_note(
            run.report,
            run.filename,
            run.run_id,
            reviewer.strip(),
        )
        path = save_to_vault(
            self.vault,
            note,
            f"Code Review - {Path(run.filename).stem}",
            folder="Inbox",
        )
        self.history.mark_saved(run.run_id, str(path))
        return path

    def rate(self, run_id: str, positive: bool) -> None:
        """Сценарій: оцінити корисність результату Code Review."""

        self.history.rate(run_id, int(positive))

    def get_history(self, limit: int = 50) -> list[dict]:
        """Сценарій: переглянути історію запусків."""

        if limit < 1:
            raise ValueError("limit має бути додатним числом.")

        # HistoryStore має надати list_runs(limit=...) для читання історії.
        if not hasattr(self.history, "list_runs"):
            raise NotImplementedError(
                "Додай метод list_runs(limit=...) до workbench/storage.py."
            )
        return self.history.list_runs(limit=limit)

    def get_metrics(self) -> dict:
        """Сценарій: переглянути метрики роботи системи."""

        # HistoryStore має надати get_metrics() для агрегованих показників.
        if not hasattr(self.history, "get_metrics"):
            raise NotImplementedError(
                "Додай метод get_metrics() до workbench/storage.py."
            )
        return self.history.get_metrics()


def build_service() -> WorkbenchService:
    """Створює сервіс та його залежності з конфігурації проєкту."""

    from app.agent import MODEL, build_workflow
    from app.kb_assistant import build_kb_assistant
    from google.adk.models import Gemini
    from google.genai import types
    from kb.tools import build_tools

    tools = build_tools()

    model = Gemini(
        model=MODEL,
        retry_options=types.HttpRetryOptions(attempts=3),
    )

    team_agent = build_workflow(
        model,
        kb_search=tools.search_knowledge,
    )

    kb_agent = build_kb_assistant(model, tools)

    history = HistoryStore(
        os.getenv("WORKBENCH_DB", "workbench.db")
    )

    vault_path = getattr(tools, "vault", None)

    return WorkbenchService(
        team_agent=team_agent,
        kb_agent=kb_agent,
        history=history,
        vault=vault_path,
    )
