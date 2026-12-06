"""Build the submission ZIP:  your-submission.zip = output/ + source/ (+ demo/ if present).

Usage (from utility-bill-decoder/):  source/.venv/Scripts/python source/tools/package_submission.py ../your-submission.zip [--github]

Excludes secrets and dependencies (.env, .venv, node_modules, .next, __pycache__, caches of tools), local
databases and copied images. The pipeline's own model/OCR cache (cache/llm, cache/ocr: JSON) IS included so a
re-run reproduces the submitted CSVs without new API calls; only entries from allowed models are kept.
Refuses to build if an API key appears in any packaged text file.
"""
from __future__ import annotations

import json
import re
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]          # utility-bill-decoder/
SRC = ROOT / "source"
EXCLUDE_DIRS = {".venv", "venv", "node_modules", ".next", "__pycache__", ".pytest_cache", ".git", "originals",
                "results", "_raw", "out", "build", "dist"}
EXCLUDE_FILES = {".env", "app.db", "tsconfig.tsbuildinfo", "uvicorn.log", "next.log", "batch_run1.log",
                 "_kesc8_gpt55.json", "next-env.d.ts"}
ALLOWED = {"gemini-3.5-flash", "gemini-3.5-flash-lite", "gemini-3.1-flash", "gemini-3.1-flash-lite", "gpt-4.1-mini",
           "gpt-5-mini", "claude-haiku-4-5"}
KEY_RE = re.compile(r"sk-proj-[A-Za-z0-9_\-]{20,}|AQ\.[A-Za-z0-9_\-]{20,}|AIza[0-9A-Za-z_\-]{30,}")
TEXT_EXT = {".py", ".ts", ".tsx", ".js", ".mjs", ".json", ".jsonl", ".md", ".txt", ".csv", ".yaml", ".yml", ".css",
            ".html", ".example", ".log", ".toml", ".cfg", ".ini"}


def keep(p: Path) -> bool:
    rel = p.relative_to(ROOT)
    if any(part in EXCLUDE_DIRS for part in rel.parts):
        return False
    if p.name in EXCLUDE_FILES or p.name.startswith(".env") and p.name != ".env.example":
        return False
    if rel.parts[:2] == ("source", "logs") and p.suffix == ".jsonl":
        return False  # raw traces (exported, sanitised copy lives in ai_usage/api_interactions.jsonl)
    if rel.parts[:3] == ("source", "cache", "llm"):
        try:
            return json.loads(p.read_text(encoding="utf-8")).get("model") in ALLOWED
        except Exception:  # noqa: BLE001
            return False
    return True


def main(out: Path, with_source: bool = True) -> None:
    files = [p for p in sorted((ROOT / "output").rglob("*")) if p.is_file()]
    if with_source:
        files += [p for p in sorted(SRC.rglob("*")) if p.is_file() and keep(p)]
    demo = ROOT / "demo"
    if demo.exists():
        files += [p for p in sorted(demo.rglob("*")) if p.is_file() and p.suffix.lower() in (".mp4", ".webm", ".mov")]
    leaks = []
    for p in files:
        if p.suffix.lower() in TEXT_EXT or p.name.endswith(".example"):
            if KEY_RE.search(p.read_text(encoding="utf-8", errors="ignore")):
                leaks.append(str(p.relative_to(ROOT)))
    if leaks:
        sys.exit(f"REFUSING to package: API key pattern found in {leaks}")
    out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for p in files:
            z.write(p, p.relative_to(ROOT).as_posix())
    size = out.stat().st_size / 1e6
    print(f"{out} — {len(files)} files, {size:.1f} MB")


if __name__ == "__main__":
    # --github: code is shared via the public repo, so the ZIP holds only output/ (and demo/)
    main(Path(sys.argv[1]).resolve(), with_source="--github" not in sys.argv)
