"""End-to-end test: runs the five sample inputs through the live SIE pipeline and checks the five demo cases."""
from pathlib import Path
from orderdesk import Desk

S = Path(__file__).parent / "samples"

def test_all_cases():
    d = Desk()
    r = {f.name[:5]: d.process(f) for f in sorted(S.glob("case*"))}
    # case1 English text: clean match, waits for approval
    assert r["case1"]["decision"] == "pending_approval" and all(l["status"] == "matched" for l in r["case1"]["lines"])
    # case2 Hinglish text: bare brand is ambiguous, asks
    assert r["case2"]["decision"] == "needs_clarification" and r["case2"]["lines"][0]["status"] == "ask"
    # case3 Hindi voice note: garbled speech still matched to the right SKUs
    skus = {l.get("sku") for l in r["case3"]["lines"]}
    assert {"PARLEG-GLU-12", "TATA-SALT-1KG"} <= skus and r["case3"]["decision"] == "pending_approval"
    # case4 PDF: unknown item is reported as no match, not guessed
    assert [l["status"] for l in r["case4"]["lines"]].count("no_match") == 1
    # case5 photo: credit rule holds the order
    assert r["case5"]["decision"] == "held_by_rule"
    # guard ran on every outbound message and nothing internal leaked
    for x in r.values():
        for m in x["messages"]:
            assert m["guard"]["released"] and not m["guard"]["internal_data_leak"]
    # nothing commits money without a person
    assert all(x["approval"]["required"] for x in r.values() if "approval" in x)
    # formats and languages
    assert len({x["format"] for x in r.values()}) >= 3 and {"en", "hi"} <= {x["language"] for x in r.values()}
