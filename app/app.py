import sqlite3
from pathlib import Path
from typing import List, Tuple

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


def run_readonly_query(db_path: Path, sql: str) -> Tuple[bool, pd.DataFrame, str]:
    is_safe, reason = validate_read_only_sql(sql)
    if not is_safe:
        return False, pd.DataFrame(), f"تم حظر الاستعلام لأسباب أمنية: {reason}"

    try:
        conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
        try:
            df = pd.read_sql_query(sql, conn)
            return True, df, ""
        finally:
            conn.close()
    except Exception as exc:
        return False, pd.DataFrame(), f"خطأ أثناء تنفيذ SQL: {exc}"


def generate_sql_stub(question: str, db_path: Path) -> str:
    """
    Placeholder SQL generator until the fine-tuned model / adapter is wired in.
    """
    _ = (question, db_path)
    return "SELECT name, sql FROM sqlite_master WHERE type='table';"


def main() -> None:
    st.title("Data Analyst – Text-to-SQL")
    st.caption("واجهة استعلام تحليلية آمنة (قراءة فقط) فوق قواعد بيانات SQLite")

    db_dir = Path("data/databases")
    available_dbs = list_databases(db_dir)

    with st.sidebar:
        st.header("إعدادات الجلسة")
        if available_dbs:
            db_labels = {p.stem: p for p in available_dbs}
            selected_label = st.selectbox("اختر قاعدة البيانات (`db_id`)", list(db_labels.keys()))
            selected_db = db_labels[selected_label]
        else:
            st.warning("لم يتم العثور على قواعد بيانات داخل `data/databases`. يمكنك إدخال مسار يدوي للتجربة.")
            manual_path = st.text_input("مسار ملف SQLite", value="data/databases/sample.sqlite")
            selected_db = Path(manual_path)

        allow_manual_sql = st.checkbox("السماح بتعديل SQL يدويًا قبل التنفيذ", value=True)

    question = st.text_area(
        "اكتب سؤالك التحليلي باللغة الطبيعية",
        placeholder="مثال: ما هي أعلى 5 فئات من حيث إجمالي المبيعات؟",
        height=100,
    )

    if st.button("توليد وتنفيذ الاستعلام", type="primary"):
        if not question.strip():
            st.error("يرجى إدخال سؤال أولًا.")
            return

        proposed_sql = generate_sql_stub(question, selected_db)
        sql_to_run = st.text_area("استعلام SQL المُولّد", value=proposed_sql, height=110) if allow_manual_sql else proposed_sql
        if not allow_manual_sql:
            st.code(sql_to_run, language="sql")

        if not selected_db.exists():
            st.error(f"ملف قاعدة البيانات غير موجود: {selected_db}")
            return

        ok, df, message = run_readonly_query(selected_db, sql_to_run)
        if not ok:
            st.error(message)
            return

        st.success(f"تم التنفيذ بنجاح — عدد الصفوف: {len(df)}")
        st.dataframe(df, use_container_width=True)


if __name__ == "__main__":
    main()
