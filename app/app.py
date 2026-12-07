import sqlite3
from pathlib import Path
from typing import Dict, List, Tuple

import pandas as pd
import streamlit as st

from evaluation.security_checks import validate_read_only_sql


st.set_page_config(
    page_title="Data Analyst – Text-to-SQL",
    page_icon="📊",
    layout="wide",
)


def list_databases(db_dir: Path) -> List[Path]:
    if not db_dir.exists():
        return []
    files: List[Path] = []
    for ext in ("*.sqlite", "*.db", "*.sqlite3"):
        files.extend(db_dir.glob(ext))
        files.extend(db_dir.glob(f"*/{ext}"))
    return sorted({p.resolve() for p in files})


def create_demo_database(db_dir: Path) -> Path:
    """Creates a lightweight read-only-ready sample SQLite DB for local testing and demo."""
    db_dir.mkdir(parents=True, exist_ok=True)
    demo_path = db_dir / "demo_sales.sqlite"
    if demo_path.exists():
        return demo_path

    conn = sqlite3.connect(demo_path)
    try:
        cur = conn.cursor()
        cur.executescript(
            """
            CREATE TABLE departments (
                dept_id INTEGER PRIMARY KEY,
                dept_name TEXT NOT NULL,
                region TEXT NOT NULL
            );

            CREATE TABLE sales (
                sale_id INTEGER PRIMARY KEY,
                dept_id INTEGER NOT NULL,
                product TEXT NOT NULL,
                revenue REAL NOT NULL,
                sale_date TEXT NOT NULL,
                FOREIGN KEY (dept_id) REFERENCES departments(dept_id)
            );

            INSERT INTO departments (dept_id, dept_name, region) VALUES
                (1, 'Enterprise Cloud', 'Riyadh'),
                (2, 'Data Analytics', 'Jeddah'),
                (3, 'AI Solutions', 'Madinah');

            INSERT INTO sales (sale_id, dept_id, product, revenue, sale_date) VALUES
                (101, 1, 'Cloud Suite', 45000.0, '2026-01-15'),
                (102, 2, 'BI Dashboard', 32000.0, '2026-02-10'),
                (103, 3, 'NLP Assistant', 68000.0, '2026-03-05'),
                (104, 3, 'Vision Pipeline', 54000.0, '2026-04-12'),
                (105, 1, 'Storage Pro', 29000.0, '2026-05-20');
            """
        )
        conn.commit()
    finally:
        conn.close()
    return demo_path


def get_database_schema(db_path: Path) -> Dict[str, List[Tuple[str, str]]]:
    schema: Dict[str, List[Tuple[str, str]]] = {}
    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    try:
        cur = conn.cursor()
        cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%';")
        tables = [row[0] for row in cur.fetchall()]
        for table in tables:
            cur.execute(f"PRAGMA table_info('{table}');")
            cols = [(row[1], row[2]) for row in cur.fetchall()]
            schema[table] = cols
    finally:
        conn.close()
    return schema


def format_schema_prompt(schema: Dict[str, List[Tuple[str, str]]]) -> str:
    lines = []
    for table, cols in schema.items():
        col_str = ", ".join(f"{name} ({dtype})" for name, dtype in cols)
        lines.append(f"Table {table}: {col_str}")
    return "\n".join(lines)


def run_readonly_query(db_path: Path, sql: str) -> Tuple[bool, pd.DataFrame, str]:
    is_safe, reason = validate_read_only_sql(sql)
    if not is_safe:
        return False, pd.DataFrame(), f"Blocked by security validation: {reason}"

    try:
        conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
        try:
            df = pd.read_sql_query(sql, conn)
            return True, df, ""
        finally:
            conn.close()
    except Exception as exc:
        return False, pd.DataFrame(), f"SQL execution error: {exc}"


@st.cache_resource(show_spinner=False)
def load_hf_pipeline(model_id: str):
    from transformers import pipeline

    return pipeline("text2text-generation", model=model_id)


def generate_sql(question: str, schema: Dict[str, List[Tuple[str, str]]], model_id: str) -> str:
    schema_text = format_schema_prompt(schema)
    if model_id.strip():
        pipe = load_hf_pipeline(model_id.strip())
        prompt = (
            "Translate the following natural language question into a valid, read-only SQLite SELECT query.\n"
            f"Database Schema:\n{schema_text}\n\n"
            f"Question: {question}\nSQL:"
        )
        output = pipe(prompt, max_new_tokens=256)
        generated = output[0].get("generated_text", "").strip()
        if "SQL:" in generated:
            generated = generated.split("SQL:")[-1].strip()
        return generated

    # Fallback rule-based / demo SQL when no Hugging Face model ID is provided yet
    q_lower = question.lower()
    if "revenue" in q_lower or "sales" in q_lower or "مبيعات" in q_lower or "إيراد" in q_lower:
        if "departments" in schema and "sales" in schema:
            return (
                "SELECT d.dept_name, d.region, SUM(s.revenue) AS total_revenue "
                "FROM sales s JOIN departments d ON s.dept_id = d.dept_id "
                "GROUP BY d.dept_id, d.dept_name, d.region "
                "ORDER BY total_revenue DESC;"
            )
    first_table = next(iter(schema.keys()), None)
    if first_table:
        return f"SELECT * FROM {first_table} LIMIT 20;"
    return "SELECT name FROM sqlite_master WHERE type='table';"


def main() -> None:
    if "query_history" not in st.session_state:
        st.session_state.query_history = []

    st.title("📊 Data Analyst – Text-to-SQL System")
    st.caption("Natural-language analytical assistant with strict read-only SQLite execution.")

    db_dir = Path("data/databases")
    available_dbs = list_databases(db_dir)

    with st.sidebar:
        st.header("1. Database Selection")
        if not available_dbs:
            st.info("No SQLite databases found in `data/databases/` yet.")
            if st.button("Create Demo SQLite Database"):
                created = create_demo_database(db_dir)
                st.success(f"Created `{created.name}`")
                st.rerun()

        available_dbs = list_databases(db_dir)
        selected_db = None
        if available_dbs:
            db_map = {p.stem: p for p in available_dbs}
            selected_name = st.selectbox("Active Database (`db_id`)", list(db_map.keys()))
            selected_db = db_map[selected_name]

        st.header("2. Model Configuration")
        model_id = st.text_input(
            "Hugging Face Model ID (optional)",
            value="",
            placeholder="e.g. username/text2sql-lora-model",
            help="Leave empty to use built-in demo SQL generation or manual SQL mode.",
        )
        allow_edit = st.checkbox("Allow manual SQL review/edit before execution", value=True)

        if selected_db and selected_db.exists():
            st.header("3. Database Schema")
            try:
                schema = get_database_schema(selected_db)
                for tbl, cols in schema.items():
                    with st.expander(f"Table: `{tbl}`", expanded=False):
                        for col_name, col_type in cols:
                            st.markdown(f"- `{col_name}` ({col_type})")
            except Exception as exc:
                st.error(f"Could not read schema: {exc}")
                schema = {}
        else:
            schema = {}

    col_left, col_right = st.columns([2, 1])
    with col_left:
        question = st.text_area(
            "Analytical Question",
            placeholder="Example: Show total revenue by department ordered from highest to lowest.",
            height=110,
        )
    with col_right:
        st.markdown("**Quick Sample Questions**")
        st.markdown("- Show total revenue by department.")
        st.markdown("- List all records from the first table.")
        st.markdown("- Test security block: `DROP TABLE sales;`")

    if st.button("Generate & Execute SQL", type="primary"):
        if not selected_db or not selected_db.exists():
            st.error("Please select or create a SQLite database in the sidebar first.")
            return
        if not question.strip():
            st.error("Please enter a question first.")
            return

        with st.spinner("Generating SQL query..."):
            try:
                generated_sql = generate_sql(question, schema, model_id)
            except Exception as exc:
                st.error(f"Model inference error: {exc}")
                return

        st.session_state["last_generated_sql"] = generated_sql
        st.session_state["last_question"] = question

    if "last_generated_sql" in st.session_state and selected_db and selected_db.exists():
        st.subheader("Generated SQL & Safety Verification")
        if allow_edit:
            sql_to_run = st.text_area(
                "SQL Query (Editable)",
                value=st.session_state["last_generated_sql"],
                height=110,
            )
        else:
            sql_to_run = st.session_state["last_generated_sql"]
            st.code(sql_to_run, language="sql")

        is_safe, safety_msg = validate_read_only_sql(sql_to_run)
        if is_safe:
            st.success(f"Security Check Passed: {safety_msg} (Read-Only SELECT)")
        else:
            st.error(f"Security Check Blocked: {safety_msg}")

        if st.button("Run Validated Query"):
            ok, df, err = run_readonly_query(selected_db, sql_to_run)
            if not ok:
                st.error(err)
            else:
                st.success(f"Query executed successfully ({len(df)} rows returned).")
                st.dataframe(df, use_container_width=True)

                csv_bytes = df.to_csv(index=False).encode("utf-8")
                st.download_button(
                    label="Download Results (CSV)",
                    data=csv_bytes,
                    file_name=f"{selected_db.stem}_query_results.csv",
                    mime="text/csv",
                )

                st.session_state.query_history.insert(
                    0,
                    {
                        "database": selected_db.stem,
                        "question": st.session_state.get("last_question", ""),
                        "sql": sql_to_run,
                        "rows": len(df),
                    },
                )

    if st.session_state.query_history:
        st.divider()
        st.subheader("Session Query History")
        st.dataframe(pd.DataFrame(st.session_state.query_history), use_container_width=True)


if __name__ == "__main__":
    main()
