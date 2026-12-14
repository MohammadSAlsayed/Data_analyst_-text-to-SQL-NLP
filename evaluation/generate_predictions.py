#!/usr/bin/env python3
"""Generate baseline and QLoRA predictions for the frozen Text-to-SQL Golden Test.

Matches the ChatML prompt format in NLP_Ali-2.ipynb: system instruction,
user content "Database Schema / Question", then an open assistant turn.
"""
import argparse, json, re
from pathlib import Path

import torch
from peft import PeftModel
from transformers import AutoModelForCausalLM, AutoTokenizer

ADAPTER_DEFAULT = "AliAlzubaidi/Qwen2.5-Coder-3B-Text2SQL-QLoRA"
BASE_DEFAULT = "Qwen/Qwen2.5-Coder-3B-Instruct"

def prompt_for(row, tokenizer):
    schema = str(row.get("schema", "")).strip()
    question = str(row.get("question", "")).strip()
    user_content = (
        f"Database Schema:\\n{schema}\\n\\nQuestion:\\n{question}"
        if schema else question
    )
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
    return tokenizer.apply_chat_template(
        messages, tokenize=False, add_generation_prompt=True
    )

def extract_sql(text):
    text = text.strip()
    # Keep the first generated SQL statement; strip common markdown fences.
    text = re.sub(r"^```(?:sql)?\s*", "", text, flags=re.I)
    text = re.sub(r"\s*```$", "", text)
    text = re.sub(r"^\s*(?:SQL\s*:\s*)", "", text, flags=re.I)
    return text.strip()

def load_model(base_id, adapter_id=None):
    tokenizer = AutoTokenizer.from_pretrained(base_id, trust_remote_code=True)
    if tokenizer.pad_token_id is None:
        tokenizer.pad_token = tokenizer.eos_token
    kwargs = {"trust_remote_code": True}
    if torch.cuda.is_available():
        kwargs["device_map"] = "auto"
        kwargs["torch_dtype"] = torch.float16
    else:
        kwargs["torch_dtype"] = torch.float32
    model = AutoModelForCausalLM.from_pretrained(base_id, **kwargs)
    if adapter_id:
        model = PeftModel.from_pretrained(model, adapter_id)
    model.eval()
    return model, tokenizer

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["base", "adapter"], required=True)
    ap.add_argument("--golden", default="data/golden_test.jsonl")
    ap.add_argument("--base-model", default=BASE_DEFAULT)
    ap.add_argument("--adapter", default=ADAPTER_DEFAULT)
    ap.add_argument("--output", required=True)
    ap.add_argument("--max-new-tokens", type=int, default=256)
    ap.add_argument("--limit", type=int, default=0, help="Optional smoke-test limit; 0 means all records")
    args = ap.parse_args()

    records = [json.loads(x) for x in Path(args.golden).read_text(encoding="utf-8").splitlines() if x.strip()]
    if args.limit:
        records = records[:args.limit]
    model, tokenizer = load_model(args.base_model, args.adapter if args.mode == "adapter" else None)

    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8") as f:
        for i, row in enumerate(records, 1):
            prompt = prompt_for(row, tokenizer)
            inputs = tokenizer(prompt, return_tensors="pt")
            inputs = {k: v.to(model.device) for k, v in inputs.items()}
            with torch.inference_mode():
                generated = model.generate(
                    **inputs,
                    max_new_tokens=args.max_new_tokens,
                    do_sample=False,
                    pad_token_id=tokenizer.pad_token_id,
                    eos_token_id=tokenizer.eos_token_id,
                )
            new_tokens = generated[0][inputs["input_ids"].shape[1]:]
            pred = extract_sql(tokenizer.decode(new_tokens, skip_special_tokens=True))
            result = {
                "id": row.get("id", i),
                "question": row.get("question", ""),
                "db_id": row.get("db_id", row.get("database", "")),
                "gold_sql": row.get("gold_sql", row.get("sql", "")),
                "pred_sql": pred,
            }
            f.write(json.dumps(result, ensure_ascii=False) + "\n")
            print(f"[{i}/{len(records)}] {result['db_id']} | {pred[:100].replace(chr(10), ' ')}")
    print(f"Saved {len(records)} predictions to {out}")

if __name__ == "__main__":
    main()
