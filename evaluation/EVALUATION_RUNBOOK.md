# Evaluation runbook (Abdulaziz)

## Grounded model and prompt settings

The Ali training notebook `NLP_Ali-2.ipynb` sets:
- Base model: `Qwen/Qwen2.5-Coder-3B-Instruct`
- Adapter repo: `AliAlzubaidi/Qwen2.5-Coder-3B-Text2SQL-QLoRA`
- Prompt format: ChatML (`system`, `user`, assistant generation turn)
- System instruction: expert SQL analyst; return only SQLite SQL, no markdown/explanation.
- User content: `Database Schema:` followed by schema, then `Question:` followed by question.

This is the source used by `generate_predictions.py`. Note: the generic `training/train.py`
has a different default (1.5B and a plain-text prompt); do not use that default to infer
the actual published adapter. The notebook records the actual 3B training run.

## 1. Install

Use a Python environment with a CUDA GPU recommended for the 3B model.

```bash
python -m venv .venv
# Windows:
.venv\Scripts\activate
# macOS/Linux:
source .venv/bin/activate

pip install --upgrade pip
pip install -r requirements.txt
```

## 2. Generate baseline predictions (all 100 frozen test cases)

```bash
python -m evaluation.generate_predictions \
  --mode base \
  --base-model Qwen/Qwen2.5-Coder-3B-Instruct \
  --output results/predictions_base.jsonl
```

## 3. Generate adapter predictions (same 100 cases and prompt)

```bash
python -m evaluation.generate_predictions \
  --mode adapter \
  --base-model Qwen/Qwen2.5-Coder-3B-Instruct \
  --adapter AliAlzubaidi/Qwen2.5-Coder-3B-Text2SQL-QLoRA \
  --output results/predictions_adapter.jsonl
```

If Hugging Face asks for authentication, run `hf auth login` (or `huggingface-cli login`)
and retry. Never paste a token into source code or commit it.

For a quick hardware smoke test, add `--limit 2`; do not use limited runs as final results.

## 4. Evaluate both prediction files

```bash
python -m evaluation.evaluate \
  --input results/predictions_base.jsonl \
  --db-dir data/databases \
  --output results/evaluation_base.json

python -m evaluation.evaluate \
  --input results/predictions_adapter.jsonl \
  --db-dir data/databases \
  --output results/evaluation_adapter.json
```

## 5. Compare error transitions

```bash
python -m evaluation.compare_reports \
  --base results/evaluation_base.json \
  --adapter results/evaluation_adapter.json \
  --output results/comparison_report.json
```

The comparison report counts wrong-to-right, right-to-wrong, right-to-right,
and wrong-to-wrong cases and lists every changed case.

## 6. Security tests

```bash
python -m evaluation.security_checks
```

The test suite currently contains 10 cases. These are unit tests of the SQL validator,
not a penetration test or proof that all malicious SQL is blocked.

## Important evaluation notes

- Do not train, tune, or select the model using the frozen Golden Test.
- Run baseline and adapter against the exact same 100 rows and database files.
- `evaluate.py` compares execution outputs as a multiset: row order is ignored,
  but duplicate rows are preserved. This avoids the prior set-based comparison bug.
- Generated SQL is always passed through the read-only validator and executed against
  SQLite opened in read-only mode.
