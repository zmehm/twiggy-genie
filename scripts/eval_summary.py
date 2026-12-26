"""Aggregate saved traces without repeating model requests."""
import json
import sys
from collections import Counter
from pathlib import Path
from statistics import mean, median
from math import ceil


def summarize(path):
    rows = [json.loads(line) for line in path.read_text(encoding="utf8").splitlines()]
    ids = [r["id"] for r in rows]
    if len(ids)!=len(set(ids)):
        raise ValueError("Duplicate cases")
    durations = sorted(r["seconds"] for r in rows if "seconds" in r)
    usage = Counter()
    for row in rows:
        for turn in row.get("usage",[]):
            usage.update({k:v for k,v in turn.items() if isinstance(v,(int,float))})
    return {
        "cases":len(ids),
        "passed":sum(r["success"] for r in rows),
        "success_percent":round(100*mean(r["success"] for r in rows),2),
        "failed_ids":[r["id"] for r in rows if not r["success"]],
        "errors":[r["id"] for r in rows if r.get("error")],
        "violations":dict(Counter(v for r in rows for v in r["violations"])),
        "mean_tool_calls":mean(len(r["calls"]) for r in rows),
        "tools":dict(Counter(c for r in rows for c in r["calls"])),
        "timed_cases":len(durations),
        "mean_seconds":round(mean(durations),3) if durations else None,
        "median_seconds":round(median(durations),3) if durations else None,
        "p95_seconds":durations[ceil(.95*len(durations))-1] if durations else None,
        "usage":dict(usage) or None,
        "estimated_cost_usd": usage.get("estimatedCostUsd") if usage.get("estimatedCostUsd") is not None else None,
        "billed_cost":None
    }


if __name__=="__main__":
    for filename in sys.argv[1:]:
        print(filename,json.dumps(summarize(Path(filename)),indent=2))
