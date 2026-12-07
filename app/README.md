# System & Streamlit Application (`app/`)

This directory contains the interactive **Data Analyst – Text-to-SQL** web interface built with Streamlit.

## Key Features
- **Automatic SQLite Discovery:** Scans `data/databases/` for `.sqlite`, `.db`, and `.sqlite3` files, with a one-click demo database generator for local testing.
- **Schema Inspector:** Displays tables and column types in the sidebar for transparent query formulation.
- **Read-Only Security Enforcement:** Validates every query via `evaluation/security_checks.py` (`SELECT` / `WITH` only) and opens SQLite connections in strict read-only URI mode (`mode=ro`).
- **Model Integration Ready:** Supports plugging in any published Hugging Face Text-to-SQL model ID directly from the sidebar.

## Run Locally
From the repository root:

```bash
streamlit run app/app.py
