#!/usr/bin/env python3
"""Issue an authentic Arabic 360 certificate PDF with QR verification,
update docs/data/certificates.json, and append the record to Google Sheets.
"""

from __future__ import annotations

import argparse
import base64
import datetime as dt
import html
import io
import json
import secrets
import string
import subprocess
import tempfile
from pathlib import Path

import qrcode
import qrcode.image.svg

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DOCS_DIR = PROJECT_ROOT / "docs"
CERTS_DIR = DOCS_DIR / "certificates"
REGISTRY_JSON = DOCS_DIR / "data" / "certificates.json"
TEMPLATE_PATH = PROJECT_ROOT / "templates" / "certificate.html"
LOGO_PATH = DOCS_DIR / "assets" / "arabic360-logo.jpg"

SPREADSHEET_ID = "1tvYg2t_dlcNDfvmxr69M45yqlFuKnUG7ZIE5jB0-8pM"
CHROME_BIN = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"

LEVEL_STYLES = {
    "Basic": {
        "code": "BAS",
        "label": "Basic Level",
        "badge": "Level I · Basic",
        "primary": "#0b5c34",
        "accent": "#4d8b6b",
        "badge_bg": "#e7f4ec",
        "badge_text": "#0b5c34",
    },
    "Intermediate": {
        "code": "INT",
        "label": "Intermediate Level",
        "badge": "Level II · Intermediate",
        "primary": "#074a28",
        "accent": "#b8861d",
        "badge_bg": "#fef5e0",
        "badge_text": "#855b0b",
    },
    "Advanced": {
        "code": "ADV",
        "label": "Advanced Level",
        "badge": "Level III · Advanced",
        "primary": "#04381d",
        "accent": "#c89b3c",
        "badge_bg": "#04381d",
        "badge_text": "#f7e2a3",
    },
}

DEFAULT_GRADE_SCALE = [
    (90, 100, "A+ (Distinction)"),
    (80, 89, "A (Excellent)"),
    (70, 79, "B+ (Very Good)"),
    (60, 69, "B (Good)"),
    (50, 59, "C (Pass)"),
]


def normalize_level(raw: str) -> str:
    val = raw.strip().lower()
    if val.startswith("bas"):
        return "Basic"
    if val.startswith("int"):
        return "Intermediate"
    if val.startswith("adv"):
        return "Advanced"
    raise ValueError(f"Unsupported course level '{raw}'. Use Basic, Intermediate, or Advanced.")


def resolve_grade(marks: float | None, grade: str | None) -> str:
    if grade:
        return grade.strip()
    if marks is None:
        raise ValueError("Provide either --grade or --marks.")
    for low, high, label in DEFAULT_GRADE_SCALE:
        if low <= marks <= high:
            return label
    return "Pass" if marks >= 40 else "Needs Improvement"


def generate_serial(level: str, issue_date: str) -> str:
    year = issue_date[:4]
    code = LEVEL_STYLES[level]["code"]
    alphabet = "23456789ABCDEFGHJKLMNPQRSTUVWXYZ"
    token = "".join(secrets.choice(alphabet) for _ in range(4))
    return f"A360-{code}-{year}-{token}"


def make_qr_svg(url: str) -> str:
    factory = qrcode.image.svg.SvgPathImage
    img = qrcode.make(url, image_factory=factory, box_size=10, border=1)
    buf = io.BytesIO()
    img.save(buf)
    return buf.getvalue().decode("utf-8")


def logo_data_uri() -> str:
    raw = LOGO_PATH.read_bytes()
    b64 = base64.b64encode(raw).decode("ascii")
    return f"data:image/jpeg;base64,{b64}"


def render_certificate_pdf(
    *,
    serial: str,
    name: str,
    level: str,
    course: str,
    grade: str,
    teacher: str,
    issue_date: str,
    verify_url: str,
    output_pdf: Path,
) -> None:
    style = LEVEL_STYLES[level]
    template = TEMPLATE_PATH.read_text(encoding="utf-8")
    grade_short = grade.split()[0] if grade else "A"
    replacements = {
        "{{SERIAL}}": html.escape(serial),
        "{{STUDENT_NAME}}": html.escape(name),
        "{{COURSE_NAME}}": html.escape(course),
        "{{LEVEL_LABEL}}": html.escape(style["label"]),
        "{{LEVEL_BADGE}}": html.escape(style["badge"]),
        "{{GRADE_DISPLAY}}": html.escape(f"Grade Achieved: {grade}"),
        "{{GRADE_SHORT}}": html.escape(grade_short),
        "{{TEACHER_NAME}}": html.escape(teacher),
        "{{ISSUE_DATE}}": html.escape(issue_date),
        "{{VERIFY_URL}}": html.escape(verify_url),
        "{{PRIMARY_COLOR}}": style["primary"],
        "{{ACCENT_COLOR}}": style["accent"],
        "{{BADGE_BG}}": style["badge_bg"],
        "{{BADGE_TEXT}}": style["badge_text"],
        "{{LOGO_URI}}": logo_data_uri(),
        "{{QR_SVG}}": make_qr_svg(verify_url),
    }
    rendered_html = template
    for key, val in replacements.items():
        rendered_html = rendered_html.replace(key, val)

    output_pdf.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", suffix=".html", delete=False, encoding="utf-8") as tmp:
        tmp.write(rendered_html)
        tmp_path = Path(tmp.name)

    try:
        subprocess.run(
            [
                CHROME_BIN,
                "--headless",
                "--disable-gpu",
                "--no-sandbox",
                "--no-pdf-header-footer",
                f"--print-to-pdf={output_pdf}",
                tmp_path.as_uri(),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    finally:
        tmp_path.unlink(missing_ok=True)


def update_registry_json(record: dict) -> None:
    data = json.loads(REGISTRY_JSON.read_text(encoding="utf-8"))
    certs = [c for c in data.get("certificates", []) if c.get("serial") != record["serial"]]
    certs.append(record)
    data["certificates"] = certs
    REGISTRY_JSON.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def append_to_google_sheet(record: dict, marks: float | None) -> None:
    marks_str = "" if marks is None else str(int(marks) if float(marks).is_integer() else marks)
    row = [
        record["serial"],
        record["name"],
        record["level"],
        record["course"],
        marks_str,
        record["grade"],
        record["issue_date"],
        record["status"],
        record["verify_url"],
        record["pdf_public_url"],
        record["teacher"],
    ]
    escaped = [val.replace(",", r"\,") for val in row]
    subprocess.run(
        ["gsheets", "mutate", "append", SPREADSHEET_ID, "Certificates!A1", ",".join(escaped)],
        check=True,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Issue an Arabic 360 certificate.")
    parser.add_argument("--name", required=True, help="Student full name")
    parser.add_argument("--level", required=True, help="Basic, Intermediate, or Advanced")
    parser.add_argument("--course", default="Arabic Grammar Course", help="Course title")
    parser.add_argument("--marks", type=float, default=None, help="Numeric marks (0-100)")
    parser.add_argument("--grade", default=None, help="Explicit grade string (overrides marks scale)")
    parser.add_argument("--teacher", default="Mufti Ikrama Qasmi", help="Teacher signatory name")
    parser.add_argument("--date", default=dt.date.today().isoformat(), help="Issue date YYYY-MM-DD")
    parser.add_argument("--serial", default=None, help="Optional custom serial number")
    parser.add_argument(
        "--base-url",
        default="https://anasazad.github.io/arabic360/",
        help="Public verification portal base URL",
    )
    parser.add_argument("--no-sheet", action="store_true", help="Skip appending to Google Sheets")
    parser.add_argument("--push", action="store_true", help="Commit and push certificate & registry to GitHub")
    args = parser.parse_args()

    level = normalize_level(args.level)
    grade = resolve_grade(args.marks, args.grade)
    teacher = args.teacher.strip()
    serial = (args.serial or generate_serial(level, args.date)).strip().upper()
    base = args.base_url.rstrip("/") + "/"
    verify_url = f"{base}?id={serial}"
    pdf_rel = f"certificates/{serial}.pdf"
    pdf_path = DOCS_DIR / pdf_rel

    render_certificate_pdf(
        serial=serial,
        name=args.name.strip(),
        level=level,
        course=args.course.strip(),
        grade=grade,
        teacher=teacher,
        issue_date=args.date,
        verify_url=verify_url,
        output_pdf=pdf_path,
    )

    record = {
        "serial": serial,
        "name": args.name.strip(),
        "level": level,
        "course": args.course.strip(),
        "grade": grade,
        "teacher": teacher,
        "issue_date": args.date,
        "status": "Verified",
        "pdf_url": pdf_rel,
        "verify_url": verify_url,
        "pdf_public_url": f"{base}{pdf_rel}",
    }
    update_registry_json(record)

    if not args.no_sheet:
        append_to_google_sheet(record, args.marks)

    if args.push:
        subprocess.run(
            ["git", "-C", str(PROJECT_ROOT), "add", str(pdf_path), str(REGISTRY_JSON)],
            check=True,
        )
        subprocess.run(
            ["git", "-C", str(PROJECT_ROOT), "commit", "-m", f"Issue certificate {serial} for {record['name']}"],
            check=True,
        )
        subprocess.run(
            ["git", "-C", str(PROJECT_ROOT), "push", "origin", "main"],
            check=True,
        )

    print(json.dumps(record, indent=2))


if __name__ == "__main__":
    main()
