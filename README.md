# Data Analyst – Text-to-SQL NLP System

A local Natural Language-to-SQL assistant built for the KAUST NLP Course Project (Topic 2: Data Analyst). Users ask questions in English over structured tables; the system generates a single `SELECT` query, validates read-only safety, executes it against SQLite databases, and displays results and charts via Streamlit.

## Team & Responsibilities
- **Sultan Ghalib Almutairi (225474):** Dataset preparation & cleaning (`sql-create-context` candidates), SQLite databases, Golden Test drafting/audit, and data sources/licences documentation.
- **Mohammad Saif Alsayed (225482):** Independent Golden Test peer review & freeze commit SHA tracking, repository structure & integration, and final submission coordination.
- **Ali Ahmed AlZubaidi (225480):** Base model selection (≤ 4B parameters), LoRA/QLoRA fine-tuning, and publishing the adapter + Model Card on Hugging Face Hub.
- **Abdulaziz Mohammed Ali Alzubaidi (225492):** Pre/post-fine-tuning and full-system evaluation, SQL execution accuracy, error analysis (`wrong-to-right` / `right-to-wrong`), and 10 safety/adversarial tests.
- **Emad Mohammad Alzahrani (225512):** Local Streamlit application, SQLite integration, read-only (`SELECT`-only) validation, single SQL retry handling, and local live demo.

## Repository Structure
- `data/` — Golden Test dataset, SQLite demo databases, verification scripts, review logs, and dataset/licence notes.
- `training/` — LoRA/QLoRA fine-tuning scripts and Hugging Face publishing notes.
- `evaluation/` — Baseline, fine-tuned, and end-to-end evaluation scripts, error breakdown, and 10 safety tests.
- `app/` — Local Streamlit app (`streamlit run app/app.py`).
- `results/` — Evaluation tables, charts, and test logs.

## Setup from a Clean Clone
```bash
git clone [https://github.com/MohammadSAlsayed/Data_analyst_-text-to-SQL-NLP.git](https://github.com/MohammadSAlsayed/Data_analyst_-text-to-SQL-NLP.git)
cd Data_analyst_-text-to-SQL-NLP
python -m venv .venv
source .venv/bin/activate  # On Windows: .venv\Scripts\activate
pip install --upgrade pip
pip install -r requirements.txt# Data_analyst_-text-to-SQL-NLP
Golden Test Verification & Freeze
Run the verification script on the frozen Golden Test before/during evaluation:

```bash
python data/verify_golden_test.py
Golden Test Commit SHA (pre-training freeze): <RECORD_COMMIT_SHA_HERE>

Hugging Face Model / Adapter Link: <RECORD_HF_LINK_HERE>

Running the Streamlit App Locally
```bash
streamlit run app/app.py
