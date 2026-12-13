"""Personal Expense Tracker — command-line app backed by SQLite."""
from __future__ import annotations

import argparse
import csv
import sqlite3
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Optional

DEFAULT_DB = "expenses.db"
CATEGORIES = (
    "Food", "Transport", "Housing", "Utilities", "Health",
    "Education", "Shopping", "Entertainment", "Travel", "Other",
)


def connect_db(db_path: str = DEFAULT_DB) -> sqlite3.Connection:
    """Open the database and ensure the transactions table exists."""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("""
        CREATE TABLE IF NOT EXISTS expenses (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            amount_cents INTEGER NOT NULL CHECK(amount_cents > 0),
            category TEXT NOT NULL,
            description TEXT NOT NULL,
            expense_date TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
    """)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_expenses_date ON expenses(expense_date)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_expenses_category ON expenses(category)")
    conn.commit()
    return conn


def parse_amount(value: str) -> int:
    """Convert a positive amount to integer cents to avoid float rounding."""
    try:
        amount = Decimal(value.strip())
    except (InvalidOperation, AttributeError):
        raise ValueError("Amount must be a valid number, such as 125.50.")
    if not amount.is_finite() or amount <= 0:
        raise ValueError("Amount must be greater than zero.")
    cents = amount * 100
    if cents != cents.to_integral_value():
        raise ValueError("Amount can have at most two decimal places.")
    return int(cents)


def validate_date(value: str) -> str:
    try:
        return date.fromisoformat(value).isoformat()
    except (ValueError, TypeError):
        raise ValueError("Date must use YYYY-MM-DD format (for example, 2026-09-29).")


def add_expense(conn: sqlite3.Connection, amount: str, category: str,
                description: str, expense_date: str) -> int:
    cents = parse_amount(amount)
    category = category.strip().title()
    if not category:
        raise ValueError("Category cannot be empty.")
    description = description.strip()
    if not description:
        raise ValueError("Description cannot be empty.")
    normalized_date = validate_date(expense_date)
    cur = conn.execute(
        "INSERT INTO expenses (amount_cents, category, description, expense_date) VALUES (?, ?, ?, ?)",
        (cents, category, description, normalized_date),
    )
    conn.commit()
    return int(cur.lastrowid)


def list_expenses(conn: sqlite3.Connection, month: Optional[str] = None):
    query = "SELECT id, amount_cents, category, description, expense_date FROM expenses"
    params = ()
    if month:
        try:
            datetime.strptime(month, "%Y-%m")
        except ValueError:
            raise ValueError("Month must use YYYY-MM format (for example, 2026-09).")
        query += " WHERE substr(expense_date, 1, 7) = ?"
        params = (month,)
    query += " ORDER BY expense_date DESC, id DESC"
    return conn.execute(query, params).fetchall()


def delete_expense(conn: sqlite3.Connection, expense_id: int) -> bool:
    cur = conn.execute("DELETE FROM expenses WHERE id = ?", (expense_id,))
    conn.commit()
    return cur.rowcount > 0


def monthly_summary(conn: sqlite3.Connection, month: str):
    try:
        datetime.strptime(month, "%Y-%m")
    except ValueError:
        raise ValueError("Month must use YYYY-MM format (for example, 2026-09).")
    total = conn.execute(
        "SELECT COALESCE(SUM(amount_cents), 0) FROM expenses WHERE substr(expense_date, 1, 7) = ?",
        (month,),
    ).fetchone()[0]
    by_category = conn.execute("""
        SELECT category, SUM(amount_cents) AS total_cents, COUNT(*) AS count
        FROM expenses WHERE substr(expense_date, 1, 7) = ?
        GROUP BY category ORDER BY total_cents DESC
    """, (month,)).fetchall()
    return total, by_category


def export_csv(conn: sqlite3.Connection, output_path: str, month: Optional[str] = None) -> int:
    rows = list_expenses(conn, month)
    output = Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["ID", "Amount", "Category", "Description", "Date"])
        for row in rows:
            writer.writerow([
                row["id"], f'{row["amount_cents"] / 100:.2f}',
                row["category"], row["description"], row["expense_date"]
            ])
    return len(rows)


def money(cents: int) -> str:
    return f"{cents / 100:.2f}"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Track personal expenses in a local SQLite database."
    )
    parser.add_argument("--db", default=DEFAULT_DB, help=f"Database file (default: {DEFAULT_DB})")
    sub = parser.add_subparsers(dest="command", required=True)

    add = sub.add_parser("add", help="Add an expense")
    add.add_argument("--amount", required=True, help="Positive amount, e.g. 125.50")
    add.add_argument("--category", required=True, help="Expense category")
    add.add_argument("--description", required=True, help="Short description")
    add.add_argument("--date", default=date.today().isoformat(), help="Date YYYY-MM-DD (default: today)")

    listing = sub.add_parser("list", help="List expenses")
    listing.add_argument("--month", help="Filter by month YYYY-MM")

    delete = sub.add_parser("delete", help="Delete an expense by ID")
    delete.add_argument("--id", type=int, required=True)

    summary = sub.add_parser("summary", help="Show monthly totals")
    summary.add_argument("--month", default=date.today().strftime("%Y-%m"), help="Month YYYY-MM")

    export = sub.add_parser("export", help="Export expenses to CSV")
    export.add_argument("--output", default="expenses_export.csv", help="CSV output path")
    export.add_argument("--month", help="Filter by month YYYY-MM")
    return parser


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        with connect_db(args.db) as conn:
            if args.command == "add":
                expense_id = add_expense(conn, args.amount, args.category, args.description, args.date)
                print(f"Expense added successfully (ID: {expense_id}).")
            elif args.command == "list":
                rows = list_expenses(conn, args.month)
                if not rows:
                    print("No expenses found.")
                else:
                    print(f'{"ID":<5} {"Date":<12} {"Category":<16} {"Amount":>12}  Description')
                    print("-" * 75)
                    for row in rows:
                        print(f'{row["id"]:<5} {row["expense_date"]:<12} {row["category"]:<16} '
                              f'{money(row["amount_cents"]):>12}  {row["description"]}')
            elif args.command == "delete":
                if delete_expense(conn, args.id):
                    print(f"Expense {args.id} deleted.")
                else:
                    print(f"No expense found with ID {args.id}.")
                    return 1
            elif args.command == "summary":
                total, groups = monthly_summary(conn, args.month)
                print(f"Expense summary for {args.month}")
                print(f"Total: {money(total)}")
                if groups:
                    print("\nBy category:")
                    for row in groups:
                        print(f'  {row["category"]:<18} {money(row["total_cents"]):>12}  ({row["count"]} entries)')
                else:
                    print("No expenses recorded for this month.")
            elif args.command == "export":
                count = export_csv(conn, args.output, args.month)
                print(f"Exported {count} expense(s) to {args.output}.")
        return 0
    except (ValueError, sqlite3.Error, OSError) as exc:
        print(f"Error: {exc}")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
