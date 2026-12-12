"""Перетворення результатів Code Review на артефакти життєвого циклу ПЗ."""

import json
import re
from datetime import date
from pathlib import Path



def to_markdown_report(
    results: dict,
    filename: str = "unknown.py",
) -> str:
    """Формує Markdown-звіт за результатами роботи агентів."""

    sections = [
        "# Звіт Code Review",
        "",
        f"**Файл:** {filename}",
        f"**Дата перевірки:** {date.today().isoformat()}",
        "",
    ]

    agents = [
        ("style_review", "1. Аналіз стилю та читабельності"),
        ("bug_review", "2. Аналіз логічних помилок"),
        ("security_review", "3. Аналіз безпеки"),
    ]

    for key, title in agents:
        review = results.get(key, {})

        if not isinstance(review, dict):
            review = {}

        sections.extend([f"## {title}", ""])

        # Збираємо всі можливі категорії зауважень.
        issues = []

        for field in (
            "style_issues",
            "naming_issues",
            "bugs",
            "issues",
            "findings",
            "vulnerabilities",
        ):
            value = review.get(field, [])

            # if isinstance(value, list):
            #     for issue in value:
            #         issues.append((field, issue))
            if isinstance(value, list):
                issues.extend((field, issue) for issue in value)

        if not issues:
            sections.extend(["Проблем не виявлено.", ""])
        else:
            for index, (category, issue) in enumerate(issues, 1):
                if not isinstance(issue, dict):
                    issue = {"description": str(issue)}

                category_names = {
                    "style_issues": "Стиль коду",
                    "naming_issues": "Іменування",
                    "issues": "Загальні зауваження",
                    "findings": "Виявлені проблеми",
                    "vulnerabilities": "Вразливості",
                }

                sections.extend([
                    f"### Проблема {index}",
                    f"- **Категорія:** {category_names.get(category, category)}",
                    f"- **Опис:** {issue.get('description', 'Не вказано')}",
                    f"- **Важливість:** {issue.get('severity', review.get('severity', 'Не визначено'))}",
                    f"- **Рекомендація:** {issue.get('recommendation', 'Не вказано')}",
                    f"- **Рядок:** {issue.get('line', 'Не визначено')}",
                    "",
                ])

        # Додаткова оцінка читабельності.
        if "readability_score" in review:
            sections.extend([
                f"**Оцінка читабельності:** {review['readability_score']}/10",
                "",
            ])

        # Загальні рекомендації агента.
        recommendations = review.get("recommendations", [])

        if recommendations:
            sections.extend([
                "### Загальні рекомендації",
                "",
            ])

            for recommendation in recommendations:
                sections.append(f"- {recommendation}")

            sections.append("")

        # Додаткова інформація про перевірені компоненти.
        components = review.get("affected_components", [])

        if components:
            sections.extend([
                "### Компоненти, що потребують уваги",
                "",
            ])

            for component in components:
                sections.append(f"- {component}")

            sections.append("")

    return "\n".join(sections)



def to_sarif(results: dict, filename: str = "unknown.py") -> str:
    """Перетворює результати агентів у формат SARIF 2.1.0."""

    rules = {}
    sarif_results = []

    agents = [
        ("style_review", "style_reviewer"),
        ("bug_review", "bug_hunter"),
        ("security_review", "security_reviewer"),
    ]

    severity_map = {
        "critical": "error",
        "high": "error",
        "medium": "warning",
        "low": "note",
    }

    for key, agent_name in agents:
        review = results.get(key, {})

        if not isinstance(review, dict):
            continue

        issues = []

        for field in (
            "style_issues",
            "naming_issues",
            "bugs",
            "issues",
            "findings",
            "vulnerabilities",
        ):
            value = review.get(field, [])

            if isinstance(value, list):
                issues.extend(value)

        for index, issue in enumerate(issues, 1):
            if not isinstance(issue, dict):
                issue = {"description": str(issue)}

            rule_id = f"{agent_name}_{index}"
            description = issue.get("description", "Issue detected")
            severity = str(issue.get("severity", review.get("severity", "medium"))).lower()

            rules[rule_id] = {
                "id": rule_id,
                "shortDescription": {
                    "text": description[:200]
                },
            }

            result = {
                "ruleId": rule_id,
                "level": severity_map.get(severity, "warning"),
                "message": {
                    "text": description
                },
            }

            line = issue.get("line")

            if isinstance(line, int) and line > 0:
                result["locations"] = [{
                    "physicalLocation": {
                        "artifactLocation": {
                            "uri": filename
                        },
                        "region": {
                            "startLine": line
                        },
                    }
                }]

            sarif_results.append(result)

    sarif = {
        "$schema": (
            "https://json.schemastore.org/"
            "sarif-2.1.0.json"
        ),
        "version": "2.1.0",
        "runs": [{
            "tool": {
                "driver": {
                    "name": "AI Code Review Workspace",
                    "rules": list(rules.values()),
                }
            },
            "results": sarif_results,
        }],
    }

    return json.dumps(sarif, ensure_ascii=False, indent=2)


def save_report(content: str, path: str) -> None:
    """Зберігає Markdown-звіт або SARIF-файл."""
    with open(path, "w", encoding="utf-8") as file:
        file.write(content)


def to_vault_note(
    report: str,
    filename: str,
    run_id: str,
    reviewer: str,
) -> str:
    """Формує нотатку зі схваленим звітом Code Review."""

    return (
        "---\n"
        "tags: [code-review, generated, approved]\n"
        f'source: "workbench run {run_id}"\n'
        f'reviewed_file: "{filename}"\n'
        f'approved_by: "{reviewer}"\n'
        f"updated: {date.today().isoformat()}\n"
        "---\n\n"
        f"{report}\n"
    )


def slugify(title: str) -> str:
    """Створює безпечну назву файла."""

    cleaned = re.sub(
        r"[^\w\s-]",
        "",
        title,
        flags=re.UNICODE,
    ).strip()

    return re.sub(r"\s+", " ", cleaned)[:80] or "code-review"


def save_to_vault(
    vault: Path,
    note_text: str,
    title: str,
    folder: str = "Inbox",
) -> Path:
    """Зберігає погоджений звіт в Inbox без перезапису."""

    vault = vault.resolve()
    target_dir = (vault / folder).resolve()

    if not target_dir.is_relative_to(vault):
        raise ValueError("Folder outside the vault")

    target_dir.mkdir(parents=True, exist_ok=True)

    base = slugify(title)
    path = target_dir / f"{base}.md"
    number = 2

    while path.exists():
        path = target_dir / f"{base} ({number}).md"
        number += 1

    path.write_text(note_text, encoding="utf-8")

    return path
