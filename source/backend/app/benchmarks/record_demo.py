"""Record a demo video (.webm) of the real running app with Playwright (headless Chromium).

Prerequisites: backend on :8000 and frontend on :3000 (README section 4).
Usage (from source/backend):  python -m app.benchmarks.record_demo ../../demo
Shows: overview captions, uploading a bill image, extracted Level 1 details, charges, history, verification,
answers to several questions, and generating both CSV files. Captions are overlaid by the script only.
"""
from __future__ import annotations

import shutil
import sys
import time
from pathlib import Path

from playwright.sync_api import Page, sync_playwright

ROOT = Path(__file__).resolve().parents[3]  # .../source
BASE = "http://127.0.0.1:3000"


def caption(pg: Page, text: str, hold_ms: int = 3500):
    pg.evaluate(
        """(t) => {
          let el = document.getElementById('__demo_caption');
          if (!el) { el = document.createElement('div'); el.id='__demo_caption';
            Object.assign(el.style, {position:'fixed', left:'50%', bottom:'18px', transform:'translateX(-50%)',
              background:'rgba(15,23,42,0.92)', color:'white', padding:'12px 18px', borderRadius:'12px',
              font:'600 18px system-ui, sans-serif', zIndex: 99999, maxWidth:'80%', textAlign:'center',
              boxShadow:'0 6px 24px rgba(0,0,0,.25)'});
            document.body.appendChild(el); }
          el.textContent = t; }""", text)
    pg.wait_for_timeout(hold_ms)


def main(out_dir: Path, bill_file: str = "data/test/bills/KESC_0002.png") -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    tmp = out_dir / "_raw"
    with sync_playwright() as p:
        b = p.chromium.launch()
        ctx = b.new_context(viewport={"width": 1440, "height": 900}, record_video_dir=str(tmp),
                            record_video_size={"width": 1440, "height": 900})
        pg = ctx.new_page()
        pg.goto(BASE, wait_until="networkidle")
        caption(pg, "WattWise AI — reads K-Electric, LESCO and IESCO bills, extracts the details and answers questions.", 5000)
        caption(pg, "Two independent AI readers (Gemini Flash-Lite + GPT-5 mini) + local PaddleOCR, cross-checked field by field.", 5000)
        caption(pg, "Step 1: upload a bill image (here a K-Electric test bill).", 2500)
        pg.locator("input[type=file]").set_input_files(str(ROOT / bill_file))
        pg.get_by_role("tab", name="Overview").wait_for(timeout=600_000)
        pg.wait_for_timeout(1000)
        caption(pg, "Step 2: the original image stays on the left; all Level 1 fields appear on the right.", 5000)
        pg.mouse.wheel(0, 500); pg.wait_for_timeout(2500); pg.mouse.wheel(0, -500)
        pg.get_by_role("tab", name="Charges").click()
        caption(pg, "Every charge and tax line as printed, typed by section, with plain-English explanations.", 5000)
        pg.get_by_role("tab", name="History").click()
        caption(pg, "Consumption history read from the bar chart, payment records, and a labelled forecast.", 5000)
        pg.get_by_role("tab", name="Verification").click()
        caption(pg, "Verification: each field's readings per model, local-OCR confirmation and arithmetic checks.", 5500)
        pg.get_by_role("tab", name="Ask AI").click()
        caption(pg, "Step 3: ask questions — maths is done in code; the AI only words the answer; numbers are verified.", 4000)
        for q in ("Q3:", "Q4:", "Q10:"):
            pg.get_by_role("button", name=q, exact=False).first.click()
            pg.get_by_text("numbers checked against bill facts").or_(pg.get_by_text("unverified")).nth(
                ("Q3:", "Q4:", "Q10:").index(q)).wait_for(timeout=180_000)
            pg.wait_for_timeout(2500)
        pg.get_by_label("Your question").fill("How much of my bill is taxes?")
        pg.get_by_role("button", name="Ask", exact=True).click()
        pg.wait_for_timeout(6000)
        pg.mouse.wheel(0, 1200)
        caption(pg, "Free-form questions are routed to typed tools or answered strictly from the bill's facts.", 4500)
        pg.get_by_role("button", name="Generate CSVs").click()
        caption(pg, "Step 4: generate level1.csv and level2.csv for all 10 test bills (same pipeline as the CLI).", 3000)
        pg.get_by_role("button", name="Run batch (reuse cached results)").click()
        t0 = time.time()
        while time.time() - t0 < 900:
            if pg.get_by_role("button", name="level2.csv").count() and pg.get_by_text("Job").count() and \
                    pg.get_by_text("succeeded").count():
                break
            pg.wait_for_timeout(2000)
        pg.wait_for_timeout(2000)
        caption(pg, "Both CSVs generated and validated (10 + 120 rows) — ready to download.", 5000)
        caption(pg, "CLI equivalent: python -m app.cli batch … — see README. Thanks for watching!", 4000)
        video = pg.video.path()
        ctx.close()
        b.close()
    dest = out_dir / "demo.webm"
    shutil.move(video, dest)
    shutil.rmtree(tmp, ignore_errors=True)
    print(dest, dest.stat().st_size // 1024, "KB")
    return dest


if __name__ == "__main__":
    main(Path(sys.argv[1]))
