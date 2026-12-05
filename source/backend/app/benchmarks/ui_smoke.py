"""End-to-end browser smoke test of the UI against the real backend (Playwright, headless Chromium).

Usage (backend on :8000 and frontend on :3000 running):  python -m app.benchmarks.ui_smoke OUT_DIR [BILL_ID]
Selects a dataset bill, waits for extraction, visits every tab, asks a question, opens the export panel,
and saves a screenshot per step. Exits non-zero on any failure or browser console error.
"""
from __future__ import annotations

import sys
from pathlib import Path

from playwright.sync_api import sync_playwright


def main(out: Path, bill: str = "KESC_0008", base: str = "http://127.0.0.1:3000") -> int:
    out.mkdir(parents=True, exist_ok=True)
    errors: list[str] = []
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport={"width": 1600, "height": 1000})
        pg.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        pg.goto(base, wait_until="networkidle")
        pg.screenshot(path=str(out / "01_home.png"))
        pg.get_by_role("button", name=bill).first.click()
        pg.get_by_role("tab", name="Overview").wait_for(timeout=600_000)
        pg.wait_for_timeout(1500)
        pg.screenshot(path=str(out / "02_overview.png"), full_page=True)
        for i, tab in enumerate(["Charges", "History", "Verification"], start=3):
            pg.get_by_role("tab", name=tab).click()
            pg.wait_for_timeout(2500)
            pg.screenshot(path=str(out / f"0{i}_{tab.lower()}.png"), full_page=True)
        pg.get_by_role("tab", name="Ask AI").click()
        pg.get_by_role("button", name="Q2:", exact=False).first.click()
        pg.get_by_text("numbers checked against bill facts").or_(pg.get_by_text("unverified")).first.wait_for(timeout=180_000)
        pg.get_by_label("Your question").fill("How much of my bill is taxes?")
        pg.get_by_role("button", name="Ask", exact=True).click()
        pg.wait_for_timeout(15000)
        pg.screenshot(path=str(out / "06_ask.png"), full_page=True)
        pg.get_by_role("button", name="Generate CSVs").click()
        pg.wait_for_timeout(2500)
        pg.screenshot(path=str(out / "07_export.png"), full_page=True)
        b.close()
    errs = [e for e in errors if "favicon" not in e]
    print("console errors:", errs or "none")
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1]), *(sys.argv[2:3] or [])))
