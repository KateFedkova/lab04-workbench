"""Детерміновані вузли графа: перевірка результатів агентів і маршрутизація."""

from google.adk import Context, Event


MAX_ITERATIONS = 3
MAX_CODE_CHARS = 50_000


def as_text(node_input) -> str:
    """Перетворює вхідне повідомлення ADK на рядок."""
    if hasattr(node_input, "parts"):
        return "".join(
            part.text or ""
            for part in node_input.parts or []
        )
    return str(node_input or "")


def intake(ctx: Context, node_input) -> Event:
    """Перевіряє вхідний Python-код і готує стан сесії."""
    code = as_text(node_input).strip()

    ctx.state["iterations"] = 0
    ctx.state["feedback"] = ""
    ctx.state["format_issues"] = []

    if not code:
        return Event(
            route="reject",
            output="Не передано Python-код для аналізу."
        )

    if len(code) > MAX_CODE_CHARS:
        return Event(
            route="reject",
            output=f"Код перевищує ліміт у {MAX_CODE_CHARS} символів."
        )

    ctx.state["code_input"] = code

    return Event(route="ok", output=code)


def get_dict(value) -> dict:
    """Перетворює результат агента на словник."""
    if hasattr(value, "model_dump"):
        return value.model_dump()

    if isinstance(value, dict):
        return value

    return {}


def validate_issue(issue: dict, required_fields: tuple) -> bool:
    """Перевіряє наявність обов'язкових полів у знайденій проблемі."""
    if not isinstance(issue, dict):
        return False

    for field in required_fields:
        if not str(issue.get(field, "")).strip():
            return False

    line = issue.get("line")
    if line is not None and (not isinstance(line, int) or line < 1):
        return False

    return True


def format_check(ctx: Context, node_input) -> Event:
    """Перевіряє структуру та обов'язкові поля результатів агентів."""

    style = get_dict(ctx.state.get("style_review"))
    bugs = get_dict(ctx.state.get("bug_review"))
    security = get_dict(ctx.state.get("security_review"))

    issues = []

    for field in ("style_issues", "naming_issues", "recommendations"):
        if not isinstance(style.get(field), list):
            issues.append(f"Style Reviewer: поле {field} має бути списком.")

    score = style.get("readability_score")
    if not isinstance(score, int) or not 1 <= score <= 5:
        issues.append(
            "Style Reviewer: readability_score має бути цілим числом від 1 до 5."
        )

    for field in ("style_issues", "naming_issues"):
        for index, issue in enumerate(style.get(field, []), 1):
            if not validate_issue(
                issue,
                ("file", "description", "recommendation")
            ):
                issues.append(
                    f"Style Reviewer: некоректний формат елемента {index} у {field}."
                )

    for field in ("bugs", "affected_functions", "recommendations"):
        if not isinstance(bugs.get(field), list):
            issues.append(f"Bug Hunter: поле {field} має бути списком.")

    if bugs.get("severity") not in ("LOW", "MEDIUM", "HIGH", "CRITICAL"):
        issues.append("Bug Hunter: некоректне значення severity.")

    for index, bug in enumerate(bugs.get("bugs", []), 1):
        if not validate_issue(
            bug,
            ("file", "description", "recommendation")
        ):
            issues.append(
                f"Bug Hunter: некоректний формат помилки {index}."
            )

    for field in ("vulnerabilities", "affected_components", "recommendations"):
        if not isinstance(security.get(field), list):
            issues.append(f"Security Reviewer: поле {field} має бути списком.")

    for index, vulnerability in enumerate(
        security.get("vulnerabilities", []), 1
    ):
        if not validate_issue(
            vulnerability,
            ("file", "category", "description", "severity", "recommendation")
        ):
            issues.append(
                f"Security Reviewer: некоректний формат вразливості {index}."
            )

        elif vulnerability.get("severity") not in (
            "LOW", "MEDIUM", "HIGH", "CRITICAL"
        ):
            issues.append(
                f"Security Reviewer: некоректний рівень критичності у вразливості {index}."
            )

    ctx.state["format_issues"] = issues

    return Event(output=issues)


def gate(ctx: Context, node_input) -> Event:
    """Приймає рішення про повторний аналіз або формування звіту."""

    ctx.state["iterations"] = ctx.state.get("iterations", 0) + 1

    issues = ctx.state.get("format_issues", [])

    if not issues:
        ctx.state["stop_reason"] = "valid_results"
        return Event(route="publish", output=node_input)

    if ctx.state["iterations"] >= MAX_ITERATIONS:
        ctx.state["stop_reason"] = "max_iterations"
        return Event(route="publish", output=node_input)

    ctx.state["feedback"] = (
        "Виправ проблеми зі структурою попереднього результату:\n"
        + "\n".join(f"- {issue}" for issue in issues)
    )

    return Event(route="retry", output=issues)



def render_report(state: dict) -> str:
    """Формує підсумковий звіт з результатів трьох агентів."""

    style = get_dict(state.get("style_review"))
    bugs = get_dict(state.get("bug_review"))
    security = get_dict(state.get("security_review"))

    lines = [
        "# Звіт з аналізу Python-коду",
        "",
        "## 1. Аналіз стилю та читабельності",
        "",
        f"Оцінка читабельності: {style.get('readability_score', 'Не визначено')}/5",
        "",
        "### Порушення стилю",
    ]

    style_issues = style.get("style_issues", [])
    if style_issues:
        for issue in style_issues:
            lines.append(
                f"- {issue.get('file')}: {issue.get('description')}"
            )
    else:
        lines.append("Нічого не знайдено.")

    lines += ["", "### Проблеми з іменуванням"]

    naming_issues = style.get("naming_issues", [])
    if naming_issues:
        for issue in naming_issues:
            lines.append(
                f"- {issue.get('file')}: {issue.get('description')}"
            )
    else:
        lines.append("Нічого не знайдено.")

    lines += [
        "",
        "## 2. Аналіз програмних помилок",
        "",
        f"Загальна критичність: {bugs.get('severity', 'Не визначено')}",
    ]

    bug_list = bugs.get("bugs", [])
    if bug_list:
        for bug in bug_list:
            lines.append(
                f"- {bug.get('file')}: {bug.get('description')}. "
                f"Рекомендація: {bug.get('recommendation')}"
            )
    else:
        lines.append("Нічого не знайдено.")

    lines += [
        "",
        "## 3. Аналіз безпеки",
    ]

    vulnerabilities = security.get("vulnerabilities", [])
    if vulnerabilities:
        for vulnerability in vulnerabilities:
            lines.append(
                f"- {vulnerability.get('file')}: "
                f"{vulnerability.get('description')} "
                f"(критичність: {vulnerability.get('severity')}). "
                f"Рекомендація: {vulnerability.get('recommendation')}"
            )
    else:
        lines.append("Нічого не знайдено.")

    lines += [
        "",
        "## 4. Інформація про виконання",
        "",
        f"Кількість ітерацій: {state.get('iterations', 0)}",
        f"Причина завершення: {state.get('stop_reason', 'Не визначено')}",
    ]

    if state.get("format_issues"):
        lines += [
            "",
            "### Зауваження щодо формату результатів",
            *[f"- {issue}" for issue in state["format_issues"]],
        ]

    return "\n".join(lines)



def publish(ctx: Context, node_input) -> Event:
    """Формує та повертає підсумковий звіт."""
    report = render_report(ctx.state.to_dict())

    ctx.state["report"] = report

    return Event(message=report, output=report)


def reject(ctx: Context, node_input) -> Event:
    """Відхиляє некоректні вхідні дані."""
    return Event(
        message=f"Запит відхилено: {node_input}",
        output=None
    )
