"""Бізнес-логіка системи обліку інструментів майстерні."""
from __future__ import annotations

from datetime import date, timedelta
from typing import Callable, List, Optional, Sequence

from access_rules import AccessRule, IssueContext, default_rules
from database import Database
from models import (
    BusinessRuleError,
    Category,
    Employee,
    NotFoundError,
    Tool,
    ToolIssue,
    ToolStatus,
    ValidationError,
)

DEFAULT_ISSUE_DAYS = 7
MAX_ISSUE_DAYS = 30


class WorkshopService:
    """Фасад над базою даних: реалізує всі операції та бізнес-правила."""

    def __init__(
        self,
        db: Database,
        rules: Optional[Sequence[AccessRule]] = None,
        clock: Callable[[], date] = date.today,
    ):
        self.db = db
        self.rules = list(rules) if rules is not None else default_rules()
        self._clock = clock  # підміняється в тестах

    # ----------------------------------------------------- категорії
    def add_category(self, name: str) -> Category:
        category = Category(name)
        self.db.add_category(category)
        return category

    def list_categories(self) -> List[Category]:
        return self.db.list_categories()

    # --------------------------------------------------- інструменти
    def add_tool(
        self, name: str, inventory_number: str, category_id: int, required_level: int = 1
    ) -> Tool:
        self.db.get_category(category_id)  # NotFoundError, якщо немає
        tool = Tool(name, inventory_number, category_id, required_level)
        self.db.add_tool(tool)
        return self.db.get_tool(tool.id)

    def get_tool(self, tool_id: int) -> Tool:
        return self.db.get_tool(tool_id)

    def update_tool(
        self,
        tool_id: int,
        name: Optional[str] = None,
        inventory_number: Optional[str] = None,
        category_id: Optional[int] = None,
        required_level: Optional[int] = None,
    ) -> Tool:
        old = self.db.get_tool(tool_id)
        if category_id is not None:
            self.db.get_category(category_id)
        updated = Tool(
            name=name if name is not None else old.name,
            inventory_number=inventory_number or old.inventory_number,
            category_id=category_id if category_id is not None else old.category_id,
            required_level=required_level if required_level is not None else old.required_level,
            status=old.status,
            id=old.id,
        )
        self.db.update_tool(updated)
        return self.db.get_tool(tool_id)

    def change_tool_status(self, tool_id: int, new_status: ToolStatus) -> Tool:
        """Ручна зміна статусу (обслуговування, списання, повернення в строй)."""
        new_status = ToolStatus(new_status)
        tool = self.db.get_tool(tool_id)
        if new_status == ToolStatus.ISSUED:
            raise BusinessRuleError(
                "Статус «Видано» встановлюється лише через операцію видачі."
            )
        if tool.status == ToolStatus.ISSUED:
            raise BusinessRuleError(
                "Інструмент зараз виданий. Спочатку оформіть його повернення."
            )
        tool.change_status(new_status)  # перевірка допустимості переходу
        self.db.update_tool_status(tool_id, new_status)
        return self.db.get_tool(tool_id)

    def delete_tool(self, tool_id: int) -> None:
        tool = self.db.get_tool(tool_id)
        if tool.status == ToolStatus.ISSUED:
            raise BusinessRuleError("Не можна видалити інструмент, який зараз виданий.")
        if self.db.count_tool_issues(tool_id) > 0:
            raise BusinessRuleError(
                "Інструмент має історію видач і не може бути видалений. "
                "Використайте списання."
            )
        self.db.delete_tool(tool_id)

    def search_tools(
        self,
        query: Optional[str] = None,
        status: Optional[ToolStatus] = None,
        category_id: Optional[int] = None,
        sort_by: str = "name",
        descending: bool = False,
    ) -> List[Tool]:
        return self.db.list_tools(query, status, category_id, sort_by, descending)

    # ---------------------------------------------------- працівники
    def add_employee(
        self, full_name: str, personnel_number: str, position: str, access_level: int = 1
    ) -> Employee:
        employee = Employee(full_name, personnel_number, position, access_level)
        self.db.add_employee(employee)
        return employee

    def get_employee(self, employee_id: int) -> Employee:
        return self.db.get_employee(employee_id)

    def update_employee(
        self,
        employee_id: int,
        full_name: Optional[str] = None,
        position: Optional[str] = None,
        access_level: Optional[int] = None,
    ) -> Employee:
        old = self.db.get_employee(employee_id)
        updated = Employee(
            full_name=full_name if full_name is not None else old.full_name,
            personnel_number=old.personnel_number,
            position=position if position is not None else old.position,
            access_level=access_level if access_level is not None else old.access_level,
            is_active=old.is_active,
            id=old.id,
        )
        self.db.update_employee(updated)
        return updated

    def set_employee_active(self, employee_id: int, active: bool) -> Employee:
        employee = self.db.get_employee(employee_id)
        if not active and self.db.count_active_issues(employee_id) > 0:
            raise BusinessRuleError(
                "Не можна заблокувати працівника, який має невиконані видачі."
            )
        employee.is_active = active
        self.db.update_employee(employee)
        return employee

    def delete_employee(self, employee_id: int) -> None:
        self.db.get_employee(employee_id)
        if self.db.count_employee_issues(employee_id) > 0:
            raise BusinessRuleError(
                "Працівник має історію видач і не може бути видалений. "
                "Використайте блокування."
            )
        self.db.delete_employee(employee_id)

    def search_employees(
        self, query: Optional[str] = None, only_active: bool = False
    ) -> List[Employee]:
        return self.db.list_employees(query, only_active)

    # ------------------------------------------- контроль доступності
    def check_access(self, tool_id: int, employee_id: int) -> List[str]:
        """Повертає список причин, чому видача неможлива (порожній — можна)."""
        tool = self.db.get_tool(tool_id)
        employee = self.db.get_employee(employee_id)
        ctx = IssueContext(tool, employee, self.db.count_active_issues(employee_id))
        violations = []
        for rule in self.rules:
            message = rule.check(ctx)
            if message:
                violations.append(message)
        return violations

    # -------------------------------------------- видача та повернення
    def issue_tool(
        self, tool_id: int, employee_id: int, days: int = DEFAULT_ISSUE_DAYS
    ) -> ToolIssue:
        try:
            days = int(days)
        except (TypeError, ValueError):
            raise ValidationError("Термін видачі має бути цілим числом днів.") from None
        if not 1 <= days <= MAX_ISSUE_DAYS:
            raise ValidationError(f"Термін видачі: від 1 до {MAX_ISSUE_DAYS} днів.")

        violations = self.check_access(tool_id, employee_id)
        if violations:
            raise BusinessRuleError("Видачу заборонено: " + "; ".join(violations) + ".")

        tool = self.db.get_tool(tool_id)
        today = self._clock()
        issue = ToolIssue(tool_id, employee_id, today, today + timedelta(days=days))
        tool.change_status(ToolStatus.ISSUED)
        with self.db.transaction():  # видача + зміна статусу — атомарно
            self.db.add_issue(issue)
            self.db.update_tool_status(tool_id, ToolStatus.ISSUED)
        return self.db.get_issue(issue.id)

    def return_tool(self, issue_id: int) -> ToolIssue:
        issue = self.db.get_issue(issue_id)
        if issue.returned_on is not None:
            raise BusinessRuleError("Цей інструмент уже повернено.")
        tool = self.db.get_tool(issue.tool_id)
        today = self._clock()
        issue.close(today)
        tool.change_status(ToolStatus.AVAILABLE)
        with self.db.transaction():
            self.db.close_issue(issue_id, today)
            self.db.update_tool_status(tool.id, ToolStatus.AVAILABLE)
        return self.db.get_issue(issue_id)

    def list_issues(
        self,
        active_only: bool = False,
        employee_id: Optional[int] = None,
        tool_id: Optional[int] = None,
    ) -> List[ToolIssue]:
        return self.db.list_issues(active_only, employee_id, tool_id)

    def overdue_issues(self) -> List[ToolIssue]:
        return self.db.list_issues(overdue_before=self._clock())

    def today(self) -> date:
        return self._clock()

    # ------------------------------------------------------- демо-дані
    def load_demo_data(self) -> None:
        """Заповнює порожню базу прикладами (для демонстрації)."""
        if self.db.list_categories():
            raise BusinessRuleError("Демо-дані можна завантажити лише в порожню базу.")
        hand = self.add_category("Ручні").id
        power = self.add_category("Електроінструменти").id
        measure = self.add_category("Вимірювальні").id
        for args in [
            ("Молоток слюсарний", "T-0001", hand, 1),
            ("Набір викруток", "T-0002", hand, 1),
            ("Дриль ударна", "T-0003", power, 2),
            ("Болгарка", "T-0004", power, 3),
            ("Штангенциркуль", "T-0005", measure, 2),
            ("Мультиметр", "T-0006", measure, 2),
        ]:
            self.add_tool(*args)
        self.add_employee("Іваненко Петро Олегович", "E-101", "Учень слюсаря", 1)
        self.add_employee("Коваль Марія Ігорівна", "E-102", "Слюсар", 2)
        self.add_employee("Шевченко Андрій Васильович", "E-103", "Майстер", 3)
