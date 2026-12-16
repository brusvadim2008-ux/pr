import unittest
from datetime import date, timedelta

from access_rules import AccessRule, ActiveLimitRule
from database import Database
from models import (BusinessRuleError, NotFoundError, ToolStatus, ValidationError)
from services import WorkshopService


class ServiceTestCase(unittest.TestCase):
    def setUp(self):
        self.db = Database(":memory:")
        self.today = date(2026, 3, 10)
        self.service = WorkshopService(self.db, clock=lambda: self.today)
        cat = self.service.add_category("Ручні")
        self.cat_id = cat.id
        self.hammer = self.service.add_tool("Молоток", "T-0001", cat.id, 1)
        self.grinder = self.service.add_tool("Болгарка", "T-0004", cat.id, 3)
        self.novice = self.service.add_employee("Іваненко Петро", "E-101", "Учень", 1)
        self.master = self.service.add_employee("Шевченко Андрій", "E-103", "Майстер", 3)

    def tearDown(self):
        self.db.close()


class TestIssueAndReturn(ServiceTestCase):
    def test_issue_changes_status_and_sets_due_date(self):
        issue = self.service.issue_tool(self.hammer.id, self.novice.id, 5)
        self.assertEqual(issue.due_on, self.today + timedelta(days=5))
        self.assertEqual(self.service.get_tool(self.hammer.id).status, ToolStatus.ISSUED)

    def test_cannot_issue_same_tool_twice(self):
        self.service.issue_tool(self.hammer.id, self.novice.id)
        with self.assertRaises(BusinessRuleError):
            self.service.issue_tool(self.hammer.id, self.master.id)

    def test_access_level_enforced(self):
        with self.assertRaises(BusinessRuleError) as ctx:
            self.service.issue_tool(self.grinder.id, self.novice.id)
        self.assertIn("рівень доступу", str(ctx.exception))
        self.assertEqual(self.service.get_tool(self.grinder.id).status, ToolStatus.AVAILABLE)

    def test_blocked_employee_cannot_borrow(self):
        self.service.set_employee_active(self.master.id, False)
        with self.assertRaises(BusinessRuleError):
            self.service.issue_tool(self.hammer.id, self.master.id)

    def test_active_limit_is_three(self):
        for i in range(3):
            tool = self.service.add_tool(f"Ключ {i}", f"K-000{i}", self.cat_id, 1)
            self.service.issue_tool(tool.id, self.master.id)
        with self.assertRaises(BusinessRuleError):
            self.service.issue_tool(self.hammer.id, self.master.id)

    def test_invalid_days_rejected(self):
        for bad in (0, 31, "abc"):
            with self.assertRaises(ValidationError):
                self.service.issue_tool(self.hammer.id, self.novice.id, bad)

    def test_return_restores_availability(self):
        issue = self.service.issue_tool(self.hammer.id, self.novice.id)
        self.today += timedelta(days=2)
        returned = self.service.return_tool(issue.id)
        self.assertEqual(returned.returned_on, self.today)
        self.assertEqual(self.service.get_tool(self.hammer.id).status, ToolStatus.AVAILABLE)

    def test_double_return_rejected(self):
        issue = self.service.issue_tool(self.hammer.id, self.novice.id)
        self.service.return_tool(issue.id)
        with self.assertRaises(BusinessRuleError):
            self.service.return_tool(issue.id)

    def test_overdue_detected(self):
        self.service.issue_tool(self.hammer.id, self.novice.id, 3)
        self.assertEqual(self.service.overdue_issues(), [])
        self.today += timedelta(days=4)
        self.assertEqual(len(self.service.overdue_issues()), 1)

    def test_check_access_lists_all_reasons(self):
        self.service.set_employee_active(self.novice.id, False)
        reasons = self.service.check_access(self.grinder.id, self.novice.id)
        self.assertEqual(len(reasons), 2)


class TestToolManagement(ServiceTestCase):
    def test_duplicate_inventory_number_rejected(self):
        with self.assertRaises(BusinessRuleError):
            self.service.add_tool("Інший", "T-0001", self.cat_id, 1)

    def test_unknown_category_rejected(self):
        with self.assertRaises(NotFoundError):
            self.service.add_tool("Інший", "T-0009", 999, 1)

    def test_manual_status_changes(self):
        tool = self.service.change_tool_status(self.hammer.id, ToolStatus.MAINTENANCE)
        self.assertEqual(tool.status, ToolStatus.MAINTENANCE)
        self.service.change_tool_status(self.hammer.id, ToolStatus.WRITTEN_OFF)
        with self.assertRaises(BusinessRuleError):
            self.service.change_tool_status(self.hammer.id, ToolStatus.AVAILABLE)

    def test_cannot_set_issued_manually(self):
        with self.assertRaises(BusinessRuleError):
            self.service.change_tool_status(self.hammer.id, ToolStatus.ISSUED)

    def test_cannot_change_status_of_issued_tool(self):
        self.service.issue_tool(self.hammer.id, self.novice.id)
        with self.assertRaises(BusinessRuleError):
            self.service.change_tool_status(self.hammer.id, ToolStatus.WRITTEN_OFF)

    def test_delete_rules(self):
        self.service.issue_tool(self.hammer.id, self.novice.id)
        with self.assertRaises(BusinessRuleError):  # виданий
            self.service.delete_tool(self.hammer.id)
        self.service.delete_tool(self.grinder.id)  # без історії — можна
        with self.assertRaises(NotFoundError):
            self.service.get_tool(self.grinder.id)

    def test_cannot_delete_tool_with_history(self):
        issue = self.service.issue_tool(self.hammer.id, self.novice.id)
        self.service.return_tool(issue.id)
        with self.assertRaises(BusinessRuleError):
            self.service.delete_tool(self.hammer.id)

    def test_employee_with_active_issue_cannot_be_blocked_or_deleted(self):
        self.service.issue_tool(self.hammer.id, self.novice.id)
        with self.assertRaises(BusinessRuleError):
            self.service.set_employee_active(self.novice.id, False)
        with self.assertRaises(BusinessRuleError):
            self.service.delete_employee(self.novice.id)

    def test_update_tool_keeps_status(self):
        updated = self.service.update_tool(self.hammer.id, name="Молоток 500г", required_level=2)
        self.assertEqual((updated.name, updated.required_level), ("Молоток 500г", 2))
        self.assertEqual(updated.status, ToolStatus.AVAILABLE)


class TestSearch(ServiceTestCase):
    def test_search_is_case_insensitive_for_cyrillic(self):
        self.assertEqual([t.name for t in self.service.search_tools("МОЛОТ")], ["Молоток"])
        self.assertEqual(len(self.service.search_employees("шевченко")), 1)

    def test_filter_by_status_and_sort(self):
        self.service.issue_tool(self.hammer.id, self.novice.id)
        issued = self.service.search_tools(status=ToolStatus.ISSUED)
        self.assertEqual([t.id for t in issued], [self.hammer.id])
        by_level = self.service.search_tools(sort_by="level", descending=True)
        self.assertEqual(by_level[0].required_level, 3)

    def test_sql_injection_in_search_is_harmless(self):
        self.assertEqual(self.service.search_tools("'; DROP TABLE tools; --"), [])
        self.assertEqual(len(self.service.search_tools()), 2)
        self.assertEqual(len(self.service.search_tools(sort_by="name; DROP TABLE tools")), 2)


class TestStrategyPattern(ServiceTestCase):
    def test_custom_rule_can_be_plugged_in(self):
        class NoToolsOnMonday(AccessRule):
            def check(self, ctx):
                return "понеділок — вихідний" if self.today.weekday() == 0 else None
            today = date(2026, 3, 9)  # понеділок

        service = WorkshopService(self.db, rules=[NoToolsOnMonday()], clock=lambda: self.today)
        with self.assertRaises(BusinessRuleError):
            service.issue_tool(self.hammer.id, self.novice.id)

    def test_limit_rule_is_configurable(self):
        service = WorkshopService(self.db, rules=[ActiveLimitRule(1)], clock=lambda: self.today)
        service.issue_tool(self.hammer.id, self.master.id)
        with self.assertRaises(BusinessRuleError):
            service.issue_tool(self.grinder.id, self.master.id)


if __name__ == "__main__":
    unittest.main()
