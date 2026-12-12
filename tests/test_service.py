"""Тестування сервісного шару без мережі: підмінні моделі,
тестова база знань і тимчасова SQLite БД."""

import pytest

def test_review_uses_knowledge_base_context(service):
    """Перевіряє, що під час аналізу коду використовується контекст БЗ."""

    code = """
def login(username, password):
    query = "SELECT * FROM users WHERE username = '" + username + "'"
    return query
"""

    run = service.run_review(
        code,
        filename="auth.py",
    )

    assert run.filename == "auth.py"
    assert run.source_code == code

    kb_context = run.result.state.get("kb_context", "")
    assert kb_context
    assert kb_context.startswith(("<fragment", "NOT_FOUND"))

    assert "style_review" in run.result.state
    assert "bug_review" in run.result.state
    assert "security_review" in run.result.state

    assert run.report
    assert run.sarif


def test_ask_returns_knowledge_answer(service):
    """Перевіряє отримання відповіді від асистента бази знань."""

    answer = service.ask("Яка архітектура використовується в проєкті?")

    assert answer.run_id
    assert answer.text
    assert answer.result is not None

    history_record = service.history.get(answer.run_id)

    assert history_record is not None
    assert history_record["kind"] == "ask"
    assert history_record["output"] == answer.text


def test_save_review_creates_vault_note(service):
    """Перевіряє збереження звіту перевірки у Vault."""

    code = """
def calculate_total(price, quantity):
    return price * quantity
"""

    run = service.run_review(
        code,
        filename="calculator.py",
    )

    path = service.save_review(run, "розробник", approved=True)

    assert path.exists()
    assert path.parent.name == "Inbox"
    assert path.read_text(encoding="utf-8")

    history_record = service.history.get(run.run_id)

    assert history_record is not None
    assert history_record["saved_path"] is not None


def test_history_add_and_get(service):
    """Перевіряє додавання та отримання запису з журналу."""

    run_id = service.history.add(
        kind="code_review",
        input_text="Перевірка Python-коду",
        output="Звіт Code Review",
        llm_calls=3,
        tokens=500,
        seconds=2.5,
        stop_reason="approved",
    )

    record = service.history.get(run_id)

    assert record is not None
    assert record["kind"] == "team"
    assert record["input"] == "Перевірка Python-коду"
    assert record["output"] == "Звіт Code Review"
    assert record["stop_reason"] == "approved"


def test_history_list_runs(service):
    """Перевіряє отримання списку запусків."""

    service.history.add(
        kind="knowledge_question",
        input_text="Як працює система?",
        output="Система використовує ADK.",
        llm_calls=1,
        tokens=100,
        seconds=1.0,
    )

    records = service.history.list_runs(limit=10)

    assert len(records) >= 1
    assert any(
        record["input"] == "Як працює система?"
        for record in records
    )


def test_save_review_requires_reviewer(service):
    """Перевіряє обов'язковість зазначення рецензента."""

    run = service.run_review(
        "def calculate(a, b):\n    return a + b",
        filename="calculator.py",
    )

    with pytest.raises(ValueError):
        service.save_review(run, " ", approved=True)
