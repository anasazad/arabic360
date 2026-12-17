# Arabic 360 — Official Certificate & Verification System

Automated, tamper-resistant certificate issuing and public QR verification for **Arabic 360** (`UDYAM-UP-32-0124431`).

## Architecture

- **Verification Website (`docs/`):** Static HTML/CSS/JS portal ready for free, durable hosting on **GitHub Pages** or **Cloudflare Pages**. Supports direct lookup by serial number (`?id=A360-...`) when a QR code is scanned.
- **Certificate PDFs (`docs/certificates/`):** Print-ready landscape A4 PDFs with the Arabic 360 calligraphy emblem, course level styling (`Basic`, `Intermediate`, `Advanced`), achieved grade, signatures, and embedded verification QR code.
- **Google Sheets Ledger:** [Arabic 360 - Certificate Registry](https://docs.google.com/spreadsheets/d/1tvYg2t_dlcNDfvmxr69M45yqlFuKnUG7ZIE5jB0-8pM/edit) tracks every issued certificate (`Certificates`), grading bands (`Grade Scale`), and organization settings (`Settings`).
- **Automated Generator (`scripts/issue_certificate.py`):** Generates the PDF + QR code, updates `docs/data/certificates.json`, and appends the row to Google Sheets in one step.

## Quick Usage

Issue a certificate (generates PDF + QR, updates website JSON, logs to Google Sheets, and pushes live with `--push`):

```bash
.venv/bin/python scripts/issue_certificate.py \
  --name "Student Name" \
  --level Advanced \
  --marks 92 \
  --push
```

You can also pass `--grade "A+"` directly instead of `--marks`, or `--course "Arabic Grammar Course"` to customize the course title.

## Live Hosting (GitHub Pages)

- **Repository:** `https://github.com/anasazad/arabic360`
- **Portal URL:** `https://anasazad.github.io/arabic360/` (served from `/docs` on `main`)
