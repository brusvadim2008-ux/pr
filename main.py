"""Консольний застосунок «Система обліку інструментів майстерні».

Запуск:  python main.py [--db шлях_до_файлу.db]
"""
from __future__ import annotations

import argparse
import sys
from typing import Callable, List, Optional, Sequence, Tuple

from database import Database
from models import AppError, ToolStatus, ValidationError, parse_status
from services import DEFAULT_ISSUE_DAYS, WorkshopService

# ---------------------------------------------------------------- введення


def read_text(prompt: str) -> str:
    return input(prompt).strip()


def read_int(prompt: str) -> int:
    raw = read_text(prompt)
    try:
        return int(raw)
    except ValueError:
        raise ValidationError(f"«{raw}» — це не ціле число.") from None


def read_optional_int(prompt: str) -> Optional[int]:
    raw = read_text(prompt)
    if raw == "":
        return None
    try:
        return int(raw)
    except ValueError:
        raise ValidationError(f"«{raw}» — це не ціле число.") from None


def read_optional_text(prompt: str) -> Optional[str]:
    raw = read_text(prompt)
    return raw or None


def confirm(prompt: str) -> bool:
    return read_text(prompt + " (так/ні): ").lower() in {"так", "т", "y", "yes"}


# ---------------------------------------------------------------- виведення


def print_rows(title: str, rows: Sequence[object]) -> None:
    print(f"\n--- {title} ({len(rows)}) ---")
    if not rows:
        print("(нічого не знайдено)")
    for row in rows:
        print(row)


def print_issues(title: str, issues, today) -> None:
    print(f"\n--- {title} ({len(issues)}) ---")
    if not issues:
        print("(нічого не знайдено)")
    for issue in issues:
        mark = "  !ПРОСТРОЧЕНО" if issue.is_overdue(today) else ""
        print(f"{issue}{mark}")


# --------------------------------------------------------------------- меню


MenuItem = Tuple[str, Callable[[], None]]


def run_menu(title: str, items: List[MenuItem], back_label: str = "Назад") -> None:
    while True:
        print(f"\n=== {title} ===")
        for number, (label, _) in enumerate(items, 1):
            print(f"{number}. {label}")
        print(f"0. {back_label}")
        choice = read_text("Ваш вибір: ")
        if choice == "0":
            return
        if choice.isdigit() and 1 <= int(choice) <= len(items):
            try:
                items[int(choice) - 1][1]()
            except AppError as exc:
                print(f"Помилка: {exc}")
        else:
            print("Невірний пункт меню. Введіть число зі списку.")


class ConsoleApp:
    def __init__(self, service: WorkshopService):
        self.s = service

    # ---------------------------------------------------------- категорії
    def add_category(self) -> None:
        category = self.s.add_category(read_text("Назва категорії: "))
        print(f"Категорію додано: {category}")

    def list_categories(self) -> None:
        print_rows("Категорії", self.s.list_categories())

    # -------------------------------------------------------- інструменти
    def add_tool(self) -> None:
        self.list_categories()
        tool = self.s.add_tool(
            read_text("Назва інструмента: "),
            read_text("Інвентарний номер (напр. T-0007): "),
            read_int("ID категорії: "),
            read_int("Потрібний рівень доступу (1-3): "),
        )
        print(f"Інструмент додано: {tool}")

    def list_tools(self) -> None:
        print_rows("Інструменти", self.s.search_tools())

    def edit_tool(self) -> None:
        tool_id = read_int("ID інструмента: ")
        print(f"Поточні дані: {self.s.get_tool(tool_id)}")
        print("(Enter — залишити без змін)")
        tool = self.s.update_tool(
            tool_id,
            name=read_optional_text("Нова назва: "),
            inventory_number=read_optional_text("Новий інвентарний номер: "),
            category_id=read_optional_int("Новий ID категорії: "),
            required_level=read_optional_int("Новий рівень доступу (1-3): "),
        )
        print(f"Оновлено: {tool}")

    def change_status(self) -> None:
        tool_id = read_int("ID інструмента: ")
        print(f"Поточні дані: {self.s.get_tool(tool_id)}")
        print("Допустимі статуси: AVAILABLE, MAINTENANCE, WRITTEN_OFF")
        status = parse_status(read_text("Новий статус: "))
        print(f"Готово: {self.s.change_tool_status(tool_id, status)}")

    def delete_tool(self) -> None:
        tool_id = read_int("ID інструмента: ")
        print(f"Буде видалено: {self.s.get_tool(tool_id)}")
        if confirm("Підтвердити видалення?"):
            self.s.delete_tool(tool_id)
            print("Інструмент видалено.")
        else:
            print("Скасовано.")

    def search_tools(self) -> None:
        query = read_optional_text("Пошук за назвою/номером (Enter — пропустити): ")
        raw_status = read_optional_text(
            "Статус AVAILABLE/ISSUED/MAINTENANCE/WRITTEN_OFF (Enter — усі): "
        )
        status = parse_status(raw_status) if raw_status else None
        category_id = read_optional_int("ID категорії (Enter — усі): ")
        sort_by = read_optional_text(
            "Сортувати за name/inventory/status/category/level (Enter — name): "
        ) or "name"
        if sort_by not in {"name", "inventory", "status", "category", "level"}:
            raise ValidationError("Невідомий критерій сортування.")
        descending = confirm("За спаданням?")
        print_rows(
            "Результат пошуку",
            self.s.search_tools(query, status, category_id, sort_by, descending),
        )

    # --------------------------------------------------------- працівники
    def add_employee(self) -> None:
        employee = self.s.add_employee(
            read_text("ПІБ: "),
            read_text("Табельний номер (напр. E-104): "),
            read_text("Посада: "),
            read_int("Рівень доступу (1-3): "),
        )
        print(f"Працівника додано: {employee}")

    def list_employees(self) -> None:
        print_rows("Працівники", self.s.search_employees())

    def edit_employee(self) -> None:
        employee_id = read_int("ID працівника: ")
        print(f"Поточні дані: {self.s.get_employee(employee_id)}")
        print("(Enter — залишити без змін)")
        employee = self.s.update_employee(
            employee_id,
            full_name=read_optional_text("Новий ПІБ: "),
            position=read_optional_text("Нова посада: "),
            access_level=read_optional_int("Новий рівень доступу (1-3): "),
        )
        print(f"Оновлено: {employee}")

    def toggle_employee(self) -> None:
        employee_id = read_int("ID працівника: ")
        employee = self.s.get_employee(employee_id)
        print(f"Поточні дані: {employee}")
        employee = self.s.set_employee_active(employee_id, not employee.is_active)
        print(f"Готово: {employee}")

    def delete_employee(self) -> None:
        employee_id = read_int("ID працівника: ")
        print(f"Буде видалено: {self.s.get_employee(employee_id)}")
        if confirm("Підтвердити видалення?"):
            self.s.delete_employee(employee_id)
            print("Працівника видалено.")
        else:
            print("Скасовано.")

    def search_employees(self) -> None:
        query = read_text("Пошук за ПІБ/табельним номером: ")
        print_rows("Результат пошуку", self.s.search_employees(query or None))

    # ------------------------------------------------ видача / повернення
    def check_access(self) -> None:
        tool_id = read_int("ID інструмента: ")
        employee_id = read_int("ID працівника: ")
        violations = self.s.check_access(tool_id, employee_id)
        if violations:
            print("Видача НЕМОЖЛИВА:")
            for reason in violations:
                print(f"  - {reason}")
        else:
            print("Видача можлива: усі умови доступу виконано.")

    def issue_tool(self) -> None:
        print_rows(
            "Доступні інструменти",
            self.s.search_tools(status=ToolStatus.AVAILABLE),
        )
        tool_id = read_int("ID інструмента: ")
        employee_id = read_int("ID працівника: ")
        days = read_optional_int(f"Термін у днях (Enter — {DEFAULT_ISSUE_DAYS}): ")
        issue = self.s.issue_tool(tool_id, employee_id, days or DEFAULT_ISSUE_DAYS)
        print(f"Видачу оформлено: {issue}")

    def return_tool(self) -> None:
        print_issues("Активні видачі", self.s.list_issues(active_only=True), self.s.today())
        issue_id = read_int("ID видачі для повернення: ")
        issue = self.s.return_tool(issue_id)
        late = issue.days_late(self.s.today())
        print(f"Повернення оформлено: {issue}")
        if late:
            print(f"Увага: інструмент повернено із запізненням на {late} дн.")

    def active_issues(self) -> None:
        print_issues("Активні видачі", self.s.list_issues(active_only=True), self.s.today())

    def overdue_issues(self) -> None:
        print_issues("Прострочені видачі", self.s.overdue_issues(), self.s.today())

    def employee_history(self) -> None:
        employee_id = read_int("ID працівника: ")
        print(f"Працівник: {self.s.get_employee(employee_id)}")
        print_issues(
            "Історія видач працівника",
            self.s.list_issues(employee_id=employee_id),
            self.s.today(),
        )

    def tool_history(self) -> None:
        tool_id = read_int("ID інструмента: ")
        print(f"Інструмент: {self.s.get_tool(tool_id)}")
        print_issues(
            "Історія видач інструмента",
            self.s.list_issues(tool_id=tool_id),
            self.s.today(),
        )

    def load_demo(self) -> None:
        self.s.load_demo_data()
        print("Демо-дані завантажено (3 категорії, 6 інструментів, 3 працівники).")

    # --------------------------------------------------------------- меню
    def run(self) -> None:
        tools_menu = [
            ("Додати інструмент", self.add_tool),
            ("Переглянути всі інструменти", self.list_tools),
            ("Редагувати інструмент", self.edit_tool),
            ("Змінити статус (обслуговування / списання / в строй)", self.change_status),
            ("Видалити інструмент", self.delete_tool),
            ("Пошук, фільтрація та сортування", self.search_tools),
            ("Додати категорію", self.add_category),
            ("Переглянути категорії", self.list_categories),
        ]
        employees_menu = [
            ("Додати працівника", self.add_employee),
            ("Переглянути всіх працівників", self.list_employees),
            ("Редагувати працівника", self.edit_employee),
            ("Заблокувати / розблокувати працівника", self.toggle_employee),
            ("Видалити працівника", self.delete_employee),
            ("Пошук працівника", self.search_employees),
        ]
        issues_menu = [
            ("Перевірити доступність інструмента для працівника", self.check_access),
            ("Видати інструмент", self.issue_tool),
            ("Прийняти інструмент (повернення)", self.return_tool),
            ("Активні видачі", self.active_issues),
            ("Прострочені видачі", self.overdue_issues),
            ("Історія видач працівника", self.employee_history),
            ("Історія видач інструмента", self.tool_history),
        ]
        main_menu = [
            ("Інструменти та категорії", lambda: run_menu("Інструменти", tools_menu)),
            ("Працівники", lambda: run_menu("Працівники", employees_menu)),
            ("Видача та повернення", lambda: run_menu("Видача та повернення", issues_menu)),
            ("Завантажити демо-дані", self.load_demo),
        ]
        print("Система обліку інструментів майстерні")
        run_menu("Головне меню", main_menu, back_label="Вихід")


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Облік інструментів майстерні")
    parser.add_argument("--db", default="workshop.db", help="файл бази даних SQLite")
    args = parser.parse_args(argv)

    try:
        db = Database(args.db)
    except AppError as exc:
        print(f"Критична помилка: {exc}")
        return 1
    try:
        ConsoleApp(WorkshopService(db)).run()
    except (EOFError, KeyboardInterrupt):
        print("\nРоботу перервано.")
    finally:
        db.close()
    print("До побачення!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
