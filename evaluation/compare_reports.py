#!/usr/bin/env python3
"""Compare baseline and fine-tuned evaluation reports; identify wrong-to-right flips."""
import argparse, json
from pathlib import Path
from collections import Counter

def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--base", default="results/evaluation_base.json")
    ap.add_argument("--adapter", default="results/evaluation_adapter.json")
    ap.add_argument("--output", default="results/comparison_report.json")
    args=ap.parse_args()
    for path in (args.base, args.adapter):
        if not Path(path).exists():
            raise FileNotFoundError(
                f"Evaluation report not found: {path}. Run evaluation/evaluate.py first."
            )
    b=load(args.base); a=load(args.adapter)
    bd={x["index"]:x for x in b.get("details",[])}
    ad={x["index"]:x for x in a.get("details",[])}
    rows=[]
    flips=Counter()
    error_types={"base":Counter(),"adapter":Counter()}
    def classify(item):
        if item.get("status") == "GOLD_ERROR":
            return "gold_error"
        if item.get("is_safe") is False:
            return "unsafe_sql"
        if item.get("is_executable") is False:
            return "execution_error_or_invalid_sql"
        if item.get("execution_match") is False:
            return "result_mismatch"
        return "correct"
    for item in bd.values():
        error_types["base"][classify(item)] += 1
    for item in ad.values():
        error_types["adapter"][classify(item)] += 1
    for idx in sorted(set(bd)&set(ad)):
        br, ar=bd[idx], ad[idx]
        bc=bool(br.get("execution_match",False))
        ac=bool(ar.get("execution_match",False))
        if not bc and ac: flip="wrong_to_right"
        elif bc and not ac: flip="right_to_wrong"
        elif bc and ac: flip="right_to_right"
        else: flip="wrong_to_wrong"
        flips[flip]+=1
        if flip in ("wrong_to_right","right_to_wrong"):
            rows.append({
                "index":idx, "db_id":ar.get("db_id",br.get("db_id")),
                "question":ar.get("question",br.get("question")),
                "transition":flip,
                "base_error":br.get("error"),
                "adapter_error":ar.get("error"),
                "base_safe":br.get("is_safe"),
                "adapter_safe":ar.get("is_safe"),
            })
    out={
        "base_metrics":{k:v for k,v in b.items() if k!="details"},
        "adapter_metrics":{k:v for k,v in a.items() if k!="details"},
        "transitions":dict(flips),
        "error_type_counts":{k:dict(v) for k,v in error_types.items()},
        "wrong_to_right_count":flips["wrong_to_right"],
        "right_to_wrong_count":flips["right_to_wrong"],
        "changed_cases":rows,
    }
    p=Path(args.output); p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding="utf-8")
    print("Transitions:",dict(flips))
    print("Saved:",p)

if __name__=="__main__": main()
