"""Credits SIE charged to process each demo case end to end (1 credit = $0.00001, per superlinked.com/docs/cloud/faq).
Usage: SIE_API_KEY_FILE=... python eval/cost.py"""
import json, sys, glob
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent)); sys.path.insert(0, str(Path(__file__).resolve().parent))
import orderdesk as od
from run_eval import meter, CREDITS
d = od.Desk(); meter(d.c)
setup = None
CREDITS[0] = 0
rows = []
for f in sorted(glob.glob(str(Path(__file__).resolve().parent.parent / "samples/case*"))):
    CREDITS[0] = 0; r = d.process(f)
    rows.append({"case": Path(f).name, "format": r["format"], "decision": r["decision"], "credits": CREDITS[0], "usd": round(CREDITS[0] * 1e-5, 5)})
    print(rows[-1])
tot = sum(x["credits"] for x in rows)
print({"mean_credits": tot / len(rows), "mean_usd": round(tot / len(rows) * 1e-5, 5)})
Path(__file__).with_name("cost.json").write_text(json.dumps(rows, indent=1))
