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
CALLIGRAPHY_PATH = DOCS_DIR / "assets" / "arabic360-calligraphy.png"
COFOUNDER_SIG_PATH = DOCS_DIR / "assets" / "gulnaz-signature.png"

SPREADSHEET_ID = "1tvYg2t_dlcNDfvmxr69M45yqlFuKnUG7ZIE5jB0-8pM"
CHROME_BIN = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"

LEVEL_STYLES = {
    "Basic": {
        "code": "BAS",
        "label": "Basic Level",
        "badge": "Level I · Basic",
        "competency": "This certificate testifies that the student can form nominal sentences and understand simple nominal sentences.",
        "primary": "#0b5c34",
        "accent": "#4d8b6b",
        "badge_bg": "#e7f4ec",
        "badge_text": "#0b5c34",
    },
    "Intermediate": {
        "code": "INT",
        "label": "Intermediate Level",
        "badge": "Level II · Intermediate",
        "competency": "This certificate testifies that the student can construct and comprehend intermediate Arabic nominal and verbal sentences with grammatical accuracy.",
        "primary": "#074a28",
        "accent": "#b8861d",
        "badge_bg": "#fef5e0",
        "badge_text": "#855b0b",
    },
    "Advanced": {
        "code": "ADV",
        "label": "Advanced Level",
        "badge": "Level III · Advanced",
        "competency": "This certificate testifies that the student can analyze and compose advanced Arabic grammatical structures and complex expressions.",
        "primary": "#04381d",
        "accent": "#c89b3c",
        "badge_bg": "#04381d",
        "badge_text": "#f7e2a3",
    },
}

DEFAULT_GRADE_SCALE = [
    (90, 100, "A+"),
    (80, 89.999, "A"),
    (70, 79.999, "B"),
    (50, 69.999, "C"),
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


ANAS_SIGNATURE_SVG = """<svg viewBox="0 0 165 135" xmlns="http://www.w3.org/2000/svg" aria-label="Mohd Anas Azad Signature">
  <g transform="rotate(8.18 82 67)">
    <path fill="#097011" d="m0,0m34.9,82.6c4.2,-20.5 4.3,-30.3 4.1,-38.8c-0.1,-8.7 -0.7,-19 -1.8,-26.1c-0.8,-5.1 -3.6,-10.9 -3.2,-12.7c0.1,-0.6 0.5,-1 0.9,-1c0.3,-0.1 0.8,0.2 1.1,0.7c0.5,0.8 -0.1,2.9 0.3,4.7c0.7,2.7 2.2,5.1 4.5,9.5c5.5,10.8 25.3,44.2 30.3,54.5c1.9,3.9 4,7.2 3.5,8.2c-0.3,0.5 -0.9,0.6 -1.6,0.4c-2.2,-0.6 -7.6,-7.5 -11.3,-10.5c-3,-2.5 -5.8,-4.4 -8.8,-6.4c-3.1,-2.1 -6.3,-4.2 -9.6,-5.7c-3.2,-1.4 -6.1,-2.4 -9.9,-3.2c-4.6,-0.9 -12.2,-2.1 -16.1,-1.5c-2.3,0.4 -3.5,1.2 -5.4,2.4c-2.4,1.5 -6.6,6.9 -7.5,6.6c-0.3,-0.1 -0.5,-1.2 -0.3,-1.5c0.6,-0.6 3.8,0.5 6.1,0.2c3.1,-0.3 7.1,-1.6 11.1,-3.1c4.8,-1.8 10.4,-4.6 15.6,-7.5c5.5,-3.2 9.8,-6.2 16.3,-10.8c10.5,-7.4 31.1,-24.2 39.9,-30.4c4.1,-2.8 7.9,-6.2 9.4,-5.9c0.6,0.1 1,0.7 1,1.4c0,2.1 -6.9,8.2 -9.6,12.2c-2.5,3.5 -4.4,6.8 -6.3,10.4c-2,3.7 -3.9,7.4 -5.2,11.6c-1.5,4.4 -4.4,11.7 -3,14.4c0.8,1.7 3.2,1.9 5.4,2.5c3,0.8 6,1 10.9,1.1c10.2,0.1 43,-5.5 47.1,-3.8c0.7,0.3 1.1,0.7 1,1.2c-0.2,1.7 -7.8,4.9 -14.5,8.6c-14.2,7.8 -47.7,23.6 -67.7,34.3c-16.3,8.7 -41.5,26.1 -43.8,24.7c-0.4,-0.2 -0.2,-1.7 0.1,-1.8c0.2,-0.1 1.4,0.6 1.4,0.9c0,0.3 -1.1,1.1 -1.4,1c-0.2,-0.2 -0.5,-1.1 -0.1,-1.9c2.1,-3.9 26.2,-15.5 42.9,-24.6c22.8,-12.5 76.4,-43.5 82.1,-42.4c0.7,0.1 1.2,0.8 1,1.2c-0.4,1.3 -12.7,2 -19.9,2.7c-8.6,0.8 -21,2.1 -28.4,1.9c-4.7,-0.1 -8.4,-0.3 -11.6,-1.3c-2.3,-0.8 -4.9,-1.6 -5.8,-3.3c-1,-1.6 -0.2,-4.1 0.2,-6.5c0.3,-2.9 1.1,-6.4 2.2,-9.7c1.3,-3.8 3.4,-8 5.3,-11.8c2,-3.7 3.9,-7.1 6.5,-10.6c2.9,-4.1 8.5,-12 10.2,-12.4c0.4,-0.1 0.9,0.2 1,0.5c0.2,0.3 0.1,0.7 -0.3,1.3c-2.6,4.1 -36.8,27.7 -48.9,36.2c-6.9,4.8 -11,7.7 -16.5,10.9c-5.3,2.9 -11,5.8 -16,7.7c-4.2,1.5 -8.6,2.9 -11.8,3.1c-2.2,0.2 -4.8,0 -5.6,-0.7c-0.4,-0.3 -0.5,-0.8 -0.4,-1.3c0.2,-0.9 1.7,-2.7 2.8,-3.9c1.2,-1.2 2.7,-2.3 4.3,-3.2c1.9,-1.1 3.6,-2.2 6.2,-2.6c4.1,-0.6 11.9,0.6 16.7,1.6c3.9,0.8 7,1.9 10.3,3.4c3.3,1.5 6.6,3.7 9.7,5.8c3.2,2 6,3.9 9.1,6.5c3.7,3.2 11.9,10.7 11.5,11.6c-0.2,0.4 -1.3,0.5 -2.2,0c-5.1,-3.2 -27.5,-50 -33.5,-61.9c-2.3,-4.6 -3.8,-7.1 -4.5,-9.9c-0.5,-1.9 -0.7,-3.9 -0.4,-4.8c0.2,-0.5 0.5,-1 0.9,-1c0.5,-0.1 1.3,1.1 1.9,2.2c1.1,2.2 1.7,6.7 2.4,11.3c0.9,6.9 1.7,17.6 1.8,26.3c0.2,8.6 0.1,18.6 -0.9,25.8c-0.8,5.3 -2,11.9 -3.3,13.6c-0.4,0.5 -1,0.7 -1.3,0.6c-0.3,-0.1 -0.6,-1.2 -0.6,-1.2"/>
    <path fill="#097011" transform="translate(-4, 58)" d="m0,0m60.2,43.9c-50.1,28 -53,31.3 -54.8,31.5c-0.6,0.1 -1.2,-0.1 -1.4,-0.4c-0.2,-0.3 -0.1,-0.7 0.4,-1.3c2.8,-3.6 29.8,-17.4 48,-27.3c23.2,-12.8 73.9,-41.9 80.1,-42.4c0.8,0 1.2,0.2 1.4,0.5c0.1,0.3 -0.3,1.3 -0.6,1.3c-0.3,0.1 -1.4,-1 -1.3,-1.2c0.1,-0.2 1.6,-0.4 1.8,-0.2c0.2,0.2 0.1,0.8 -0.4,1.4c-3,3.7 -32.5,16.3 -51.3,26.4c-23.1,12.5 -70.7,42.2 -76.7,43.2c-0.7,0.2 -1.1,0.1 -1.3,-0.2c-0.2,-0.2 -0.2,-0.8 0.1,-1.3c0.8,-1.5 4.8,-3.6 9.1,-6.3c9.4,-5.8 41.5,-24.9 46,-25.5c0.7,-0.1 1.1,0 1.3,0.3c0.1,0.3 -0.4,1.5 -0.4,1.5"/>
  </g>
</svg>"""


def calligraphy_data_uri() -> str:
    raw = CALLIGRAPHY_PATH.read_bytes()
    b64 = base64.b64encode(raw).decode("ascii")
    return f"data:image/png;base64,{b64}"


def cofounder_sig_data_uri() -> str:
    raw = COFOUNDER_SIG_PATH.read_bytes()
    b64 = base64.b64encode(raw).decode("ascii")
    return f"data:image/png;base64,{b64}"


def teacher_signature_html(teacher: str) -> str:
    if teacher.strip().lower() in {"mohd anas azad", "mohammad anas azad"}:
        return ANAS_SIGNATURE_SVG
    return f'<span class="sig-script-text">{html.escape(teacher)}</span>'


def render_certificate_pdf(
    *,
    serial: str,
    name: str,
    level: str,
    course: str,
    grade: str,
    teacher: str,
    statement: str | None = None,
    issue_date: str,
    verify_url: str,
    output_pdf: Path,
) -> None:
    style = LEVEL_STYLES[level]
    template = TEMPLATE_PATH.read_text(encoding="utf-8")
    grade_short = grade.split()[0] if grade else "A"
    competency = (statement or style["competency"]).strip()
    replacements = {
        "{{SERIAL}}": html.escape(serial),
        "{{STUDENT_NAME}}": html.escape(name),
        "{{COURSE_NAME}}": html.escape(course),
        "{{LEVEL_LABEL}}": html.escape(style["label"]),
        "{{LEVEL_BADGE}}": html.escape(style["badge"]),
        "{{COMPETENCY_STATEMENT}}": html.escape(competency),
        "{{GRADE_DISPLAY}}": html.escape(f"Grade Achieved: {grade}"),
        "{{GRADE_SHORT}}": html.escape(grade_short),
        "{{TEACHER_NAME}}": html.escape(teacher),
        "{{FOUNDER_SIG_HTML}}": ANAS_SIGNATURE_SVG,
        "{{COFOUNDER_SIG_URI}}": cofounder_sig_data_uri(),
        "{{TEACHER_SIG_HTML}}": teacher_signature_html(teacher),
        "{{ISSUE_DATE}}": html.escape(issue_date),
        "{{VERIFY_URL}}": html.escape(verify_url),
        "{{PRIMARY_COLOR}}": style["primary"],
        "{{ACCENT_COLOR}}": style["accent"],
        "{{BADGE_BG}}": style["badge_bg"],
        "{{BADGE_TEXT}}": style["badge_text"],
        "{{LOGO_URI}}": logo_data_uri(),
        "{{CALLIGRAPHY_URI}}": calligraphy_data_uri(),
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
    parser.add_argument("--teacher", default="Mohd Anas Azad", help="Teacher signatory name")
    parser.add_argument("--statement", default=None, help="Optional custom competency statement")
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
        statement=args.statement,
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
