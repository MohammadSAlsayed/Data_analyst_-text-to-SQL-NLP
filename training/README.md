# Training Module (`training/`)

This directory contains model fine-tuning scripts and training configurations for the **Data Analyst – Text-to-SQL** project.

## Script Overview
- `training/train.py`: Fine-tunes an instruction-tuned causal language model for Text-to-SQL using **LoRA** or **4-bit QLoRA** (`--use-4bit`), supports JSON/JSONL inputs, saves adapter checkpoints, and optionally publishes directly to Hugging Face Hub (`--push-to-hub`).

## Example Usage
```bash
python training/train.py \
  --base-model Qwen/Qwen2.5-Coder-3B-Instruct \
  --train-file data/train.jsonl \
  --output-dir training/checkpoints/text2sql-lora \
  --epochs 3 \
  --use-4bit
```
## Notes
Official benchmark evaluation must be run only against the frozen Golden Test (data/golden_test_audit_log.md).

Once published on Hugging Face, record the model repository link and Model Card details in the root README.md.

The `NLP_Ali-2.ipynb` notebook used for the published 3B adapter should be
added to this directory, or its training configuration and exact dataset split
should be documented here. This script's 3B/ChatML defaults are the
reproducible fallback; they do not prove that a missing notebook produced the
currently published adapter.
