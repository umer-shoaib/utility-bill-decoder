"""Quick E01/E02 model screening on training bills (single full-image call per model)."""
import json, sys
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, sys.argv[1])
from app.preprocessing.quality import load_image
from app.llm.client import ImageInput
from app.extraction.full_image import extract_full_image
from app.extraction.normalizer import to_level1
from app.extraction.parsing import parse_amount
from app.benchmarks.scoring import score_bill, aggregate, score_history

data_dir = sys.argv[2]
models = [m.split(":") for m in sys.argv[3].split(",")]
labels = json.load(open(f"{data_dir}/train/labels/level1_labels.json"))
bills = {"IESCO_0004": "jpg", "KESC_0004": "png", "KESC_0008": "png", "LESCO_0005": "png", "LESCO_0006": "png"}
imgs = {}
for b, ext in bills.items():
    li = load_image(open(f"{data_dir}/train/bills/{b}.{ext}", "rb").read())
    imgs[b] = ImageInput(li.png_bytes(), "image/png", li.sha256, b)

def run(pm, b):
    p, m = pm
    try:
        r = extract_full_image(imgs[b], p, m)
        return pm, b, r, None
    except Exception as e:
        return pm, b, None, str(e)[:200]

jobs = [(tuple(pm), b) for pm in models for b in bills]
with ThreadPoolExecutor(8) as ex:
    res = list(ex.map(lambda j: run(*j), jobs))
by = {}
for pm, b, r, err in res:
    by.setdefault(pm, {})[b] = (r, err)
for pm, d in by.items():
    results, hist, lat = {}, [], []
    for b, (r, err) in d.items():
        if err:
            print(pm, b, "ERROR", err); continue
        pred = json.loads(to_level1(r.data).to_json_line())
        results[b] = score_bill(pred, labels[b]["level1"])
        ph = {h["month"]: parse_amount(h["units"]) for h in r.data.get("usage_history", []) if h.get("month")}
        hist.append(score_history(ph, labels[b]["usage_history"]))
        lat.append(r.duration_ms)
    agg = aggregate(results)
    print(f"\n=== {pm[0]}:{pm[1]}  {agg}  history={sum(h['correct'] for h in hist)}/{sum(h['gold'] for h in hist)}  max_ms={max(lat) if lat else None}")
    for b, s in results.items():
        if s["wrong"] or s["missing"] or s["hallucinated"]:
            print("  ", b, "missing", s["missing"], "halluc", s["hallucinated"])
            for w in s["wrong"]:
                print("     ", w)
