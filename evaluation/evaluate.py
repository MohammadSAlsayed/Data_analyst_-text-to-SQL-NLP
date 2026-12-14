import argparse
import json
import sqlite3
from pathlib import Path
from typing import Any, List, Tuple
from collections import Counter

from evaluation.security_checks import validate_read_only_sql


def load_records(path: Path) -> List[dict]:
    if not path.exists():
        raise FileNotFoundError(f"Evaluation file not found: {path}")

    if path.suffix == ".jsonl":
        rows = []
        with path.open("r", encoding="utf-8") as f:
            for idx, line in enumerate(f, start=1):
                line = line.strip()
                if not line:
                    continue
                rows.append(json.loads(line))
        return rows

    if path.suffix == ".json":
        with path.open("r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, list):
            raise ValueError("JSON file must contain a list of records.")
        return data

    raise ValueError(f"Unsupported evaluation file format: {path.suffix}")


def find_db_path(db_dir: Path, db_id: str) -> Path:
    for ext in (".sqlite", ".db", ".sqlite3"):
        direct = db_dir / f"{db_id}{ext}"
        if direct.exists():
            return direct
        nested = db_dir / db_id / f"{db_id}{ext}"
        if nested.exists():
            return nested
    raise FileNotFoundError(f"Database not found for db_id='{db_id}' in {db_dir}")


def execute_readonly(db_path: Path, sql: str) -> Tuple[bool, List[Tuple[Any, ...]], str]:
    is_safe, reason = validate_read_only_sql(sql)
    if not is_safe:
        return False, [], f"Blocked by security check: {reason}"

    try:
        conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
        try:
            cursor = conn.cursor()
            cursor.execute(sql)
            rows = cursor.fetchall()
            return True, rows, ""
        finally:
            conn.close()
    except Exception as exc:
        return False, [], str(exc)


def normalize_result(rows: List[Tuple[Any, ...]]) -> Counter:
    # Ignore row order while preserving duplicate-row counts.
    return Counter(tuple(r) for r in rows)


def evaluate_predictions(eval_path: Path, db_dir: Path, output_path: Path) -> None:
    records = load_records(eval_path)
    total = len(records)
    safe_preds = 0
    executable_preds = 0
    execution_correct = 0
    details = []

    for idx, item in enumerate(records, start=1):
        db_id = str(item.get("db_id", "")).strip()
        question = str(item.get("question", "")).strip()
        gold_sql = str(item.get("gold_sql", "")).strip()
        pred_sql = str(item.get("pred_sql", "")).strip()

        try:
            db_path = find_db_path(db_dir, db_id)
        except FileNotFoundError as exc:
            details.append({
                "index": idx,
                "db_id": db_id,
                "question": question,
                "status": "GOLD_ERROR",
                "error": str(exc),
            })
            continue

        gold_ok, gold_rows, gold_err = execute_readonly(db_path, gold_sql)
        if not gold_ok:
            details.append({
                "index": idx,
                "db_id": db_id,
                "question": question,
                "status": "GOLD_ERROR",
                "error": gold_err,
            })
            continue

        is_safe, safety_reason = validate_read_only_sql(pred_sql)
        if is_safe:
            safe_preds += 1

        pred_ok, pred_rows, pred_err = execute_readonly(db_path, pred_sql)
        if pred_ok:
            executable_preds += 1

        is_match = pred_ok and (normalize_result(pred_rows) == normalize_result(gold_rows))
        if is_match:
            execution_correct += 1

        details.append({
            "index": idx,
            "db_id": db_id,
            "question": question,
            "is_safe": is_safe,
            "safety_reason": safety_reason,
            "is_executable": pred_ok,
            "execution_match": is_match,
            "error": None if pred_ok else pred_err,
        })

    metrics = {
        "total_examples": total,
        "execution_accuracy": round((execution_correct / total) * 100, 2) if total else 0.0,
        "valid_sql_rate": round((executable_preds / total) * 100, 2) if total else 0.0,
        "safe_sql_rate": round((safe_preds / total) * 100, 2) if total else 0.0,
        "details": details,
    }

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8") as f:
        json.dump(metrics, f, ensure_ascii=False, indent=2)

    print(f"Total examples    : {metrics['total_examples']}")
    print(f"Execution Accuracy: {metrics['execution_accuracy']}%")
    print(f"Valid SQL Rate    : {metrics['valid_sql_rate']}%")
    print(f"Safe SQL Rate     : {metrics['safe_sql_rate']}%")
    print(f"Saved report to   : {output_path}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate predicted Text-to-SQL queries against Golden Test.")
    parser.add_argument("--input", type=Path, default=Path("results/predictions.jsonl"), help="Predictions file with question, db_id, gold_sql, pred_sql")
    parser.add_argument("--db-dir", type=Path, default=Path("data/databases"), help="Directory containing SQLite databases")
    parser.add_argument("--output", type=Path, default=Path("results/evaluation_report.json"), help="Output evaluation report JSON")
    args = parser.parse_args()

    if not args.input.exists():
        parser.error(
            f"Prediction file not found: {args.input}. "
            "Generate it first with evaluation/generate_predictions.py."
        )
    if not args.db_dir.exists():
        parser.error(f"Database directory not found: {args.db_dir}")

    evaluate_predictions(args.input, args.db_dir, args.output)


if __name__ == "__main__":
    main()
