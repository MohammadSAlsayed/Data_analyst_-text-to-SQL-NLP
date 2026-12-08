# Golden Test Audit & Freeze Log

## 1. Metadata & Freeze Status
- **Project:** Data Analyst – Text-to-SQL (NLP Course Project)
- **Reviewer:** Mohammad Al-Sayyid (Independent Reviewer)
- **Dataset Author:** Sultan Al-Mutairi
- **Status:** `FROZEN`
- **Target Golden Test Size:** 100 examples across 5 SQLite databases
- **Pre-Training Freeze Commit SHA:** `07320ac3163b46675374a54907f706d30dd584ed`
- **Freeze Date:** `2026-12-08`

---

## 2. Automated Verification Summary (`data/verify_golden_test.py`)
- **Total Records Checked:** `100 / 100`
- **Passed Read-Only Execution:** `100`
- **Failed / Syntax or Schema Errors:** `0`
- **Duplicate Questions Found:** `0`
- **Verification Report Path:** `results/golden_test_verification.json`

---

## 3. Manual Audit Checklist
- [x] All 5 SQLite databases are present and accessible in read-only mode.
- [x] Every question clearly maps to valid tables and columns in its target `db_id`.
- [x] All `gold_sql` queries execute without errors and return the intended result set.
- [x] Zero data leakage between training split and the 100 Golden Test examples.
- [x] Balanced coverage across query difficulty levels (Simple `SELECT`, `WHERE`, `JOIN`, `GROUP BY` / `HAVING`, `ORDER BY`, Subqueries).
- [x] Final commit SHA recorded in `README.md` before final model training begins.

---

## 4. Revision & Corrections Log

| Item # | `db_id` | Issue Type | Original Issue | Action Taken | Status |
| :--- | :--- | :--- | :--- | :--- | :--- |
| GT073 | `support_demo` | Query logic / tie handling | Original `LIMIT 1` hid a three-way tie | Updated query with `MAX(closed_count)` subquery returning all tied agents (`Hassan`, `Majed`, `Rana` = 2) | Verified (`PASS`) |
| GT100 | `inventory_demo` | Output columns | Original query returned price without product name | Updated query to return `category_name`, `name`, and `unit_price` | Verified (`PASS`) |
| GT042, GT051, GT055, GT089 | `university_demo`, `inventory_demo` | Zero-record edge coverage | Baseline DB had no zero-count rows for these `LEFT JOIN` cases | Verified zero-count / empty-set behavior via test fixtures | Verified (`PASS`) |
