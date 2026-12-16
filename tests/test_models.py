import unittest
from datetime import date

from models import (BusinessRuleError, Employee, Tool, ToolIssue, ToolStatus,
                    ValidationError, parse_status, validate_level)


class TestValidation(unittest.TestCase):
    def test_empty_name_rejected(self):
        with self.assertRaises(ValidationError):
            Tool("   ", "T-0001", 1)

    def test_bad_inventory_number_rejected(self):
        with self.assertRaises(ValidationError):
            Tool("Молоток", "!!", 1)

    def test_inventory_number_normalized_to_upper(self):
        self.assertEqual(Tool("Молоток", "t-0001", 1).inventory_number, "T-0001")

    def test_level_boundaries(self):
        self.assertEqual(validate_level(1), 1)
        self.assertEqual(validate_level("3"), 3)
        for bad in (0, 4, "abc", None):
            with self.assertRaises(ValidationError):
                validate_level(bad)

    def test_parse_status(self):
        self.assertEqual(parse_status("available"), ToolStatus.AVAILABLE)
        with self.assertRaises(ValidationError):
            parse_status("???")


class TestToolStatus(unittest.TestCase):
    def setUp(self):
        self.tool = Tool("Дриль", "T-0003", 1, 2)

    def test_allowed_transition(self):
        self.tool.change_status(ToolStatus.MAINTENANCE)
        self.assertEqual(self.tool.status, ToolStatus.MAINTENANCE)

    def test_forbidden_transition(self):
        self.tool.change_status(ToolStatus.WRITTEN_OFF)
        with self.assertRaises(BusinessRuleError):
            self.tool.change_status(ToolStatus.AVAILABLE)

    def test_issued_cannot_go_to_maintenance(self):
        self.tool.change_status(ToolStatus.ISSUED)
        with self.assertRaises(BusinessRuleError):
            self.tool.change_status(ToolStatus.MAINTENANCE)


class TestEmployeeAndIssue(unittest.TestCase):
    def test_can_use_by_level(self):
        tool = Tool("Болгарка", "T-0004", 1, 3)
        self.assertFalse(Employee("А Б", "E-1", "Слюсар", 2).can_use(tool))
        self.assertTrue(Employee("А Б", "E-2", "Майстер", 3).can_use(tool))

    def test_blocked_employee_cannot_use(self):
        tool = Tool("Молоток", "T-0001", 1, 1)
        self.assertFalse(Employee("А Б", "E-1", "Слюсар", 3, is_active=False).can_use(tool))

    def test_issue_overdue_and_close(self):
        issue = ToolIssue(1, 1, date(2026, 1, 1), date(2026, 1, 8))
        self.assertFalse(issue.is_overdue(date(2026, 1, 8)))
        self.assertTrue(issue.is_overdue(date(2026, 1, 9)))
        self.assertEqual(issue.days_late(date(2026, 1, 10)), 2)
        issue.close(date(2026, 1, 10))
        self.assertFalse(issue.is_overdue(date(2026, 1, 20)))
        with self.assertRaises(BusinessRuleError):
            issue.close(date(2026, 1, 11))

    def test_due_before_issue_rejected(self):
        with self.assertRaises(ValidationError):
            ToolIssue(1, 1, date(2026, 1, 8), date(2026, 1, 1))


if __name__ == "__main__":
    unittest.main()
