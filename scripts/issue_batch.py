#!/usr/bin/env python3
"""Batch-issue Arabic 360 certificates from a CSV or JSON file.

CSV columns: name,level,marks,grade,teacher,course,statement,date,serial
(Only name and level plus marks or grade are required.)
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import subprocess
import tempfile
from pathlib import Path

import issue_certificate as ic


def load_rows(path: Path) -> list[dict]:
    if path.suffix.lower() == ".json":
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else data.get("students", [])
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def main() -> None:
    parser = argparse.ArgumentParser(description="Batch-issue Arabic 360 certificates.")
    parser.add_argument("input_file", type=Path, help="Path to CSV or JSON student list")
    parser.add_argument("--base-url", default="https://anasazad.github.io/arabic360/")
    parser.add_argument("--no-sheet", action="store_true", help="Skip Google Sheets batch append")
    parser.add_argument("--push", action="store_true", help="Commit and push all generated files to GitHub")
    args = parser.parse_args()

    rows = load_rows(args.input_file)
    if not rows:
        raise SystemExit("No student rows found in input file.")

    base = args.base_url.rstrip("/") + "/"
    registry = json.loads(ic.REGISTRY_JSON.read_text(encoding="utf-8"))
    by_serial = {c["serial"]: c for c in registry.get("certificates", [])}
    sheet_rows = []
    issued_records = []

    for row in rows:
        name = str(row.get("name") or "").strip()
        if not name:
            continue
        level = ic.normalize_level(str(row.get("level") or "Basic"))
        marks_raw = row.get("marks")
        marks = float(marks_raw) if str(marks_raw or "").strip() else None
        grade_raw = str(row.get("grade") or "").strip() or None
        grade = ic.resolve_grade(marks, grade_raw)
        teacher = str(row.get("teacher") or "Mohd Anas Azad").strip()
        course = str(row.get("course") or "Arabic Grammar Course").strip()
        statement = str(row.get("statement") or "").strip() or None
        issue_date = str(row.get("date") or dt.date.today().isoformat()).strip()
        serial = str(row.get("serial") or ic.generate_serial(level, issue_date)).strip().upper()

        verify_url = f"{base}?id={serial}"
        pdf_rel = f"certificates/{serial}.pdf"
        pdf_path = ic.DOCS_DIR / pdf_rel

        ic.render_certificate_pdf(
            serial=serial,
            name=name,
            level=level,
            course=course,
            grade=grade,
            teacher=teacher,
            statement=statement,
            issue_date=issue_date,
            verify_url=verify_url,
            output_pdf=pdf_path,
        )

        record = {
            "serial": serial,
            "name": name,
            "level": level,
            "course": course,
            "grade": grade,
            "teacher": teacher,
            "issue_date": issue_date,
            "status": "Verified",
            "pdf_url": pdf_rel,
            "verify_url": verify_url,
            "pdf_public_url": f"{base}{pdf_rel}",
        }
        by_serial[serial] = record
        issued_records.append(record)

        marks_str = "" if marks is None else str(int(marks) if float(marks).is_integer() else marks)
        sheet_rows.append([
            serial, name, level, course, marks_str, grade,
            issue_date, "Verified", verify_url, record["pdf_public_url"], teacher,
        ])

    registry["certificates"] = list(by_serial.values())
    ic.REGISTRY_JSON.write_text(json.dumps(registry, indent=2) + "\n", encoding="utf-8")

    if not args.no_sheet and sheet_rows:
        ops = [{"op": "append", "range": "Certificates!A1", "data": sheet_rows}]
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as tmp:
            json.dump(ops, tmp)
            tmp_path = Path(tmp.name)
        try:
            subprocess.run(["gsheets", "mutate", "batch", ic.SPREADSHEET_ID, "-f", str(tmp_path)], check=True)
        finally:
            tmp_path.unlink(missing_ok=True)

    if args.push:
        subprocess.run(["git", "-C", str(ic.PROJECT_ROOT), "add", "docs/certificates", str(ic.REGISTRY_JSON)], check=True)
        subprocess.run(["git", "-C", str(ic.PROJECT_ROOT), "commit", "-m", f"Batch issue {len(issued_records)} certificates"], check=True)
        subprocess.run(["git", "-C", str(ic.PROJECT_ROOT), "push", "origin", "main"], check=True)

    print(f"Issued {len(issued_records)} certificates.")


if __name__ == "__main__":
    main()
