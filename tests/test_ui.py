"""Тести інтерфейсу Streamlit без браузера."""

from pathlib import Path

from streamlit.testing.v1 import AppTest


APP_PATH = Path(__file__).resolve().parents[1] / "streamlit_app.py"


def start(service) -> AppTest:
    """Запускає інтерфейс із тестовим сервісом замість реальних моделей."""

    at = AppTest.from_file(str(APP_PATH), default_timeout=60)
    at.session_state["service"] = service
    return at.run()


def test_three_tabs_and_no_errors(service):
    """Перевіряє наявність трьох основних вкладок."""

    at = start(service)

    assert not at.exception

    assert [tab.label for tab in at.tabs] == [
        "📚 База знань",
        "🤖 Команда агентів",
        "📊 Історія і метрики",
    ]


def test_knowledge_base_tab_is_available(service):
    """Перевіряє відображення інтерфейсу запитань до бази знань."""

    at = start(service)

    assert not at.exception

    assert len(at.chat_input) > 0 or len(at.text_input) > 0


def test_team_review_interface(service):
    """Перевіряє доступність інтерфейсу перевірки Python-коду."""

    at = start(service)

    assert not at.exception

    assert len(at.file_uploader) > 0

    assert any(
        "запустити" in button.label.lower()
        for button in at.button
    )


def test_history_and_metrics_tab(service):
    """Перевіряє відображення історії та метрик."""

    at = start(service)

    assert not at.exception

    assert any(
        "Історія" in element.value
        for element in at.markdown
        if hasattr(element, "value")
    ) or any(
        "Історія" in element.label
        for element in at.tabs
    )
