# Training Module (`training/`)

This directory contains model fine-tuning scripts and training configurations for the **Data Analyst – Text-to-SQL** project.

## Responsibilities & Scope
- Select and load the base model suitable for Text-to-SQL generation.
- Configure fine-tuning (LoRA / QLoRA) and training hyperparameters cleanly and reproducibly.
- Log training metrics and validate against the frozen Golden Test split once approved.
- Publish the fine-tuned model / adapter to Hugging Face and document the link and Model Card.

## Expected Artifacts
- Training script(s) (e.g., `train.py` or structured config/script files)
- Training run notes / hyperparameters summary
- Hugging Face repository link recorded in the root `README.md` once published
