import tempfile
import unittest
from pathlib import Path

from expense_tracker import (
    add_expense, connect_db, delete_expense, list_expenses,
    monthly_summary, parse_amount, validate_date,
)


class ExpenseTrackerTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = str(Path(self.temp_dir.name) / "test.db")
        self.conn = connect_db(self.db_path)

    def tearDown(self):
        self.conn.close()
        self.temp_dir.cleanup()

    def test_parse_amount_to_cents(self):
        self.assertEqual(parse_amount("12.34"), 1234)

    def test_reject_invalid_amount(self):
        for value in ("0", "-3", "abc", "1.999"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                parse_amount(value)

    def test_validate_date(self):
        self.assertEqual(validate_date("2026-09-29"), "2026-09-29")
        with self.assertRaises(ValueError):
            validate_date("29-09-2026")

    def test_add_and_list_expense(self):
        expense_id = add_expense(self.conn, "50.25", "food", "Lunch", "2026-09-29")
        rows = list_expenses(self.conn)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["id"], expense_id)
        self.assertEqual(rows[0]["amount_cents"], 5025)
        self.assertEqual(rows[0]["category"], "Food")

    def test_monthly_summary(self):
        add_expense(self.conn, "10.00", "Food", "Breakfast", "2026-09-01")
        add_expense(self.conn, "25.50", "Transport", "Bus", "2026-09-02")
        add_expense(self.conn, "5.00", "Food", "Tea", "2026-08-31")
        total, groups = monthly_summary(self.conn, "2026-09")
        self.assertEqual(total, 3550)
        self.assertEqual(len(groups), 2)

    def test_delete_expense(self):
        expense_id = add_expense(self.conn, "8.00", "Other", "Notebook", "2026-09-29")
        self.assertTrue(delete_expense(self.conn, expense_id))
        self.assertFalse(delete_expense(self.conn, expense_id))
        self.assertEqual(list_expenses(self.conn), [])


if __name__ == "__main__":
    unittest.main()
