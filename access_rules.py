"""Патерн проєктування Strategy: правила допуску до видачі інструмента.

Кожне правило — окрема стратегія з єдиним інтерфейсом ``check``.
Сервіс не знає, які саме правила діють: він лише послідовно застосовує
список правил. Щоб додати нову умову видачі, достатньо написати новий клас
і додати його до списку — код сервісу змінювати не потрібно (принцип OCP).
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import List, Optional

from models import Employee, Tool, ToolStatus

MAX_ACTIVE_TOOLS = 3


@dataclass
class IssueContext:
    """Дані, на основі яких правила приймають рішення."""

    tool: Tool
    employee: Employee
    active_count: int  # скільки інструментів працівник уже тримає


class AccessRule(ABC):
    """Інтерфейс стратегії."""

    @abstractmethod
    def check(self, ctx: IssueContext) -> Optional[str]:
        """Повертає текст порушення або None, якщо правило виконано."""


class EmployeeActiveRule(AccessRule):
    def check(self, ctx: IssueContext) -> Optional[str]:
        if not ctx.employee.is_active:
            return "працівник заблокований"
        return None


class ToolAvailableRule(AccessRule):
    def check(self, ctx: IssueContext) -> Optional[str]:
        if ctx.tool.status != ToolStatus.AVAILABLE:
            return f"інструмент недоступний (статус: {ctx.tool.status.label})"
        return None


class AccessLevelRule(AccessRule):
    def check(self, ctx: IssueContext) -> Optional[str]:
        if ctx.employee.access_level < ctx.tool.required_level:
            return (
                f"недостатній рівень доступу (є {ctx.employee.access_level}, "
                f"потрібно {ctx.tool.required_level})"
            )
        return None


class ActiveLimitRule(AccessRule):
    def __init__(self, max_active: int = MAX_ACTIVE_TOOLS):
        self.max_active = max_active

    def check(self, ctx: IssueContext) -> Optional[str]:
        if ctx.active_count >= self.max_active:
            return f"перевищено ліміт активних видач ({self.max_active})"
        return None


def default_rules() -> List[AccessRule]:
    """Стандартний набір правил майстерні."""
    return [
        EmployeeActiveRule(),
        ToolAvailableRule(),
        AccessLevelRule(),
        ActiveLimitRule(),
    ]
