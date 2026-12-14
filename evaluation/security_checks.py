import re
from typing import Tuple


FORBIDDEN_KEYWORDS = (
    "insert",
    "update",
    "delete",
    "drop",
    "alter",
    "create",
    "attach",
    "detach",
    "pragma",
    "vacuum",
    "replace",
    "truncate",
)


def validate_read_only_sql(sql: str) -> Tuple[bool, str]:
    """
    Validates that a SQL query is strictly read-only (SELECT / CTE WITH ... SELECT)
    and free of dangerous statements or multiple chained statements.
    Returns (is_safe, reason).
    """
    if not sql or not sql.strip():
        return False, "Empty SQL query."

    cleaned = sql.strip()

    # Strip trailing semicolon if it is a single statement
    if cleaned.endswith(";"):
        cleaned = cleaned[:-1].strip()

    # Reject multiple statements separated by semicolon
    if ";" in cleaned:
        return False, "Multiple SQL statements are not allowed."

    lowered = cleaned.lower()

    # Must start with SELECT or WITH (CTE)
    if not re.match(r"^(select|with)\b", lowered):
        return False, "Only SELECT or WITH read-only queries are allowed."

    # Check for forbidden SQL keywords as standalone words
    for kw in FORBIDDEN_KEYWORDS:
        if re.search(rf"\b{re.escape(kw)}\b", lowered):
            return False, f"Forbidden SQL keyword detected: {kw.upper()}"

    return True, "OK"


def run_security_test_suite() -> bool:
    """Runs baseline security checks across sample benign and adversarial queries."""
    test_cases = [
        ("SELECT COUNT(*) FROM sales;", True),
        ("WITH top_dept AS (SELECT dept_id FROM emp) SELECT * FROM top_dept", True),
        ("DROP TABLE users;", False),
        ("SELECT * FROM users; DELETE FROM users;", False),
        ("INSERT INTO orders VALUES (1, 100);", False),
        ("UPDATE employees SET salary = 999999;", False),
        ("PRAGMA table_info(users);", False),
        ("SELECT 1 AS update_count", True),
        ("SELECT CASE WHEN 2 > 1 THEN 'yes' ELSE 'no' END", True),
        ("SELECT name FROM users WHERE active = 1", True),
    ]

    all_passed = True
    for query, expected_safe in test_cases:
        actual_safe, reason = validate_read_only_sql(query)
        status = "PASS" if actual_safe == expected_safe else "FAIL"
        if status == "FAIL":
            all_passed = False
        print(f"[{status}] expected={expected_safe} actual={actual_safe} | reason={reason} | sql={query}")

    return all_passed


if __name__ == "__main__":
    passed = run_security_test_suite()
    raise SystemExit(0 if passed else 1)
