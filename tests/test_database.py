import os
import tempfile
import unittest
from datetime import date

from database import Database
from models import (BusinessRuleError, Category, Employee, NotFoundError, Tool,
                    ToolIssue, ToolStatus)
from services import WorkshopService


class TestPersistence(unittest.TestCase):
    """Перевірка збереження даних між запусками (окрема тестова база)."""

    def setUp(self):
        fd, self.path = tempfile.mkstemp(suffix=".db")
        os.close(fd)

    def tearDown(self):
        os.remove(self.path)

    def test_data_survives_restart(self):
        db = Database(self.path)
        service = WorkshopService(db, clock=lambda: date(2026, 3, 10))
        cat = service.add_category("Ручні")
        tool = service.add_tool("Молоток", "T-0001", cat.id, 1)
        emp = service.add_employee("Іваненко Петро", "E-101", "Учень", 1)
        service.issue_tool(tool.id, emp.id, 5)
        db.close()

        db2 = Database(self.path)  # «повторний запуск»
        service2 = WorkshopService(db2, clock=lambda: date(2026, 3, 11))
        self.assertEqual(service2.get_tool(tool.id).status, ToolStatus.ISSUED)
        self.assertEqual(len(service2.list_issues(active_only=True)), 1)
        self.assertEqual(service2.search_employees("іваненко")[0].personnel_number, "E-101")
        db2.close()


class TestDatabaseConstraints(unittest.TestCase):
    def setUp(self):
        self.db = Database(":memory:")
        self.cat = Category("Ручні")
        self.db.add_category(self.cat)

    def tearDown(self):
        self.db.close()

    def test_foreign_key_enforced(self):
        with self.assertRaises(BusinessRuleError):
            self.db.add_tool(Tool("Молоток", "T-0001", 999, 1))

    def test_category_in_use_cannot_be_deleted(self):
        self.db.add_tool(Tool("Молоток", "T-0001", self.cat.id, 1))
        with self.assertRaises(BusinessRuleError):
            self.db._write("DELETE FROM categories WHERE id = ?", (self.cat.id,))

    def test_partial_unique_index_blocks_two_active_issues(self):
        tool = Tool("Молоток", "T-0001", self.cat.id, 1)
        self.db.add_tool(tool)
        for n in ("E-1", "E-2"):
            self.db.add_employee(Employee("Тест Тест", n, "Слюсар", 1))
        d = date(2026, 3, 10)
        self.db.add_issue(ToolIssue(tool.id, 1, d, d))
        with self.assertRaises(BusinessRuleError):
            self.db.add_issue(ToolIssue(tool.id, 2, d, d))

    def test_transaction_rolls_back_on_error(self):
        tool = Tool("Молоток", "T-0001", self.cat.id, 1)
        self.db.add_tool(tool)
        with self.assertRaises(RuntimeError):
            with self.db.transaction():
                self.db.update_tool_status(tool.id, ToolStatus.MAINTENANCE)
                raise RuntimeError("збій")
        self.assertEqual(self.db.get_tool(tool.id).status, ToolStatus.AVAILABLE)

    def test_not_found(self):
        with self.assertRaises(NotFoundError):
            self.db.get_tool(12345)
        with self.assertRaises(NotFoundError):
            self.db.get_employee(12345)


if __name__ == "__main__":
    unittest.main()
