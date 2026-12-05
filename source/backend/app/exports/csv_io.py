"""Template-driven CSV writers + strict validators for level1.csv / level2.csv.

* Read the ORIGINAL template; fill only the json/answer column; keep header, row order, IDs, questions.
* UTF-8, csv module quoting (quotes doubled automatically), one-line JSON.
* Refuse to write if any cell would be empty or a JSON object fails schema validation.
"""
from __future__ import annotations

import csv
import io
import json
import os
import tempfile
from pathlib import Path

from app.schemas.official import LEVEL1_KEYS, Level1

L1_HEADER = ["bill_id", "json"]
L2_HEADER = ["bill_id", "question_id", "question", "answer"]


class ExportError(RuntimeError):
    pass


def read_template(path: Path, header: list[str]) -> list[dict]:
    with open(path, newline="", encoding="utf-8-sig") as f:
        r = csv.DictReader(f)
        if r.fieldnames != header:
            raise ExportError(f"{path.name}: unexpected header {r.fieldnames}, expected {header}")
        return list(r)


def _atomic_write(path: Path, header: list[str], rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=header, quoting=csv.QUOTE_MINIMAL, lineterminator="\n")
    w.writeheader()
    for row in rows:
        w.writerow({k: row[k] for k in header})
    fd, tmp = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8", newline="") as f:
        f.write(buf.getvalue())
    os.replace(tmp, path)


def write_level1(template: Path, out: Path, json_by_bill: dict[str, str]) -> None:
    rows = read_template(template, L1_HEADER)
    missing = [r["bill_id"] for r in rows if not json_by_bill.get(r["bill_id"])]
    if missing:
        raise ExportError(f"No successful extraction for: {missing}. Refusing to write incomplete level1.csv.")
    for r in rows:
        line = json_by_bill[r["bill_id"]]
        if "\n" in line:
            raise ExportError(f"{r['bill_id']}: JSON must be one line")
        validate_level1_json(line)
        r["json"] = line
    _atomic_write(out, L1_HEADER, rows)


def write_level2(template: Path, out: Path, answers: dict[tuple[str, str], str]) -> None:
    rows = read_template(template, L2_HEADER)
    missing = [(r["bill_id"], r["question_id"]) for r in rows if not (answers.get((r["bill_id"], r["question_id"])) or "").strip()]
    if missing:
        raise ExportError(f"Missing answers for {len(missing)} rows, e.g. {missing[:5]}. Refusing to write level2.csv.")
    for r in rows:
        r["answer"] = " ".join(answers[(r["bill_id"], r["question_id"])].split())  # single line, tidy spaces
    _atomic_write(out, L2_HEADER, rows)


def validate_level1_json(line: str) -> dict:
    obj = json.loads(line)
    if list(obj.keys()) != LEVEL1_KEYS:
        raise ExportError(f"Level 1 keys mismatch: {list(obj.keys())}")
    for k, v in obj.items():
        if isinstance(v, str) and k not in ("provider", "tariff", "bill_month", "reading_date", "issue_date", "due_date"):
            raise ExportError(f"{k} must not be a quoted string")
    Level1.model_validate(obj)
    return obj


def validate_outputs(output_dir: Path, l1_template: Path, l2_template: Path) -> list[str]:
    """Return a list of problems (empty = valid)."""
    problems: list[str] = []
    for name, tpl, header, col in (("level1.csv", l1_template, L1_HEADER, "json"),
                                   ("level2.csv", l2_template, L2_HEADER, "answer")):
        p = output_dir / name
        if not p.exists():
            problems.append(f"{name} missing")
            continue
        raw = p.read_bytes()
        try:
            raw.decode("utf-8")
        except UnicodeDecodeError:
            problems.append(f"{name} is not UTF-8")
        got = read_template(p, header)
        exp = read_template(tpl, header)
        if len(got) != len(exp):
            problems.append(f"{name}: {len(got)} rows, expected {len(exp)}")
        for g, e in zip(got, exp):
            for k in header:
                if k != col and g[k] != e[k]:
                    problems.append(f"{name}: changed {k} {g[k]!r} != {e[k]!r}")
            if not (g[col] or "").strip():
                problems.append(f"{name}: empty {col} for {g['bill_id']} {g.get('question_id', '')}")
            if col == "json":
                try:
                    validate_level1_json(g[col])
                except Exception as ex:  # noqa: BLE001
                    problems.append(f"level1.csv {g['bill_id']}: invalid JSON ({ex})")
    return problems
