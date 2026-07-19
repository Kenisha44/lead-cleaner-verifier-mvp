# Lead Cleaner + Verifier + Scorer MVP

This MVP helps you clean lead CSVs for Johken Design, Keni Can Math, and Moon Onyx Labs.

## What it does

- Upload a CSV file
- Auto-detect common columns like email, company, website, city, country, category, phone
- Remove duplicates by email, website/domain, company + city, and phone
- Validate email format
- Check email domain MX records
- Flag role-based emails like info@, support@, sales@
- Flag disposable emails
- Score leads differently for JD, KCM, and MOL
- Export a cleaned CSV with lead score, priority, and reasons

## Recommended CSV columns

The app can auto-detect common column names, but this format works best:

```csv
email,company,website,phone,city,country,category
info@example.com,Example Agency,https://example.com,555-555-5555,Dubai,UAE,Marketing Agency
```

At minimum, your CSV needs an `email` column.

## Backend setup

Open a terminal in the `backend` folder:

```bash
python -m venv venv
```

Activate it:

Windows PowerShell:

```bash
venv\Scripts\Activate.ps1
```

Mac/Linux:

```bash
source venv/bin/activate
```

Install dependencies:

```bash
pip install -r requirements.txt
```

Run backend:

```bash
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Backend should be available at:

```text
http://localhost:8000
```

## Frontend setup

Open a second terminal in the `frontend` folder:

```bash
npm install
npm run dev
```

Frontend should be available at:

```text
http://localhost:5173
```

## How to use

1. Start backend.
2. Start frontend.
3. Open `http://localhost:5173`.
4. Choose brand scoring mode: JD, KCM, or MOL.
5. Optional: add a target region keyword like `Dubai`, `Singapore`, `Qatar`, or `United States`.
6. Upload your CSV.
7. Click **Clean + Score Leads**.
8. Download the cleaned CSV.

## Output columns added

- `email_domain`
- `email_status`: valid, risky, or invalid
- `mx_record_found`
- `verification_notes`
- `lead_score`: 0–10
- `lead_priority`: priority, secondary, or low
- `score_reasons`

## Notes

This is an internal MVP. It does not do SMTP pinging yet because SMTP checks can be unreliable, slow, and risky at scale. The current version is safer for an early outreach workflow.

## Suggested next upgrades

- Add an Instantly-ready export format
- Add separate download buttons for priority, risky, invalid, and duplicate leads
- Add website scraping/enrichment
- Add AI-generated lead notes
- Add saved scoring presets per brand
- Deploy backend to Render and frontend to Vercel
