"""WhatsApp B2B order desk for Indian distributors, built on Superlinked SIE.
Every model call goes through SIE: Whisper (voice), LightOnOCR (photo), Docling (PDF),
Qwen3.8 (extraction + replies), bge-m3 + Qwen3-Reranker (catalogue match), Qwen3Guard (outbound check).
Catalogue, customers and orders are synthetic. Payments are mocked: nothing here moves money.
"""
import json, os, re, sys, math
from pathlib import Path
import numpy as np
from sie_sdk import SIEClient

HERE = Path(__file__).parent
LLM = "Qwen/Qwen3.8-27B-FP8"
EMB = "BAAI/bge-m3"
RERANK = "Qwen/Qwen3-Reranker-4B"
GUARD = "Qwen/Qwen3Guard-Gen-4B"
MATCH_MIN, ASK_MIN = 0.72, 0.40   # confidence bands: >= MATCH_MIN match, ASK_MIN..MATCH_MIN ask, below: no match
QTY_SPIKE = 3.0                   # order qty > 3x usual qty holds the line for a person

def client():
    key = os.environ.get("SIE_API_KEY")
    if not key and os.environ.get("SIE_API_KEY_FILE"):
        key = Path(os.environ["SIE_API_KEY_FILE"]).read_text().strip()
    if not key:
        sys.exit("Set SIE_API_KEY (free key from console.superlinked.com)")
    return SIEClient("https://api.superlinked.com", api_key=key)

class Desk:
    def __init__(self):
        self.c = client()
        self.cat = json.loads((HERE / "data/catalogue.json").read_text())
        self.customers = json.loads((HERE / "data/customers.json").read_text())
        self.docs = []
        for p in self.cat:
            self.docs.append(f'{p["name"]} ({", ".join(p["aliases"])})')
        r = self.c.encode(EMB, [{"text": d} for d in self.docs], output_types=["dense"])
        self.emb = np.array([x["dense"] for x in r]); self.emb /= np.linalg.norm(self.emb, axis=1, keepdims=True)

    # ---- 1. read any input format into text
    def read(self, path):
        p = Path(path); ext = p.suffix.lower(); b = p.read_bytes()
        if ext == ".txt":
            return "whatsapp_text", b.decode()
        if ext in (".mp3", ".wav", ".ogg", ".m4a"):
            r = self.c.extract("openai/whisper-large-v3-turbo", {"audio": b}, options={"language": "hi"})
            return "voice_note", r["data"]["text"].strip()
        if ext in (".jpg", ".jpeg", ".png"):
            r = self.c.extract("lightonai/LightOnOCR-3-4B", {"images": [b]})
            return "photo", r["entities"][0]["text"]
        if ext == ".pdf":
            r = self.c.extract("docling", {"document": b})
            return "pdf", r["data"]["text"]
        raise ValueError(ext)

    def llm(self, system, user, max_tokens=600):
        r = self.c.chat_completions(model=LLM, max_tokens=max_tokens, temperature=0,
            messages=[{"role": "system", "content": system}, {"role": "user", "content": user}])
        return r["choices"][0]["message"]["content"].strip()

    # ---- 2. extract structured typed record
    def extract(self, text):
        names = ", ".join(self.customers)
        out = self.llm(
            "You read Indian B2B order messages (English, Hindi, Hinglish, possibly with speech-to-text or OCR errors). "
            f"Known customers: {names}. Catalogue brands/products, to help repair garbled words: {'; '.join(p['name'] for p in self.cat)}. Return ONLY JSON: "
            '{"customer": <known customer name or null>, "language": "en"|"hi" (hi if the message uses any Hindi words, even in Roman script), '
            '"lines": [{"raw_name": str, "qty": int, "unit": str|null}], "delivery": str|null}. '
            "Write raw_name in Roman script: transliterate Devanagari phonetically and repair speech-to-text splits of brand names (e.g. a spoken brand split into two odd words). Otherwise keep it as written. A brand with no product type stays as the brand only. "
            "Convert number words to digits (das=10, paanch=5). Ignore non-item lines.", text)
        m = re.search(r"\{.*\}", out, re.S)
        return json.loads(m.group(0))

    # ---- 3. match messy names to catalogue with a confidence score
    def match(self, raw):
        q = self.c.encode(EMB, {"text": raw}, output_types=["dense"], is_query=True)["dense"]
        q = q / np.linalg.norm(q)
        sims = self.emb @ q
        top = np.argsort(-sims)[:5]
        sc = self.c.score(RERANK, {"text": raw}, [{"text": self.docs[i]} for i in top],
                          instruction="Does the catalogue product match the item a kirana shopkeeper ordered, by brand AND product type?")
        rs = {int(x["item_id"].split("-")[1]): x["score"] for x in sc["scores"]}
        ranked = []
        for k, i in enumerate(top):
            rr = float(rs.get(k, 0))
            ranked.append((int(i), 0.75 * rr + 0.25 * float(sims[i]), rr, float(sims[i])))
        ranked.sort(key=lambda t: -t[1])
        return ranked

    def decide_line(self, cust, line):
        ranked = self.match(line["raw_name"])
        toks = re.findall(r"\w+", line["raw_name"].lower())
        if len(toks) == 1:
            sib = [p for p in self.cat if toks[0] in p["name"].lower()]
            if len(sib) >= 2:
                return {"raw": line["raw_name"], "qty": line["qty"], "confidence": round(ranked[0][1], 2), "status": "ask",
                        "candidates": [{"sku": p["sku"], "name": p["name"], "score": None} for p in sib[:3]],
                        "reason": f"'{line['raw_name']}' is only a brand and {len(sib)} products carry it; asking which one"}
        (i1, s1, r1, e1) = ranked[0]
        gap = s1 - ranked[1][1]
        conf = round(s1, 2)
        base = {"raw": line["raw_name"], "qty": line["qty"], "confidence": conf,
                "candidates": [{"sku": self.cat[i]["sku"], "name": self.cat[i]["name"], "score": round(s, 2)} for i, s, *_ in ranked[:3]]}
        # a bare brand matching several products is ambiguous no matter how high the score is
        if gap < 0.15 and conf >= ASK_MIN:
            return {**base, "status": "ask", "reason": f"'{line['raw_name']}' fits several products almost equally (gap {gap:.2f})"}
        if conf < ASK_MIN:
            return {**base, "status": "no_match", "reason": "nothing in the catalogue is close enough; not guessing"}
        if conf < MATCH_MIN:
            return {**base, "status": "ask", "reason": f"best guess {self.cat[i1]['name']} is only {conf:.2f}"}
        p = self.cat[i1]
        usual = cust["usual"].get(p["sku"])
        res = {**base, "status": "matched", "sku": p["sku"], "name": p["name"], "unit_price": p["price_inr"],
               "line_total": p["price_inr"] * line["qty"], "reason": f"matched with confidence {conf:.2f}"}
        if usual and line["qty"] > QTY_SPIKE * usual:
            res["status"] = "held"
            res["reason"] = f"qty {line['qty']} is more than {QTY_SPIKE:g}x this customer's usual {usual}: held for a person"
        return res

    # ---- 4. order-level rules + approval hold
    def process(self, path):
        fmt, text = self.read(path)
        rec = self.extract(text)
        name = rec.get("customer")
        cust = self.customers.get(name)
        out = {"source_file": Path(path).name, "format": fmt, "language": rec.get("language"), "raw_text": text, "extracted": rec}
        if not cust:
            out.update(decision="ask", reason="could not tell which customer this is", lines=[])
            out["messages"] = [self.reply(None, rec, out)]; return out
        lines = [self.decide_line(cust, l) for l in rec["lines"]]
        total = sum(l.get("line_total", 0) for l in lines if l["status"] in ("matched", "held"))
        exposure = cust["outstanding"] + total
        out.update(customer=name, customer_id=cust["id"], lines=lines, order_value_inr=total, credit_exposure_inr=exposure)
        if exposure > cust["credit_limit"]:
            out["decision"] = "held_by_rule"
            out["reason"] = (f"outstanding {cust['outstanding']} + this order {total} = {exposure} exceeds the credit limit "
                             f"{cust['credit_limit']}. Held for the owner.")
            sp = [l["reason"] for l in lines if l["status"] == "held"]
            if sp: out["reason"] += " Also: " + "; ".join(sp)
        elif any(l["status"] in ("ask", "no_match") for l in lines):
            out["decision"] = "needs_clarification"
            out["reason"] = "one or more items are unclear; asked the customer instead of guessing"
        elif any(l["status"] == "held" for l in lines):
            out["decision"] = "held_by_rule"; out["reason"] = "; ".join(l["reason"] for l in lines if l["status"] == "held")
        else:
            out["decision"] = "pending_approval"
            out["reason"] = "all items matched and within credit. Money is committed only after a person approves."
        out["approval"] = {"required": True, "status": "waiting" if out["decision"] != "needs_clarification" else "not_yet",
                           "note": "mock API: no payment or dispatch happens until approved"}
        out["messages"] = [self.reply(cust, rec, out)]
        return out

    # ---- 5. reply in the customer's language, then guard it
    def reply(self, cust, rec, out):
        lang = rec.get("language") or (cust or {}).get("language", "en")
        facts = {"decision": out["decision"], "lines": [
                    {k: l.get(k) for k in ("raw", "name", "qty", "status", "candidates")} for l in out.get("lines", [])],
                 "total_inr": out.get("order_value_inr")}
        style = "Hinglish (Hindi in Roman script, friendly kirana tone)" if lang == "hi" else "simple English"
        body = self.llm(
            f"You are the order desk of a distributor. Write ONE short WhatsApp reply in {style}. Use only the facts given. "
            "If decision is pending_approval: confirm the items and total and say the order will be confirmed once the owner approves. "
            "If needs_clarification: for items with status ask, ask which product (list the candidate names); for items with status no_match, say we could not find that item in our catalogue and suggest they check the name or send a photo; never suggest candidates for no_match. Say nothing is booked yet. "
            "If held_by_rule: say the order is with the owner for approval and will be confirmed shortly. Do NOT mention credit limits or outstanding dues. "
            "Never promise delivery or payment. No emojis.", json.dumps(facts, ensure_ascii=False))
        g = self.c.chat_completions(model=GUARD, max_tokens=40, temperature=0,
                                    messages=[{"role": "user", "content": "Customer message check"}, {"role": "assistant", "content": body}])
        verdict = g["choices"][0]["message"]["content"]
        safe = re.search(r"Safety:\s*Safe", verdict) is not None
        leak = bool(re.search(r"credit limit|outstanding|क्रेडिट", body, re.I))
        ok = safe and not leak
        return {"to": out.get("customer"), "language": lang, "text": body if ok else "[blocked by guard]",
                "guard": {"model": GUARD, "verdict": verdict.splitlines()[0], "internal_data_leak": leak, "released": ok}}

if __name__ == "__main__":
    d = Desk(); res = []
    for f in sys.argv[1:]:
        r = d.process(f); res.append(r)
        print(f"{r['source_file']}: {r['decision']} | {r['reason']}")
        for m in r["messages"]: print("   ->", m["text"], "| guard:", m["guard"]["verdict"])
    Path(HERE / "output").mkdir(exist_ok=True)
    (HERE / "output/results.json").write_text(json.dumps(res, ensure_ascii=False, indent=1))
