"""Класи предметної області системи обліку інструментів майстерні.

Модуль містить:
* власні винятки застосунку;
* функції перевірки (валідації) вхідних даних;
* перелічення статусів та допустимі переходи між ними;
* класи Category, Tool, Employee, ToolIssue.
"""
from __future__ import annotations

import re
from datetime import date
from enum import Enum
from typing import Optional

# ---------------------------------------------------------------- винятки


class AppError(Exception):
    """Базовий виняток застосунку (повідомлення зрозуміле користувачу)."""


class ValidationError(AppError):
    """Некоректні вхідні дані."""


class BusinessRuleError(AppError):
    """Операція порушує бізнес-правила."""


class NotFoundError(AppError):
    """Запис не знайдено."""


class DatabaseError(AppError):
    """Помилка роботи з базою даних."""


# ------------------------------------------------------------- валідація

MIN_LEVEL = 1
MAX_LEVEL = 3
INVENTORY_RE = re.compile(r"^[A-Za-z0-9\-]{3,20}$")
PERSONNEL_RE = re.compile(r"^[A-Za-z0-9\-]{2,15}$")


def validate_text(value, field: str, max_len: int = 100) -> str:
    """Перевіряє, що значення — непорожній рядок обмеженої довжини."""
    if not isinstance(value, str) or not value.strip():
        raise ValidationError(f"Поле «{field}» не може бути порожнім.")
    value = value.strip()
    if len(value) > max_len:
        raise ValidationError(
            f"Поле «{field}» занадто довге (максимум {max_len} символів)."
        )
    return value


def validate_level(value, field: str = "Рівень доступу") -> int:
    """Перевіряє рівень доступу (ціле число від 1 до 3)."""
    try:
        level = int(value)
    except (TypeError, ValueError):
        raise ValidationError(f"Поле «{field}» має бути цілим числом.") from None
    if not MIN_LEVEL <= level <= MAX_LEVEL:
        raise ValidationError(
            f"Поле «{field}» має бути від {MIN_LEVEL} до {MAX_LEVEL}."
        )
    return level


def validate_code(value, field: str, pattern: re.Pattern) -> str:
    """Перевіряє код (інвентарний або табельний номер) за шаблоном."""
    value = validate_text(value, field, 30).upper()
    if not pattern.match(value):
        raise ValidationError(
            f"Поле «{field}» має містити лише латинські літери, цифри та «-» "
            f"(формат: {pattern.pattern})."
        )
    return value


# ---------------------------------------------------------------- статуси


class ToolStatus(str, Enum):
    """Статус інструмента."""

    AVAILABLE = "AVAILABLE"
    ISSUED = "ISSUED"
    MAINTENANCE = "MAINTENANCE"
    WRITTEN_OFF = "WRITTEN_OFF"

    @property
    def label(self) -> str:
        return {
            "AVAILABLE": "Доступний",
            "ISSUED": "Видано",
            "MAINTENANCE": "На обслуговуванні",
            "WRITTEN_OFF": "Списано",
        }[self.value]


# Допустимі переходи між статусами інструмента (State Machine).
ALLOWED_TOOL_TRANSITIONS = {
    ToolStatus.AVAILABLE: {
        ToolStatus.ISSUED,
        ToolStatus.MAINTENANCE,
        ToolStatus.WRITTEN_OFF,
    },
    ToolStatus.ISSUED: {ToolStatus.AVAILABLE},
    ToolStatus.MAINTENANCE: {ToolStatus.AVAILABLE, ToolStatus.WRITTEN_OFF},
    ToolStatus.WRITTEN_OFF: set(),
}


class IssueStatus(str, Enum):
    """Статус запису про видачу."""

    ACTIVE = "ACTIVE"
    RETURNED = "RETURNED"

    @property
    def label(self) -> str:
        return {"ACTIVE": "Активна", "RETURNED": "Повернуто"}[self.value]


def parse_status(value) -> ToolStatus:
    """Перетворює рядок (код або номер) у ToolStatus."""
    try:
        return ToolStatus(str(value).strip().upper())
    except ValueError:
        raise ValidationError(
            "Невідомий статус. Допустимі: "
            + ", ".join(s.value for s in ToolStatus)
        ) from None


# ----------------------------------------------------------------- класи


class Category:
    """Категорія інструментів (ручні, електро, вимірювальні тощо)."""

    def __init__(self, name: str, id: Optional[int] = None):
        self.id = id
        self.name = validate_text(name, "Назва категорії", 50)

    def __str__(self) -> str:
        return f"[{self.id}] {self.name}"


class Tool:
    """Інструмент майстерні."""

    def __init__(
        self,
        name: str,
        inventory_number: str,
        category_id: int,
        required_level: int = 1,
        status: ToolStatus = ToolStatus.AVAILABLE,
        id: Optional[int] = None,
        category_name: Optional[str] = None,
    ):
        self.id = id
        self.name = validate_text(name, "Назва інструмента")
        self.inventory_number = validate_code(
            inventory_number, "Інвентарний номер", INVENTORY_RE
        )
        self.category_id = category_id
        self.required_level = validate_level(required_level, "Потрібний рівень доступу")
        self.status = ToolStatus(status)
        self.category_name = category_name

    def can_transition_to(self, new_status: ToolStatus) -> bool:
        return new_status in ALLOWED_TOOL_TRANSITIONS[self.status]

    def change_status(self, new_status: ToolStatus) -> None:
        """Змінює статус, перевіряючи допустимість переходу."""
        new_status = ToolStatus(new_status)
        if not self.can_transition_to(new_status):
            raise BusinessRuleError(
                f"Перехід «{self.status.label}» → «{new_status.label}» неможливий."
            )
        self.status = new_status

    def __str__(self) -> str:
        return (
            f"[{self.id}] {self.name} ({self.inventory_number}), "
            f"рівень {self.required_level}, {self.status.label}"
        )


class Employee:
    """Працівник майстерні."""

    def __init__(
        self,
        full_name: str,
        personnel_number: str,
        position: str,
        access_level: int = 1,
        is_active: bool = True,
        id: Optional[int] = None,
    ):
        self.id = id
        self.full_name = validate_text(full_name, "ПІБ")
        self.personnel_number = validate_code(
            personnel_number, "Табельний номер", PERSONNEL_RE
        )
        self.position = validate_text(position, "Посада", 50)
        self.access_level = validate_level(access_level)
        self.is_active = bool(is_active)

    def can_use(self, tool: Tool) -> bool:
        """Чи достатньо рівня доступу працівника для інструмента."""
        return self.is_active and self.access_level >= tool.required_level

    def __str__(self) -> str:
        state = "активний" if self.is_active else "заблокований"
        return (
            f"[{self.id}] {self.full_name} ({self.personnel_number}), "
            f"{self.position}, рівень {self.access_level}, {state}"
        )


class ToolIssue:
    """Факт видачі інструмента працівнику."""

    def __init__(
        self,
        tool_id: int,
        employee_id: int,
        issued_on: date,
        due_on: date,
        returned_on: Optional[date] = None,
        status: Optional[IssueStatus] = None,
        id: Optional[int] = None,
        tool_name: Optional[str] = None,
        employee_name: Optional[str] = None,
    ):
        if due_on < issued_on:
            raise ValidationError("Дата повернення не може бути раніше дати видачі.")
        self.id = id
        self.tool_id = tool_id
        self.employee_id = employee_id
        self.issued_on = issued_on
        self.due_on = due_on
        self.returned_on = returned_on
        if status is None:
            status = IssueStatus.RETURNED if returned_on else IssueStatus.ACTIVE
        self.status = IssueStatus(status)
        self.tool_name = tool_name
        self.employee_name = employee_name

    def is_overdue(self, today: date) -> bool:
        return self.status == IssueStatus.ACTIVE and today > self.due_on

    def days_late(self, today: date) -> int:
        """Кількість днів прострочення (0, якщо вчасно)."""
        end = self.returned_on or today
        return max((end - self.due_on).days, 0)

    def close(self, today: date) -> None:
        if self.status == IssueStatus.RETURNED:
            raise BusinessRuleError("Інструмент уже повернено.")
        if today < self.issued_on:
            raise ValidationError("Дата повернення раніше дати видачі.")
        self.returned_on = today
        self.status = IssueStatus.RETURNED

    def __str__(self) -> str:
        return (
            f"[{self.id}] {self.tool_name} → {self.employee_name}, "
            f"видано {self.issued_on}, до {self.due_on}, {self.status.label}"
        )
