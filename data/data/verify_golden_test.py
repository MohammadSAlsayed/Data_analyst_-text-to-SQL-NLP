import argparse
import json
import sqlite3
from pathlib import Path
import pandas as pd


def load_records(input_path: Path):
    if not input_path.exists():
        raise FileNotFoundError(f"Golden test file not found: {input_path}")

    if input_path.suffix == ".jsonl":
        records = []
        with input_path.open("r", encoding="utf-8") as f:
            for idx, line in enumerate(f, start=1):
                line = line.strip()
                if not line:
                    continue
                try:
                    records.append((idx, json.loads(line)))
                except json.JSONDecodeError as exc:
                    raise ValueError(f"Invalid JSON at line {idx}: {exc}") from exc
        return records

    if input_path.suffix == ".json":
        with input_path.open("r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, list):
            raise ValueError("JSON file must contain a list of records.")
        return list(enumerate(data, start=1))

    if input_path.suffix == ".csv":
        df = pd.read_csv(input_path)
        return list(enumerate(df.to_dict(orient="records"), start=1))

    raise ValueError(f"Unsupported file format: {input_path.suffix}")


def is_read_only_sql(sql: str) -> bool:
    normalized = sql.strip().lower()
    if not normalized:
        return False
    forbidden = ("insert ", "update ", "delete ", "drop ", "alter ", "create ", "attach ", "pragma ")
    return not any(normalized.startswith(cmd) or f";{cmd}" in normalized for cmd in forbidden)


def find_db_path(db_dir: Path, db_id: str) -> Path:
    candidates = [
        db_dir / f"{db_id}.sqlite",
        db_dir / f"{db_id}.db",
        db_dir / f"{db_id}.sqlite3",
        db_dir / db_id / f"{db_id}.sqlite",
        db_dir / db_id / f"{db_id}.db",
    ]
    for candidate in candidates:
        if candidate.exists():
            return candidate
    raise FileNotFoundError(f"Database file not found for db_id='{db_id}' in {db_dir}")


def verify_golden_test(golden_path: Path, db_dir: Path, report_path: Path):
    records = load_records(golden_path)
    if not records:
        raise ValueError("Golden test contains zero records.")

    required_fields = {"question", "db_id", "gold_sql"}
    errors = []
    passed = 0
    seen_questions = set()

    for line_num, item in records:
        missing = required_fields - set(item.keys())
        if missing:
            errors.append(f"Row {line_num}: missing fields {sorted(missing)}")
            continue

        question = str(item["question"]).strip()
        db_id = str(item["db_id"]).strip()
        gold_sql = str(item["gold_sql"]).strip()

        if not question or not db_id or not gold_sql:
            errors.append(f"Row {line_num}: empty required field (question/db_id/gold_sql)")
            continue

        if question in seen_questions:
            errors.append(f"Row {line_num}: duplicate question -> {question[:80]}")
        seen_questions.add(question)

        if not is_read_only_sql(gold_sql):
            errors.append(f"Row {line_num} ({db_id}): non-read-only SQL detected")
            continue

        try:
            db_path = find_db_path(db_dir, db_id)
            conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
            try:
                cursor = conn.cursor()
                cursor.execute(gold_sql)
                cursor.fetchall()
            finally:
                conn.close()
            passed += 1
        except Exception as exc:
            errors.append(f"Row {line_num} ({db_id}): SQL execution error -> {exc}")

    summary = {
        "total_records": len(records),
        "passed": passed,
        "failed": len(errors),
        "errors": errors,
    }

    report_path.parent.mkdir(parents=True, exist_ok=True)
    with report_path.open("w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)

    print(f"Total records : {len(records)}")
    print(f"Passed        : {passed}")
    print(f"Failed        : {len(errors)}")
    print(f"Report saved  : {report_path}")

    if errors:
        print("\nErrors found:")
        for err in errors[:20]:
            print(f" - {err}")
        raise SystemExit(1)


def main():
    parser = argparse.ArgumentParser(description="Verify Golden Test records against SQLite databases.")
    parser.add_argument("--golden", type=Path, default=Path("data/golden_test.jsonl"), help="Path to golden test file (.jsonl, .json, .csv)")
    parser.add_argument("--db-dir", type=Path, default=Path("data/databases"), help="Directory containing SQLite databases")
    parser.add_argument("--report", type=Path, default=Path("results/golden_test_verification.json"), help="Output JSON report path")
    args = parser.parse_args()

    verify_golden_test(args.golden, args.db_dir, args.report)


if __name__ == "__main__":
    main()
