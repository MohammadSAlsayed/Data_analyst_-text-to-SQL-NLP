# Training Module (`training/`)

This directory contains model fine-tuning scripts and training configurations for the **Data Analyst – Text-to-SQL** project.

## Script Overview
- `training/train.py`: Fine-tunes an instruction-tuned causal language model for Text-to-SQL using **LoRA** or **4-bit QLoRA** (`--use-4bit`), supports JSON/JSONL inputs, saves adapter checkpoints, and optionally publishes directly to Hugging Face Hub (`--push-to-hub`).

## Example Usage
```bash
python training/train.py \
  --base-model Qwen/Qwen2.5-Coder-1.5B-Instruct \
  --train-file data/train.jsonl \
  --output-dir training/checkpoints/text2sql-lora \
  --epochs 3 \
  --use-4bit
```
## Notes
Official benchmark evaluation must be run only against the frozen Golden Test (data/golden_test_audit_log.md).

Once published on Hugging Face, record the model repository link and Model Card details in the root README.md.
