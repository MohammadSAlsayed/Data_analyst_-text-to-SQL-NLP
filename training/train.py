import argparse
import json
from pathlib import Path
from typing import Dict, List

import torch
from datasets import Dataset
from peft import LoraConfig, get_peft_model, prepare_model_for_kbit_training
from transformers import (
    AutoModelForCausalLM,
    AutoTokenizer,
    BitsAndBytesConfig,
    DataCollatorForSeq2Seq,
    Trainer,
    TrainingArguments,
)


def load_jsonl_or_json(path: Path) -> List[Dict]:
    if not path.exists():
        raise FileNotFoundError(f"Dataset file not found: {path}")

    if path.suffix == ".jsonl":
        records = []
        with path.open("r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    records.append(json.loads(line))
        return records

    if path.suffix == ".json":
        with path.open("r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, list):
            raise ValueError("JSON dataset must be a list of objects.")
        return data

    raise ValueError(f"Unsupported file format: {path.suffix}")


def format_prompt(example: Dict, tokenizer=None) -> str:
    schema = str(example.get("schema", "")).strip()
    question = str(example.get("question", "")).strip()
    user_content = f"Database Schema:\n{schema}\n\nQuestion:\n{question}" if schema else question
    messages = [
        {
            "role": "system",
            "content": (
                "You are an expert SQL data analyst. Convert the natural language "
                "question into an accurate SQLite query using the given schema. "
                "Return ONLY the SQL query without markdown or explanation."
            ),
        },
        {"role": "user", "content": user_content},
    ]
    if tokenizer is not None and hasattr(tokenizer, "apply_chat_template"):
        return tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
    return (
        "### Instruction:\n"
        "Convert the natural language question into a valid read-only SQLite SELECT query.\n\n"
        f"### Database Schema:\n{schema}\n\n"
        f"### Question:\n{question}\n\n### SQL:\n"
    )


def build_tokenized_dataset(
    records: List[Dict],
    tokenizer,
    max_length: int,
) -> Dataset:
    processed = []
    for item in records:
        prompt = format_prompt(item, tokenizer)
        target_sql = str(item.get("sql", item.get("gold_sql", ""))).strip()
        if not target_sql:
            continue

        full_text = prompt + target_sql + tokenizer.eos_token
        tokenized = tokenizer(
            full_text,
            truncation=True,
            max_length=max_length,
            padding=False,
        )
        prompt_ids = tokenizer(
            prompt,
            truncation=True,
            max_length=max_length,
            padding=False,
        )["input_ids"]

        labels = list(tokenized["input_ids"])
        prompt_len = min(len(prompt_ids), len(labels))
        labels[:prompt_len] = [-100] * prompt_len

        tokenized["labels"] = labels
        processed.append(tokenized)

    if not processed:
        raise ValueError("No valid training examples found with non-empty SQL targets.")

    return Dataset.from_list(processed)


def main() -> None:
    parser = argparse.ArgumentParser(description="Fine-tune a Text-to-SQL model with LoRA/QLoRA.")
    parser.add_argument("--base-model", type=str, default="Qwen/Qwen2.5-Coder-3B-Instruct", help="Base Hugging Face model ID")
    parser.add_argument("--train-file", type=Path, default=Path("data/train.jsonl"), help="Path to training JSON/JSONL file")
    parser.add_argument("--val-file", type=Path, default=None, help="Optional validation JSON/JSONL file")
    parser.add_argument("--output-dir", type=Path, default=Path("training/checkpoints/text2sql-lora"), help="Output directory for adapter/checkpoints")
    parser.add_argument("--epochs", type=int, default=3, help="Number of training epochs")
    parser.add_argument("--batch-size", type=int, default=4, help="Per-device batch size")
    parser.add_argument("--grad-accum", type=int, default=4, help="Gradient accumulation steps")
    parser.add_argument("--lr", type=float, default=2e-4, help="Learning rate")
    parser.add_argument("--max-length", type=int, default=512, help="Maximum sequence length")
    parser.add_argument("--lora-r", type=int, default=16, help="LoRA rank")
    parser.add_argument("--lora-alpha", type=int, default=32, help="LoRA alpha")
    parser.add_argument("--lora-dropout", type=float, default=0.05, help="LoRA dropout")
    parser.add_argument("--use-4bit", action="store_true", help="Enable 4-bit QLoRA quantization")
    parser.add_argument("--push-to-hub", type=str, default="", help="Optional Hugging Face repo ID to publish adapter")
    args = parser.parse_args()

    tokenizer = AutoTokenizer.from_pretrained(args.base_model, trust_remote_code=True)
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token

    quant_config = None
    if args.use_4bit:
        quant_config = BitsAndBytesConfig(
            load_in_4bit=True,
            bnb_4bit_quant_type="nf4",
            bnb_4bit_use_double_quant=True,
            bnb_4bit_compute_dtype=torch.bfloat16 if torch.cuda.is_available() else torch.float32,
        )

    model = AutoModelForCausalLM.from_pretrained(
        args.base_model,
        quantization_config=quant_config,
        device_map="auto" if torch.cuda.is_available() else None,
        trust_remote_code=True,
    )

    if args.use_4bit:
        model = prepare_model_for_kbit_training(model)

    lora_config = LoraConfig(
        r=args.lora_r,
        lora_alpha=args.lora_alpha,
        lora_dropout=args.lora_dropout,
        bias="none",
        task_type="CAUSAL_LM",
        target_modules=["q_proj", "k_proj", "v_proj", "o_proj"],
    )
    model = get_peft_model(model, lora_config)
    model.print_trainable_parameters()

    train_records = load_jsonl_or_json(args.train_file)
    train_dataset = build_tokenized_dataset(train_records, tokenizer, args.max_length)

    eval_dataset = None
    if args.val_file and args.val_file.exists():
        val_records = load_jsonl_or_json(args.val_file)
        eval_dataset = build_tokenized_dataset(val_records, tokenizer, args.max_length)

    training_args = TrainingArguments(
        output_dir=str(args.output_dir),
        num_train_epochs=args.epochs,
        per_device_train_batch_size=args.batch_size,
        per_device_eval_batch_size=args.batch_size,
        gradient_accumulation_steps=args.grad_accum,
        learning_rate=args.lr,
        logging_steps=10,
        save_strategy="epoch",
        eval_strategy="epoch" if eval_dataset is not None else "no",
        fp16=torch.cuda.is_available(),
        report_to="none",
        remove_unused_columns=False,
    )

    trainer = Trainer(
        model=model,
        args=training_args,
        train_dataset=train_dataset,
        eval_dataset=eval_dataset,
        data_collator=DataCollatorForSeq2Seq(tokenizer=tokenizer, padding=True),
    )

    trainer.train()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    model.save_pretrained(str(args.output_dir))
    tokenizer.save_pretrained(str(args.output_dir))
    print(f"Saved fine-tuned adapter to: {args.output_dir}")

    if args.push_to_hub.strip():
        model.push_to_hub(args.push_to_hub.strip())
        tokenizer.push_to_hub(args.push_to_hub.strip())
        print(f"Published adapter to Hugging Face Hub: {args.push_to_hub.strip()}")


if __name__ == "__main__":
    main()
