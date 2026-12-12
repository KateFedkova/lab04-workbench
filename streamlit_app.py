import time
from pathlib import Path

import pandas as pd
import streamlit as st

from workbench.service import build_service


MAX_TEAM_RUNS = 10

AGENT_LABELS = {
    "style_reviewer": "Агент аналізу стилю",
    "bug_hunter": "Агент пошуку помилок",
    "security_reviewer": "Агент аналізу безпеки",
    "retrieve_context": "Отримання контексту з бази знань",
}


st.set_page_config(
    page_title="AI Code Review Workspace",
    page_icon="🔎",
    layout="wide",
)


@st.cache_resource
def cached_service():
    return build_service()


def get_service():
    """Повертає сервісний шар застосунку."""

    if "service" in st.session_state:
        return st.session_state["service"]

    try:
        return cached_service()
    except Exception as error:
        st.error(f"Не вдалося ініціалізувати сервіс: {error}")
        st.stop()


service = get_service()

if "messages" not in st.session_state:
    st.session_state.messages = []

if "team_runs" not in st.session_state:
    st.session_state.team_runs = 0

if "last_review" not in st.session_state:
    st.session_state.last_review = None


def progress_callback(event):
    """Відображає інформацію про виконання агентів."""

    if not isinstance(event, dict):
        return

    author = event.get("author", "")
    node = event.get("node", author)

    label = AGENT_LABELS.get(
        node,
        AGENT_LABELS.get(author, node or "Обробка"),
    )

    if author or node:
        progress_text.text(f"Виконується: {label}")


def get_value(obj, key, default=None):
    """Безпечне отримання значення з об'єкта або словника."""

    if isinstance(obj, dict):
        return obj.get(key, default)

    return getattr(obj, key, default)


st.title("🔎 AI Code Review Workspace")

st.caption(
    "Інтелектуальний аналіз Python-коду за допомогою "
    "мультиагентної системи."
)

st.divider()

knowledge_tab, team_tab, history_tab = st.tabs(
    [
        "📚 База знань",
        "🤖 Команда агентів",
        "📊 Історія і метрики",
    ]
)


with knowledge_tab:
    st.header("Питання до бази знань")

    st.write(
        "Постав запитання щодо вимог, архітектури, "
        "технологічного стеку або правил розробки проєкту."
    )

    for message in st.session_state.messages:
        with st.chat_message(message["role"]):
            st.markdown(message["content"])

    question = st.chat_input(
        "Наприклад: які вимоги висуваються до безпеки проєкту?"
    )

    if question:
        st.session_state.messages.append(
            {
                "role": "user",
                "content": question,
            }
        )

        with st.chat_message("user"):
            st.markdown(question)

        with st.chat_message("assistant"):
            with st.spinner("Пошук інформації у базі знань..."):
                try:
                    answer = service.ask(question)

                    answer_text = get_value(
                        answer,
                        "text",
                        "Не вдалося отримати відповідь.",
                    )

                    st.markdown(answer_text)

                    st.session_state.messages.append(
                        {
                            "role": "assistant",
                            "content": answer_text,
                        }
                    )

                except Exception as error:
                    st.error(
                        f"Помилка під час отримання відповіді: {error}"
                    )


with team_tab:
    st.header("Аналіз Python-коду")

    st.write(
        "Завантаж Python-файл, щоб запустити аналіз трьома "
        "спеціалізованими агентами."
    )

    # Ліміт запусків у поточній сесії
    runs_used = st.session_state.team_runs
    runs_left = MAX_TEAM_RUNS - runs_used

    col1, col2 = st.columns(2)

    with col1:
        st.metric(
            "Використано запусків",
            f"{runs_used}/{MAX_TEAM_RUNS}",
        )

    with col2:
        st.metric(
            "Залишилося запусків",
            runs_left,
        )

    st.progress(runs_used / MAX_TEAM_RUNS)

    st.divider()

    uploaded_file = st.file_uploader(
        "Завантажити Python-файл",
        type=["py"],
        help="Підтримуються файли з розширенням .py",
    )

    review_request = st.text_area(
        "Додаткові побажання до аналізу",
        placeholder=(
            "Наприклад: зверни особливу увагу на обробку "
            "винятків та безпеку роботи з даними."
        ),
    )

    run_disabled = (
        uploaded_file is None
        or runs_left <= 0
    )

    if runs_left <= 0:
        st.warning(
            "Досягнуто ліміту запусків команди агентів "
            "для поточної сесії."
        )

    if st.button(
        "🚀 Запустити аналіз",
        disabled=run_disabled,
        type="primary",
    ):
        try:
            source_code = uploaded_file.getvalue().decode("utf-8")
            filename = Path(uploaded_file.name).name

            st.session_state.team_runs += 1

            progress_text = st.empty()
            progress_bar = st.progress(0)

            with st.spinner("Команда агентів аналізує код..."):
                progress_callback(
                    {
                        "author": "retrieve_context",
                        "node": "retrieve_context",
                    }
                )

                start_time = time.perf_counter()
                review = service.run_review(
                    source_code=source_code,
                    filename=filename,
                    request=review_request,
                    on_event=progress_callback,
                )
                elapsed_time = time.perf_counter() - start_time

            progress_bar.progress(100)
            progress_text.success("Аналіз завершено!")

            st.session_state.last_review = review

        except UnicodeDecodeError:
            st.error(
                "Не вдалося прочитати файл. "
                "Переконайся, що він збережений у кодуванні UTF-8."
            )

        except Exception as error:
            st.error(f"Помилка під час аналізу: {error}")


    review = st.session_state.last_review

    if review is not None:
        st.divider()
        st.subheader("Результат Code Review")

        st.write(f"**Файл:** {review.filename}")

        result = review.result
        
        col1, col2, col3 = st.columns(3)

        with col1:
            llm_calls = get_value(result, "llm_calls", 0)

            if isinstance(llm_calls, dict):
                llm_calls = sum(
                    v for v in llm_calls.values()
                    if isinstance(v, (int, float))
                )

            st.metric("Виклики моделей", llm_calls)

        with col2:
            total_tokens = get_value(result, "tokens", 0)

            st.metric("Використано токенів", total_tokens)

        with col3:
            duration = get_value(result, "seconds", 0)

            st.metric("Час виконання", f"{duration:.2f}")


        # Markdown-звіт
        st.subheader("Звіт аналізу")

        st.markdown(review.report)

        st.download_button(
            label="⬇️ Завантажити Markdown-звіт",
            data=review.report,
            file_name=f"{Path(review.filename).stem}_review.md",
            mime="text/markdown",
        )

        # SARIF
        st.download_button(
            label="⬇️ Завантажити SARIF 2.1.0",
            data=review.sarif,
            file_name=f"{Path(review.filename).stem}_review.sarif.json",
            mime="application/json",
        )

        # Результати окремих агентів
        st.subheader("Результати окремих агентів")

        agent_results = review.agent_results or {}

        for agent_name, agent_result in agent_results.items():
            label = AGENT_LABELS.get(
                agent_name,
                agent_name,
            )

            with st.expander(label):
                if isinstance(agent_result, dict):
                    st.json(agent_result)
                else:
                    st.write(agent_result)


        st.divider()
        st.subheader("Підтвердження результату")

        st.info(
            "Перед збереженням звіту в Obsidian необхідно "
            "перевірити його та підтвердити результат."
        )

        approved = st.checkbox(
            "Я перевірив/перевірила звіт і підтверджую його збереження."
        )

        reviewer = st.text_input(
            "Ім'я рецензента",
            placeholder="Наприклад: Developer",
        )

        if st.button(
            "💾 Зберегти підтверджений звіт в Obsidian",
            disabled=not approved or not reviewer.strip(),
        ):
            try:
                saved_path = service.save_review(
                    review,
                    reviewer=reviewer.strip(),
                    approved=True,
                )

                st.success(
                    f"Звіт передано на збереження: {saved_path}"
                )

            except Exception as error:
                st.error(
                    f"Не вдалося зберегти звіт: {error}"
                )

        st.divider()
        st.subheader("Оцініть результат аналізу")

        col1, col2 = st.columns(2)

        with col1:
            if st.button("👍 Корисний результат"):
                try:
                    service.rate(review.run_id, positive=True)
                    st.success("Дякуємо за оцінку!")
                except Exception as error:
                    st.error(str(error))

        with col2:
            if st.button("👎 Некорисний результат"):
                try:
                    service.rate(review.run_id, positive=False)
                    st.success("Дякуємо за відгук!")
                except Exception as error:
                    st.error(str(error))



with history_tab:
    st.header("Історія і метрики")

    st.write(
        "Перегляд попередніх запусків аналізу та "
        "загальних показників роботи системи."
    )

    try:
        metrics = service.get_metrics()
        history = service.get_history()

        # Підготовка даних історії
        history_rows = []

        for item in history:
            rating = item.get("rating")

            history_rows.append({
                "ID": item.get("id", ""),
                "Тип": item.get("kind", ""),
                "Дата": item.get("created", ""),
                "Вхідні дані": item.get("input", ""),
                "LLM calls": item.get("llm_calls") or 0,
                "Tokens": item.get("tokens") or 0,
                "Seconds": item.get("seconds") or 0,
                "Stop reason": item.get("stop_reason") or "—",
                "Rating": (
                    "👍" if rating == 1
                    else "👎" if rating == 0
                    else "—"
                ),
            })

        # Загальні показники
        st.subheader("Загальні показники")

        col1, col2, col3, col4 = st.columns(4)

        with col1:
            st.metric(
                "Запусків",
                metrics.get("total_runs", 0),
            )

        with col2:
            st.metric(
                "Сер. викликів LLM",
                metrics.get("avg_calls", 0),
            )

        with col3:
            st.metric(
                "Сер. час, с",
                metrics.get("avg_seconds", 0),
            )

        with col4:
            rated = [
                item.get("rating")
                for item in history
                if item.get("rating") is not None
            ]

            if rated:
                positive_share = (
                    sum(rated) / len(rated) * 100
                )
                rating_display = f"{positive_share:.1f}%"
            else:
                rating_display = "—"

            st.metric(
                "Позитивних оцінок",
                rating_display,
            )

        st.divider()

        # Таблиця історії
        st.subheader("Історія аналізів")

        if history_rows:
            dataframe = pd.DataFrame(history_rows)

            st.dataframe(
                dataframe,
                use_container_width=True,
                hide_index=True,
            )

            # Експорт повної історії
            csv_data = dataframe.to_csv(
                index=False
            ).encode("utf-8-sig")

            st.download_button(
                label="⬇️ Експортувати історію в CSV",
                data=csv_data,
                file_name="review_history.csv",
                mime="text/csv",
            )

        else:
            st.info("Історія запусків поки порожня.")

    except Exception as error:
        st.warning(
            "Не вдалося завантажити історію або метрики. "
            f"Деталі: {error}"
        )


with st.sidebar:
    st.title("⚙️ Workspace")

    st.write("**Система:** AI Code Review")
    st.write("**Етап SDLC:** Construction")

    st.divider()

    st.subheader("Ліміт запусків")

    st.write(
        f"{st.session_state.team_runs} / {MAX_TEAM_RUNS}"
    )

    st.progress(
        st.session_state.team_runs / MAX_TEAM_RUNS
    )

    st.caption(
        "Ліміт застосовується до запусків команди агентів "
        "у поточній Streamlit-сесії. Запитання до бази знань "
        "не витрачають ліміт."
    )
