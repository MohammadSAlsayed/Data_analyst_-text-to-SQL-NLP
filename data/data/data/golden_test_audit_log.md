# Golden Test Audit & Freeze Log

## 1. Metadata & Freeze Status
- **Project:** Data Analyst – Text-to-SQL (NLP Course Project)
- **Reviewer:** Mohammad Al-Sayyid (Independent Reviewer)
- **Dataset Author:** Sultan Al-Mutairi
- **Status:** `PENDING_DATASET_UPLOAD` (Update to `FROZEN` after verification passes)
- **Target Golden Test Size:** 100 examples across 5 SQLite databases
- **Pre-Training Freeze Commit SHA:** `<RECORD_COMMIT_SHA_HERE>`
- **Freeze Date:** `<YYYY-MM-DD>`

---

## 2. Automated Verification Summary (`data/verify_golden_test.py`)
- **Total Records Checked:** `0 / 100`
- **Passed Read-Only Execution:** `0`
- **Failed / Syntax or Schema Errors:** `0`
- **Duplicate Questions Found:** `0`
- **Verification Report Path:** `results/golden_test_verification.json`

---

## 3. Manual Audit Checklist
- [ ] All 5 SQLite databases are present and accessible in read-only mode.
- [ ] Every question clearly maps to valid tables and columns in its target `db_id`.
- [ ] All `gold_sql` queries execute without errors and return the intended result set.
- [ ] Zero data leakage between training split and the 100 Golden Test examples.
- [ ] Balanced coverage across query difficulty levels (Simple `SELECT`, `WHERE`, `JOIN`, `GROUP BY` / `HAVING`, `ORDER BY`, Subqueries).
- [ ] Final commit SHA recorded in `README.md` before final model training begins.

---

## 4. Revision & Corrections Log

| Item # | `db_id` | Issue Type | Original Issue | Action Taken | Status |
| :--- | :--- | :--- | :--- | :--- | :--- |
| — | — | — | Awaiting Golden Test upload | — | Pending |
