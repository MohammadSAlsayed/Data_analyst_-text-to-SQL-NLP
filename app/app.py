import re
import sqlite3
from pathlib import Path
from typing import Dict, List, Tuple

import pandas as pd
import streamlit as st
import torch
from peft import PeftModel
from transformers import AutoModelForCausalLM, AutoTokenizer

from evaluation.security_checks import validate_read_only_sql

BASE_MODEL_ID = "Qwen/Qwen2.5-Coder-3B-Instruct"
ADAPTER_MODEL_ID = "AliAlzubaidi/Qwen2.5-Coder-3B-Text2SQL-QLoRA"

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
            escaped_table = table.replace('"', '""')
            cur.execute(f'PRAGMA table_info("{escaped_table}");')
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


def clean_sql_output(raw_text: str) -> str:
    cleaned = raw_text.strip()
    match = re.search(r"```(?:sql)?\s*(.*?)\s*```", cleaned, re.DOTALL | re.IGNORECASE)
    if match:
        cleaned = match.group(1).strip()
    return cleaned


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
def load_qwen_qlora_model(adapter_id: str):
    use_cuda = torch.cuda.is_available()
    dtype = torch.float16 if use_cuda else torch.float32

    tokenizer = AutoTokenizer.from_pretrained(BASE_MODEL_ID)
    base_model = AutoModelForCausalLM.from_pretrained(
        BASE_MODEL_ID,
        torch_dtype=dtype,
        device_map="auto" if use_cuda else None,
        low_cpu_mem_usage=True,
    )
    if not use_cuda:
        base_model = base_model.to("cpu")

    model = PeftModel.from_pretrained(base_model, adapter_id)
    model.eval()
    return tokenizer, model


def generate_sql_chatml(
    question: str,
    schema: Dict[str, List[Tuple[str, str]]],
    adapter_id: str,
    previous_sql: str = "",
    error_feedback: str = "",
) -> str:
    schema_text = format_schema_prompt(schema)

    if not adapter_id.strip():
        q_lower = question.lower()
        if ("revenue" in q_lower or "sales" in q_lower or "مبيعات" in q_lower or "إيراد" in q_lower) and (
            "departments" in schema and "sales" in schema
        ):
            return (
                "SELECT d.dept_name, d.region, SUM(s.revenue) AS total_revenue "
                "FROM sales s JOIN departments d ON s.dept_id = d.dept_id "
                "GROUP BY d.dept_id, d.dept_name, d.region "
                "ORDER BY total_revenue DESC;"
            )
        first_table = next(iter(schema.keys()), None)
        return f"SELECT * FROM {first_table} LIMIT 20;" if first_table else "SELECT 1;"

    tokenizer, model = load_qwen_qlora_model(adapter_id.strip())

    system_prompt = (
        "You are an expert SQLite data analyst. Generate a single valid, read-only SQLite SELECT query "
        "based on the provided database schema. Output only the SQL query without explanations."
    )

    user_prompt = f"Database Schema:\n{schema_text}\n\nQuestion: {question}"
    if previous_sql and error_feedback:
        user_prompt += (
            f"\n\nYour previous SQL query failed:\n{previous_sql}\n"
            f"Error message: {error_feedback}\n"
            "Fix the SQL query so it executes cleanly in SQLite."
        )

    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt},
    ]

    prompt_text = tokenizer.apply_chat_template(
        messages,
        tokenize=False,
        add_generation_prompt=True,
    )

    inputs = tokenizer([prompt_text], return_tensors="pt").to(model.device)
    with torch.no_grad():
        generated_ids = model.generate(
            **inputs,
            max_new_tokens=256,
            do_sample=False,
            pad_token_id=tokenizer.eos_token_id,
        )

    new_tokens = generated_ids[0][inputs.input_ids.shape[1] :]
    raw_output = tokenizer.decode(new_tokens, skip_special_tokens=True)
    return clean_sql_output(raw_output)


def render_auto_chart(df: pd.DataFrame) -> None:
    if df.empty or len(df) < 2:
        return

    numeric_cols = df.select_dtypes(include=["number"]).columns.tolist()
    non_numeric_cols = [c for c in df.columns if c not in numeric_cols]

    if not numeric_cols:
        return

    st.subheader("📈 Data Visualization")
    col1, col2, col3 = st.columns(3)
    with col1:
        chart_type = st.selectbox("Chart Type", ["Bar Chart", "Line Chart", "Area Chart"])
    with col2:
        x_col = st.selectbox("X-Axis (Category / Date)", non_numeric_cols if non_numeric_cols else df.columns.tolist())
    with col3:
        y_col = st.selectbox("Y-Axis (Metric)", numeric_cols)

    chart_df = df[[x_col, y_col]].dropna().set_index(x_col)
    if chart_type == "Bar Chart":
        st.bar_chart(chart_df)
    elif chart_type == "Line Chart":
        st.line_chart(chart_df)
    else:
        st.area_chart(chart_df)

def main() -> None:
    if "query_history" not in st.session_state:
        st.session_state.query_history = []

    st.title("📊 Data Analyst – Text-to-SQL System")
    st.caption("Powered by Qwen2.5-Coder-3B + QLoRA Adapter with ChatML & Auto-Retry.")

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

        st.header("2. Model & Retry Settings")
        adapter_id = st.text_input(
            "QLoRA Adapter ID",
            value=ADAPTER_MODEL_ID,
            help="Ali's fine-tuned QLoRA adapter on Hugging Face.",
        )
        max_retries = st.slider("Auto-Retry Attempts on SQL Error", min_value=0, max_value=3, value=1)
        allow_edit = st.checkbox("Allow manual SQL review/edit before execution", value=True)

        device_label = "GPU (CUDA)" if torch.cuda.is_available() else "CPU (Intel/Host)"
        st.info(f"Running on: **{device_label}**")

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
        st.markdown("- Which product generated the highest revenue?")
        st.markdown("- Test security block: `DROP TABLE sales;`")

    if st.button("Generate & Execute SQL", type="primary"):
        if not selected_db or not selected_db.exists():
            st.error("Please select or create a SQLite database in the sidebar first.")
            return
        if not question.strip():
            st.error("Please enter a question first.")
            return

        current_sql = ""
        last_error = ""
        success = False
        final_df = pd.DataFrame()

        for attempt in range(max_retries + 1):
            spinner_msg = (
                "Generating SQL with Qwen2.5-Coder QLoRA..."
                if attempt == 0
                else f"SQL Error detected. Auto-retrying ({attempt}/{max_retries})..."
            )
            with st.spinner(spinner_msg):
                try:
                    current_sql = generate_sql_chatml(
                        question=question,
                        schema=schema,
                        adapter_id=adapter_id,
                        previous_sql=current_sql,
                        error_feedback=last_error,
                    )
                except Exception as exc:
                    st.error(f"Model inference error: {exc}")
                    return

            is_safe, safety_msg = validate_read_only_sql(current_sql)
            if not is_safe:
                last_error = f"Blocked by security validation: {safety_msg}"
                break

            ok, df, err = run_readonly_query(selected_db, current_sql)
            if ok:
                success = True
                final_df = df
                break
            last_error = err

        st.session_state["last_generated_sql"] = current_sql
        st.session_state["last_question"] = question
        st.session_state["last_exec_success"] = success
        st.session_state["last_exec_error"] = last_error
        st.session_state["last_df"] = final_df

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

        run_manual = st.button("Re-Run Edited Query")
        if run_manual:
            ok, df, err = run_readonly_query(selected_db, sql_to_run)
            st.session_state["last_exec_success"] = ok
            st.session_state["last_exec_error"] = err
            st.session_state["last_df"] = df

        if st.session_state.get("last_exec_success"):
            df = st.session_state["last_df"]
            st.success(f"Query executed successfully ({len(df)} rows returned).")
            st.dataframe(df, use_container_width=True)

            render_auto_chart(df)

            csv_bytes = df.to_csv(index=False).encode("utf-8")
            st.download_button(
                label="Download Results (CSV)",
                data=csv_bytes,
                file_name=f"{selected_db.stem}_query_results.csv",
                mime="text/csv",
            )

            if not st.session_state.query_history or st.session_state.query_history[0]["sql"] != sql_to_run:
                st.session_state.query_history.insert(
                    0,
                    {
                        "database": selected_db.stem,
                        "question": st.session_state.get("last_question", ""),
                        "sql": sql_to_run,
                        "rows": len(df),
                    },
                )
        elif st.session_state.get("last_exec_error"):
            st.error(st.session_state["last_exec_error"])

    if st.session_state.query_history:
        st.divider()
        st.subheader("Session Query History")
        st.dataframe(pd.DataFrame(st.session_state.query_history), use_container_width=True)


if __name__ == "__main__":
    main()
