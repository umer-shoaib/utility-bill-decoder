"""Typer CLI. Run from source/backend:  python -m app.cli --help"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import typer

app = typer.Typer(add_completion=False, help="Utility Bill Decoder — extraction, Q&A, batch CSV generation.")

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")


@app.callback()
def _main():
    """Utility Bill Decoder CLI."""


@app.command()
def extract(image: Path = typer.Option(..., "--image", exists=True, dir_okay=False),
            fresh: bool = typer.Option(False, "--fresh", help="ignore caches and call models again"),
            verbose: bool = typer.Option(False, "--verbose")):
    """Extract Level 1 JSON from a single bill image."""
    from app.service import process_bill

    res = process_bill(image.read_bytes(), image.name, fresh=fresh, progress=lambda s: typer.echo(f"  .. {s}", err=True))
    if res["status"] != "succeeded":
        typer.echo(json.dumps(res["errors"], indent=1), err=True)
        raise typer.Exit(1)
    typer.echo(json.dumps(res["level1"], ensure_ascii=False))
    if verbose:
        for d in res["decisions"]:
            if d["status"] != "agreed":
                typer.echo(f"  [{d['status']}] {d['field']}: {json.dumps(d.get('alternatives', d), default=str)[:400]}", err=True)
        for r in res["rules"]:
            if r["status"] == "fail":
                typer.echo(f"  [rule fail] {r['rule']}: {r['detail']}", err=True)
        if res["errors"]:
            typer.echo(f"  errors: {res['errors']}", err=True)


@app.command()
def batch(bills_dir: Path = typer.Option(..., "--bills-dir", exists=True, file_okay=False),
          level1_template: Path = typer.Option(..., "--level1-template", exists=True, dir_okay=False),
          level2_template: Path = typer.Option(..., "--level2-template", exists=True, dir_okay=False),
          output_dir: Path = typer.Option(..., "--output-dir"),
          fresh: bool = typer.Option(False, "--fresh", help="bypass all caches (re-run every model and OCR call)"),
          reuse: bool = typer.Option(False, "--reuse-extractions", help="reuse stored successful extractions")):
    """Process a folder of bills and write level1.csv and level2.csv from the templates."""
    from app.batch import run_batch
    from app.exports.csv_io import ExportError, validate_outputs

    try:
        out = run_batch(bills_dir, level1_template, level2_template, output_dir, fresh=fresh, reuse_results=reuse,
                        progress=lambda m: typer.echo(m, err=True))
    except ExportError as e:
        typer.echo(f"BATCH FAILED: {e}", err=True)
        raise typer.Exit(2)
    problems = validate_outputs(output_dir, level1_template, level2_template)
    typer.echo(json.dumps(out["summary"], indent=1))
    if problems:
        typer.echo("VALIDATION PROBLEMS:\n" + "\n".join(problems), err=True)
        raise typer.Exit(3)
    typer.echo("Both CSV files written and validated.", err=True)


@app.command()
def validate(output_dir: Path = typer.Option(..., "--output-dir", exists=True, file_okay=False),
             level1_template: Path = typer.Option(..., "--level1-template", exists=True),
             level2_template: Path = typer.Option(..., "--level2-template", exists=True)):
    """Validate generated CSVs against the original templates (rows, order, IDs, JSON schema, no blanks)."""
    from app.exports.csv_io import validate_outputs

    problems = validate_outputs(output_dir, level1_template, level2_template)
    if problems:
        typer.echo("\n".join(problems))
        raise typer.Exit(1)
    typer.echo("OK: level1.csv and level2.csv are valid.")


@app.command()
def benchmark(train_dir: Path = typer.Option(..., "--train-dir", exists=True, file_okay=False),
              experiments: str = typer.Option("E01,E02,E04,E05,E09", "--experiments"),
              out: Path = typer.Option(Path("../reports/benchmark.json"), "--out")):
    """Run labelled benchmark experiments on the training bills."""
    from app.benchmarks.runner import run_benchmark

    rep = run_benchmark(train_dir, [e.strip() for e in experiments.split(",")], out)
    for ex, r in rep.items():
        typer.echo(f"{ex} {r['config']['label']}: {json.dumps(r['aggregate'])}")
        for b, errs in r["errors"].items():
            for e in errs:
                typer.echo(f"    {b}: {e}")


@app.command()
def ask(bill_id: str = typer.Option(..., "--bill-id", help="a processed bill id (see cache/results)"),
        question: str = typer.Option(..., "--question")):
    """Ask any question about an already-processed bill."""
    from app.batch import facts_for
    from app.reasoning.router import ask as ask_fn
    from app.service import load_result

    r = load_result(bill_id)
    if not r or r.get("status") != "succeeded":
        typer.echo(f"No successful extraction stored for {bill_id}. Run `extract` first.", err=True)
        raise typer.Exit(1)
    res = ask_fn(facts_for(r), question, run_id=r["run_id"])
    typer.echo(res["answer"])
    typer.echo(f"  [intent={res['intent']} method={res['method']} verified={res['verified']}]", err=True)


@app.command()
def models():
    """List models available to the configured API keys (connectivity / quota smoke test)."""
    from app.config import get_settings

    s = get_settings()
    if s.openai_api_key:
        try:
            from openai import OpenAI
            ids = sorted(m.id for m in OpenAI(api_key=s.openai_api_key).models.list())
            typer.echo(f"OpenAI: {len(ids)} models; primary '{s.primary_model}' available: {s.primary_model in ids}")
        except Exception as e:  # noqa: BLE001
            typer.echo(f"OpenAI error: {str(e)[:200]}")
    else:
        typer.echo("OpenAI: OPENAI_API_KEY missing")
    if s.gemini_api_key:
        try:
            from google import genai
            ids = [m.name.split("/")[-1] for m in genai.Client(api_key=s.gemini_api_key).models.list()]
            for m in (s.secondary_model, s.tiebreak_model):
                typer.echo(f"Gemini: '{m}' listed: {m in ids}")
        except Exception as e:  # noqa: BLE001
            typer.echo(f"Gemini error: {str(e)[:200]}")
    else:
        typer.echo("Gemini: GEMINI_API_KEY missing")


if __name__ == "__main__":
    app()
