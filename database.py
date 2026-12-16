"""Робота з SQLite (модуль sqlite3).

Усі SQL-запити виконуються з параметрами («?»), значення від користувача
ніколи не підставляються в текст запиту безпосередньо.
"""
from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from datetime import date
from typing import List, Optional

from models import (
    BusinessRuleError,
    Category,
    DatabaseError,
    Employee,
    IssueStatus,
    NotFoundError,
    Tool,
    ToolIssue,
    ToolStatus,
)

SCHEMA = """
CREATE TABLE IF NOT EXISTS categories (
    id   INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS employees (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    full_name        TEXT    NOT NULL,
    personnel_number TEXT    NOT NULL UNIQUE,
    position         TEXT    NOT NULL,
    access_level     INTEGER NOT NULL CHECK (access_level BETWEEN 1 AND 3),
    is_active        INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1))
);

CREATE TABLE IF NOT EXISTS tools (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    name             TEXT    NOT NULL,
    inventory_number TEXT    NOT NULL UNIQUE,
    category_id      INTEGER NOT NULL
                     REFERENCES categories(id) ON DELETE RESTRICT,
    required_level   INTEGER NOT NULL DEFAULT 1
                     CHECK (required_level BETWEEN 1 AND 3),
    status           TEXT    NOT NULL DEFAULT 'AVAILABLE'
                     CHECK (status IN ('AVAILABLE','ISSUED','MAINTENANCE','WRITTEN_OFF'))
);

CREATE TABLE IF NOT EXISTS issues (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    tool_id     INTEGER NOT NULL REFERENCES tools(id)     ON DELETE RESTRICT,
    employee_id INTEGER NOT NULL REFERENCES employees(id) ON DELETE RESTRICT,
    issued_on   TEXT    NOT NULL,
    due_on      TEXT    NOT NULL,
    returned_on TEXT,
    status      TEXT    NOT NULL DEFAULT 'ACTIVE'
                CHECK (status IN ('ACTIVE','RETURNED'))
);

-- Один інструмент не може мати двох активних видач одночасно.
CREATE UNIQUE INDEX IF NOT EXISTS ux_issues_active_tool
    ON issues(tool_id) WHERE status = 'ACTIVE';
"""

# Білий список полів сортування (захист від SQL-ін'єкцій в ORDER BY).
TOOL_SORT_COLUMNS = {
    "name": "t.name",
    "inventory": "t.inventory_number",
    "status": "t.status",
    "category": "c.name",
    "level": "t.required_level",
}

_TOOL_SELECT = """
    SELECT t.*, c.name AS category_name
    FROM tools t JOIN categories c ON c.id = t.category_id
"""

_ISSUE_SELECT = """
    SELECT i.*, t.name AS tool_name, e.full_name AS employee_name
    FROM issues i
    JOIN tools t     ON t.id = i.tool_id
    JOIN employees e ON e.id = i.employee_id
"""


def _pylower(value):
    """LOWER, що коректно працює з кирилицею (вбудований LOWER — лише ASCII)."""
    return value.lower() if isinstance(value, str) else value


class Database:
    """Обгортка над SQLite-з'єднанням із підтримкою транзакцій."""

    def __init__(self, path: str = ":memory:"):
        self.path = path
        self._depth = 0
        try:
            self.conn = sqlite3.connect(path)
            self.conn.row_factory = sqlite3.Row
            self.conn.execute("PRAGMA foreign_keys = ON")
            self.conn.create_function("PYLOWER", 1, _pylower)
            self.conn.executescript(SCHEMA)
            self.conn.commit()
        except sqlite3.Error as exc:
            raise DatabaseError(f"Не вдалося відкрити базу даних: {exc}") from exc

    def close(self) -> None:
        self.conn.close()

    # ------------------------------------------------------- транзакції
    @contextmanager
    def transaction(self):
        """Атомарна група операцій: або всі виконуються, або жодна."""
        self._depth += 1
        try:
            yield
        except BaseException:
            self._depth -= 1
            if self._depth == 0:
                self.conn.rollback()
            raise
        else:
            self._depth -= 1
            if self._depth == 0:
                self.conn.commit()

    def _write(self, sql: str, params: tuple = ()) -> sqlite3.Cursor:
        try:
            cur = self.conn.execute(sql, params)
        except sqlite3.IntegrityError as exc:
            if self._depth == 0:
                self.conn.rollback()
            raise BusinessRuleError(self._explain(exc)) from exc
        except sqlite3.Error as exc:
            if self._depth == 0:
                self.conn.rollback()
            raise DatabaseError(f"Помилка бази даних: {exc}") from exc
        if self._depth == 0:
            self.conn.commit()
        return cur

    def _read(self, sql: str, params: tuple = ()) -> List[sqlite3.Row]:
        try:
            return self.conn.execute(sql, params).fetchall()
        except sqlite3.Error as exc:
            raise DatabaseError(f"Помилка бази даних: {exc}") from exc

    @staticmethod
    def _explain(exc: sqlite3.IntegrityError) -> str:
        text = str(exc)
        if "UNIQUE" in text:
            return "Запис із таким унікальним значенням уже існує."
        if "FOREIGN KEY" in text:
            return "Запис пов'язаний з іншими даними (або посилається на неіснуючий запис)."
        return f"Порушено обмеження цілісності даних: {text}"

    # ------------------------------------------------------ категорії
    def add_category(self, category: Category) -> int:
        cur = self._write("INSERT INTO categories (name) VALUES (?)", (category.name,))
        category.id = cur.lastrowid
        return cur.lastrowid

    def list_categories(self) -> List[Category]:
        rows = self._read("SELECT * FROM categories ORDER BY name")
        return [Category(r["name"], r["id"]) for r in rows]

    def get_category(self, category_id: int) -> Category:
        rows = self._read("SELECT * FROM categories WHERE id = ?", (category_id,))
        if not rows:
            raise NotFoundError(f"Категорію з id={category_id} не знайдено.")
        return Category(rows[0]["name"], rows[0]["id"])

    # ---------------------------------------------------- інструменти
    @staticmethod
    def _tool(row: sqlite3.Row) -> Tool:
        return Tool(
            name=row["name"],
            inventory_number=row["inventory_number"],
            category_id=row["category_id"],
            required_level=row["required_level"],
            status=ToolStatus(row["status"]),
            id=row["id"],
            category_name=row["category_name"],
        )

    def add_tool(self, tool: Tool) -> int:
        cur = self._write(
            "INSERT INTO tools (name, inventory_number, category_id, required_level, status) "
            "VALUES (?, ?, ?, ?, ?)",
            (tool.name, tool.inventory_number, tool.category_id,
             tool.required_level, tool.status.value),
        )
        tool.id = cur.lastrowid
        return cur.lastrowid

    def get_tool(self, tool_id: int) -> Tool:
        rows = self._read(_TOOL_SELECT + " WHERE t.id = ?", (tool_id,))
        if not rows:
            raise NotFoundError(f"Інструмент з id={tool_id} не знайдено.")
        return self._tool(rows[0])

    def list_tools(
        self,
        search: Optional[str] = None,
        status: Optional[ToolStatus] = None,
        category_id: Optional[int] = None,
        sort_by: str = "name",
        descending: bool = False,
    ) -> List[Tool]:
        sql = _TOOL_SELECT + " WHERE 1 = 1"
        params: list = []
        if search:
            sql += " AND (PYLOWER(t.name) LIKE ? OR PYLOWER(t.inventory_number) LIKE ?)"
            pattern = f"%{search.strip().lower()}%"
            params += [pattern, pattern]
        if status:
            sql += " AND t.status = ?"
            params.append(ToolStatus(status).value)
        if category_id is not None:
            sql += " AND t.category_id = ?"
            params.append(category_id)
        column = TOOL_SORT_COLUMNS.get(sort_by, "t.name")
        sql += f" ORDER BY {column} {'DESC' if descending else 'ASC'}, t.id"
        return [self._tool(r) for r in self._read(sql, tuple(params))]

    def update_tool(self, tool: Tool) -> None:
        cur = self._write(
            "UPDATE tools SET name = ?, inventory_number = ?, category_id = ?, "
            "required_level = ? WHERE id = ?",
            (tool.name, tool.inventory_number, tool.category_id,
             tool.required_level, tool.id),
        )
        if cur.rowcount == 0:
            raise NotFoundError(f"Інструмент з id={tool.id} не знайдено.")

    def update_tool_status(self, tool_id: int, status: ToolStatus) -> None:
        cur = self._write(
            "UPDATE tools SET status = ? WHERE id = ?",
            (ToolStatus(status).value, tool_id),
        )
        if cur.rowcount == 0:
            raise NotFoundError(f"Інструмент з id={tool_id} не знайдено.")

    def delete_tool(self, tool_id: int) -> None:
        cur = self._write("DELETE FROM tools WHERE id = ?", (tool_id,))
        if cur.rowcount == 0:
            raise NotFoundError(f"Інструмент з id={tool_id} не знайдено.")

    # ------------------------------------------------------ працівники
    @staticmethod
    def _employee(row: sqlite3.Row) -> Employee:
        return Employee(
            full_name=row["full_name"],
            personnel_number=row["personnel_number"],
            position=row["position"],
            access_level=row["access_level"],
            is_active=bool(row["is_active"]),
            id=row["id"],
        )

    def add_employee(self, employee: Employee) -> int:
        cur = self._write(
            "INSERT INTO employees (full_name, personnel_number, position, "
            "access_level, is_active) VALUES (?, ?, ?, ?, ?)",
            (employee.full_name, employee.personnel_number, employee.position,
             employee.access_level, int(employee.is_active)),
        )
        employee.id = cur.lastrowid
        return cur.lastrowid

    def get_employee(self, employee_id: int) -> Employee:
        rows = self._read("SELECT * FROM employees WHERE id = ?", (employee_id,))
        if not rows:
            raise NotFoundError(f"Працівника з id={employee_id} не знайдено.")
        return self._employee(rows[0])

    def list_employees(
        self, search: Optional[str] = None, only_active: bool = False
    ) -> List[Employee]:
        sql = "SELECT * FROM employees WHERE 1 = 1"
        params: list = []
        if search:
            sql += " AND (PYLOWER(full_name) LIKE ? OR PYLOWER(personnel_number) LIKE ?)"
            pattern = f"%{search.strip().lower()}%"
            params += [pattern, pattern]
        if only_active:
            sql += " AND is_active = 1"
        sql += " ORDER BY full_name, id"
        return [self._employee(r) for r in self._read(sql, tuple(params))]

    def update_employee(self, employee: Employee) -> None:
        cur = self._write(
            "UPDATE employees SET full_name = ?, personnel_number = ?, position = ?, "
            "access_level = ?, is_active = ? WHERE id = ?",
            (employee.full_name, employee.personnel_number, employee.position,
             employee.access_level, int(employee.is_active), employee.id),
        )
        if cur.rowcount == 0:
            raise NotFoundError(f"Працівника з id={employee.id} не знайдено.")

    def delete_employee(self, employee_id: int) -> None:
        cur = self._write("DELETE FROM employees WHERE id = ?", (employee_id,))
        if cur.rowcount == 0:
            raise NotFoundError(f"Працівника з id={employee_id} не знайдено.")

    # ---------------------------------------------------------- видачі
    @staticmethod
    def _issue(row: sqlite3.Row) -> ToolIssue:
        returned = row["returned_on"]
        return ToolIssue(
            tool_id=row["tool_id"],
            employee_id=row["employee_id"],
            issued_on=date.fromisoformat(row["issued_on"]),
            due_on=date.fromisoformat(row["due_on"]),
            returned_on=date.fromisoformat(returned) if returned else None,
            status=IssueStatus(row["status"]),
            id=row["id"],
            tool_name=row["tool_name"],
            employee_name=row["employee_name"],
        )

    def add_issue(self, issue: ToolIssue) -> int:
        cur = self._write(
            "INSERT INTO issues (tool_id, employee_id, issued_on, due_on, status) "
            "VALUES (?, ?, ?, ?, ?)",
            (issue.tool_id, issue.employee_id, issue.issued_on.isoformat(),
             issue.due_on.isoformat(), IssueStatus.ACTIVE.value),
        )
        issue.id = cur.lastrowid
        return cur.lastrowid

    def get_issue(self, issue_id: int) -> ToolIssue:
        rows = self._read(_ISSUE_SELECT + " WHERE i.id = ?", (issue_id,))
        if not rows:
            raise NotFoundError(f"Видачу з id={issue_id} не знайдено.")
        return self._issue(rows[0])

    def close_issue(self, issue_id: int, returned_on: date) -> None:
        cur = self._write(
            "UPDATE issues SET returned_on = ?, status = ? WHERE id = ? AND status = ?",
            (returned_on.isoformat(), IssueStatus.RETURNED.value,
             issue_id, IssueStatus.ACTIVE.value),
        )
        if cur.rowcount == 0:
            raise NotFoundError(f"Активну видачу з id={issue_id} не знайдено.")

    def list_issues(
        self,
        active_only: bool = False,
        employee_id: Optional[int] = None,
        tool_id: Optional[int] = None,
        overdue_before: Optional[date] = None,
    ) -> List[ToolIssue]:
        sql = _ISSUE_SELECT + " WHERE 1 = 1"
        params: list = []
        if active_only or overdue_before:
            sql += " AND i.status = 'ACTIVE'"
        if employee_id is not None:
            sql += " AND i.employee_id = ?"
            params.append(employee_id)
        if tool_id is not None:
            sql += " AND i.tool_id = ?"
            params.append(tool_id)
        if overdue_before is not None:
            sql += " AND i.due_on < ?"
            params.append(overdue_before.isoformat())
        sql += " ORDER BY i.issued_on DESC, i.id DESC"
        return [self._issue(r) for r in self._read(sql, tuple(params))]

    def count_active_issues(self, employee_id: int) -> int:
        row = self._read(
            "SELECT COUNT(*) AS n FROM issues WHERE employee_id = ? AND status = 'ACTIVE'",
            (employee_id,),
        )[0]
        return row["n"]

    def count_tool_issues(self, tool_id: int) -> int:
        return self._read(
            "SELECT COUNT(*) AS n FROM issues WHERE tool_id = ?", (tool_id,)
        )[0]["n"]

    def count_employee_issues(self, employee_id: int) -> int:
        return self._read(
            "SELECT COUNT(*) AS n FROM issues WHERE employee_id = ?", (employee_id,)
        )[0]["n"]
