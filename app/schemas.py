"""Контракти даних між агентами аналізу Python-коду."""

from typing import Literal
from pydantic import BaseModel, Field


class CodeIssue(BaseModel):
    """Загальний опис проблеми у програмному коді."""

    file: str = Field(description="Назва файлу, у якому виявлено проблему")
    line: int | None = Field(default=None, description="Номер рядка, у якому виявлено проблему")
    description: str = Field(description="Опис виявленої проблеми")
    recommendation: str = Field(description="Рекомендація щодо виправлення проблеми")


class StyleReview(BaseModel):
    """Результат перевірки стилю та читабельності коду."""

    style_issues: list[CodeIssue] = Field(description="Порушення стилю оформлення Python-коду")
    naming_issues: list[CodeIssue] = Field(description="Проблеми з іменуванням змінних, функцій і класів")
    readability_score: int = Field(ge=1, le=5, description="Оцінка читабельності коду від 1 до 5")
    recommendations: list[str] = Field(description="Загальні рекомендації щодо покращення стилю коду")


class BugReview(BaseModel):
    """Результат пошуку помилок у програмному коді."""

    bugs: list[CodeIssue] = Field(description="Виявлені логічні та програмні помилки")
    severity: Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"] = Field(description="Загальний рівень критичності знайдених помилок")
    affected_functions: list[str] = Field(description="Назви функцій або методів, у яких знайдено помилки")
    recommendations: list[str] = Field(description="Рекомендації щодо виправлення помилок")


class SecurityIssue(BaseModel):
    """Опис виявленої вразливості безпеки."""

    file: str = Field(description="Назва файлу, у якому виявлено вразливість")
    line: int | None = Field(default=None, description="Номер рядка, у якому виявлено вразливість")
    category: str = Field(description="Категорія вразливості безпеки")
    description: str = Field(description="Опис потенційної загрози")
    severity: Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"] = Field(description="Рівень критичності вразливості")
    recommendation: str = Field(description="Рекомендація щодо усунення вразливості")


class SecurityReview(BaseModel):
    """Результат аналізу безпеки програмного коду."""

    vulnerabilities: list[SecurityIssue] = Field(description="Перелік виявлених вразливостей")
    affected_components: list[str] = Field(description="Компоненти системи, яких стосуються вразливості")
    recommendations: list[str] = Field(description="Загальні рекомендації щодо підвищення безпеки")
