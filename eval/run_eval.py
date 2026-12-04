"""Eval of the catalogue matcher on messy item names, plus an ablation and credit accounting.
The 64 names are written by the repo author (not collected from real customers) with a known right answer:
a SKU, AMBIGUOUS (a bare brand that several SKUs share), or NONE (not in the catalogue).
Usage: SIE_API_KEY_FILE=... python eval/run_eval.py"""
import json, sys, time
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import orderdesk as od

CREDITS = [0]
def _find(o):
    if isinstance(o, dict):
        if "credits_charged_decimal" in o and "credits_debited" not in o: return float(o["credits_charged_decimal"])
        if "usage" in o and isinstance(o["usage"], dict) and "credits_charged_decimal" in o["usage"]: return float(o["usage"]["credits_charged_decimal"])
        for v in o.values():
            r = _find(v)
            if r is not None: return r
    elif isinstance(o, list):
        for v in o:
            r = _find(v)
            if r is not None: return r
    return None
def meter(c):
    for name in ("encode", "score", "extract", "chat_completions"):
        f = getattr(c, name)
        def w(*a, __f=f, **k):
            r = __f(*a, **k); x = _find(r); CREDITS[0] += x or 0; return r
        setattr(c, name, w)
    return c

def build(d, variant):
    if variant == "names_only":   # ablation: drop the alias list from what is embedded and reranked
        d.docs = [p["name"] for p in d.cat]
        r = d.c.encode(od.EMB, [{"text": t} for t in d.docs], output_types=["dense"])
        d.emb = np.array([x["dense"] for x in r]); d.emb /= np.linalg.norm(d.emb, axis=1, keepdims=True)
    if variant == "embedding_only":  # ablation: no reranker, confidence is cosine similarity alone
        def match(raw, d=d):
            q = d.c.encode(od.EMB, {"text": raw}, output_types=["dense"], is_query=True)["dense"]; q = q / np.linalg.norm(q)
            s = d.emb @ q; top = np.argsort(-s)[:5]
            return [(int(i), float(s[i]), 0.0, float(s[i])) for i in top]
        d.match = match
    return d

def classify(res, expect):
    st = res["status"]
    if expect == "AMBIGUOUS": return "ok" if st == "ask" else "bad"
    if expect == "NONE": return "ok" if st == "no_match" else ("safe" if st == "ask" else "bad")
    if st == "matched": return "ok" if res.get("sku") == expect else "bad"   # bad = wrong auto-match
    return "safe"   # ask or no_match on a real item: asked a human instead of guessing

def run(variant, items):
    d = build(od.Desk(), variant); meter(d.c); cust = {"usual": {}}; rows = []
    for it in items:
        r = od.Desk.decide_line(d, cust, {"raw_name": it["raw"], "qty": 1})
        rows.append({**it, "status": r["status"], "sku": r.get("sku"), "conf": r["confidence"], "verdict": classify(r, it["expect"])})
    return rows

if __name__ == "__main__":
    items = json.loads((Path(__file__).parent / "eval_set.json").read_text())
    out = {}
    for v in ("full", "names_only", "embedding_only"):
        CREDITS[0] = 0; rows = run(v, items)
        real = [r for r in rows if r["expect"] not in ("AMBIGUOUS", "NONE")]
        auto = [r for r in real if r["status"] == "matched"]
        wrong = [r for r in rows if r["verdict"] == "bad"]
        out[v] = {"n": len(rows), "real_items": len(real), "auto_matched": len(auto),
                  "auto_correct": sum(r["verdict"] == "ok" for r in auto),
                  "wrong_or_unsafe": len(wrong), "asked_human_on_real_item": sum(r["verdict"] == "safe" and r["expect"] not in ("NONE",) for r in rows),
                  "ambiguous_handled": sum(r["verdict"] == "ok" for r in rows if r["expect"] == "AMBIGUOUS"), "ambiguous_n": sum(r["expect"] == "AMBIGUOUS" for r in rows),
                  "not_stocked_ok": sum(r["verdict"] == "ok" for r in rows if r["expect"] == "NONE"),
                  "not_stocked_n": sum(r["expect"] == "NONE" for r in rows),
                  "credits_total": CREDITS[0], "wrong_items": [(r["raw"], r["expect"], r["status"], r["sku"]) for r in wrong], "rows": rows}
        print(v, {k: x for k, x in out[v].items() if k not in ("rows",)})
    (Path(__file__).parent / "results.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
