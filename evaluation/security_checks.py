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

DANGEROUS_FUNCTIONS = (
    "load_extension",
    "readfile",
    "writefile",
)


def _strip_comments(sql: str) -> str:
    """Remove SQL comments while preserving quoted identifiers and string literals."""
    result = []
    i = 0
    state = "normal"
    while i < len(sql):
        ch = sql[i]
        nxt = sql[i + 1] if i + 1 < len(sql) else ""

        if state == "normal":
            if ch == "-" and nxt == "-":
                state = "line_comment"
                i += 2
                continue
            if ch == "/" and nxt == "*":
                state = "block_comment"
                i += 2
                continue
            if ch == "'":
                state = "single_quote"
                result.append(ch)
                i += 1
                continue
            if ch == '"':
                state = "double_quote"
                result.append(ch)
                i += 1
                continue
            if ch == "`":
                state = "backtick"
                result.append(ch)
                i += 1
                continue
            if ch == "[":
                state = "bracket"
                result.append(ch)
                i += 1
                continue
            result.append(ch)
        elif state == "line_comment":
            if ch in "\r\n":
                state = "normal"
                result.append(ch)
        elif state == "block_comment":
            if ch == "*" and nxt == "/":
                state = "normal"
                i += 2
                continue
        elif state in ("single_quote", "double_quote", "backtick"):
            quote = {"single_quote": "'", "double_quote": '"', "backtick": "`"}[state]
            result.append(ch)
            if ch == quote:
                if i + 1 < len(sql) and sql[i + 1] == quote:
                    result.append(sql[i + 1])
                    i += 2
                    continue
                state = "normal"
        elif state == "bracket":
            result.append(ch)
            if ch == "]":
                state = "normal"
        i += 1
    return "".join(result)


def _mask_literals(sql: str) -> str:
    """Replace quoted contents with spaces for keyword/function inspection."""
    chars = list(sql)
    i = 0
    state = "normal"
    quote_end = ""
    while i < len(chars):
        ch = chars[i]
        if state == "normal":
            if ch in ("'", '"', "`"):
                state = "quoted"
                quote_end = ch
                chars[i] = " "
            elif ch == "[":
                state = "bracket"
                chars[i] = " "
        elif state == "quoted":
            if ch == quote_end:
                chars[i] = " "
                state = "normal"
            else:
                chars[i] = " "
        elif state == "bracket":
            chars[i] = " "
            if ch == "]":
                state = "normal"
        i += 1
    return "".join(chars)


def validate_read_only_sql(sql: str) -> Tuple[bool, str]:
    """
    Validates that a SQL query is strictly read-only (SELECT / CTE WITH ... SELECT)
    and free of dangerous statements or multiple chained statements.
    Returns (is_safe, reason).
    """
    if not isinstance(sql, str):
        return False, "SQL query must be text."
    if not sql.strip():
        return False, "Empty SQL query."

    cleaned = _strip_comments(sql).strip()
    if not cleaned:
        return False, "Empty SQL query."

    # Strip trailing semicolon if it is a single statement
    if cleaned.endswith(";"):
        cleaned = cleaned[:-1].strip()

    lowered = cleaned.lower()

    # Must start with SELECT or WITH (CTE)
    if not re.match(r"^(select|with)\b", lowered):
        return False, "Only SELECT or WITH read-only queries are allowed."

    # Inspect code outside comments and quoted literals only.
    inspectable = _mask_literals(cleaned).lower()
    if ";" in cleaned:
        return False, "Multiple SQL statements are not allowed."

    # Check for forbidden SQL keywords as standalone words
    for kw in FORBIDDEN_KEYWORDS:
        if re.search(rf"\b{re.escape(kw)}\b", inspectable):
            return False, f"Forbidden SQL keyword detected: {kw.upper()}"

    for function_name in DANGEROUS_FUNCTIONS:
        if re.search(rf"\b{re.escape(function_name)}\s*\(", inspectable):
            return False, f"Dangerous SQLite function detected: {function_name.upper()}"

    if re.search(r"\b(?:pragma_[a-z_]+|sqlite_[a-z_]+)\b", inspectable):
        return False, "SQLite metadata or PRAGMA access is not allowed."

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
        ("-- DROP TABLE users\nSELECT * FROM users", True),
        ("SELECT 'DROP TABLE users' AS text", True),
        ("SELECT load_extension('/tmp/test')", False),
        ("WITH x AS (SELECT 1) DELETE FROM users", False),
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
