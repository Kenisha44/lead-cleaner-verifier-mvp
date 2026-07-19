from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from fastapi.middleware.cors import CORSMiddleware
import pandas as pd
import io
import re
from functools import lru_cache
import dns.resolver
import tldextract
from email_validator import validate_email, EmailNotValidError

app = FastAPI(title="Lead Cleaner + Verifier MVP")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173", "http://127.0.0.1:5173",
        "http://localhost:5174", "http://127.0.0.1:5174",
        "http://localhost:5175", "http://127.0.0.1:5175",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

ROLE_PREFIXES = {
    "info", "admin", "support", "sales", "hello", "contact", "office",
    "team", "marketing", "billing", "help", "enquiries", "inquiries"
}

DISPOSABLE_DOMAINS = {
    "mailinator.com", "10minutemail.com", "tempmail.com", "guerrillamail.com",
    "yopmail.com", "trashmail.com", "dispostable.com"
}

FREE_EMAIL_DOMAINS = {
    "gmail.com", "yahoo.com", "hotmail.com", "outlook.com", "aol.com",
    "icloud.com", "live.com", "msn.com", "proton.me", "protonmail.com"
}

BRAND_KEYWORDS = {
    "JD": ["marketing", "consulting", "consultant", "training", "agency", "branding", "presentation", "strategy", "workshop"],
    "KCM": ["school", "tutor", "education", "learning", "academy", "homeschool", "microschool", "math", "enrichment", "therapy"],
    "MOL": ["consulting", "analytics", "data", "reporting", "business intelligence", "finance", "operations", "dashboard", "kpi"],
}

COLUMN_ALIASES = {
    "email": ["email", "emails", "e-mail", "mail", "contact email", "email address"],
    "company": ["company", "business", "business name", "company name", "organization", "organisation", "title"],
    "website": ["website", "site", "url", "domain", "company website", "web"],
    "phone": ["phone", "telephone", "mobile", "contact number", "phone number"],
    "city": ["city", "town"],
    "country": ["country", "region", "location"],
    "category": ["category", "type", "industry", "niche", "business category"],
}


def find_column(columns, target):
    normalized = {str(c).strip().lower(): c for c in columns}
    for alias in COLUMN_ALIASES[target]:
        if alias in normalized:
            return normalized[alias]
    for col in columns:
        c = str(col).strip().lower()
        if target in c:
            return col
    return None


def normalize_text(value):
    if pd.isna(value):
        return ""
    text = str(value).strip()
    return "" if text.lower() in {"nan", "none", "null", "n/a", "na"} else text


def normalize_email(value):
    return normalize_text(value).lower().replace(" ", "")


def extract_domain_from_website(value):
    text = normalize_text(value).lower()
    if not text:
        return ""
    text = re.sub(r"^[a-z]+://", "", text)
    text = text.split("/")[0].split(":")[0].strip(".")
    ext = tldextract.extract(text)
    return f"{ext.domain}.{ext.suffix}" if ext.domain and ext.suffix else ""


def extract_domain_from_email(email):
    email = normalize_email(email)
    return email.rsplit("@", 1)[-1] if email.count("@") == 1 else ""


@lru_cache(maxsize=4096)
def has_mx_record(domain):
    if not domain:
        return False
    try:
        answers = dns.resolver.resolve(domain, "MX", lifetime=4)
        return bool(list(answers))
    except Exception:
        return False


def validate_email_basic(email):
    email = normalize_email(email)
    if not email:
        return False, "missing email"
    try:
        result = validate_email(email, check_deliverability=False)
        return True, result.normalized.lower()
    except EmailNotValidError as exc:
        return False, f"bad format: {str(exc)[:90]}"


def dedupe_dataframe(df, cols):
    df = df.copy()
    df["_row_order"] = range(len(df))
    df["_email_norm"] = df[cols["email"]].apply(normalize_email) if cols.get("email") else ""
    df["_domain_norm"] = df[cols["website"]].apply(extract_domain_from_website) if cols.get("website") else ""
    df["_company_norm"] = (
        df[cols["company"]].apply(normalize_text).str.lower().str.replace(r"[^a-z0-9]+", " ", regex=True).str.strip()
        if cols.get("company") else ""
    )
    df["_city_norm"] = df[cols["city"]].apply(normalize_text).str.lower().str.strip() if cols.get("city") else ""
    df["_company_city_norm"] = df["_company_norm"] + "|" + df["_city_norm"]
    df["_phone_norm"] = (
        df[cols["phone"]].apply(normalize_text).str.replace(r"\D+", "", regex=True)
        if cols.get("phone") else ""
    )

    duplicate_mask = pd.Series(False, index=df.index)
    rules = {
        "_email_norm": lambda s: s.str.contains("@", regex=False),
        "_domain_norm": lambda s: s.str.contains(".", regex=False),
        "_company_city_norm": lambda s: (df["_company_norm"].str.len() >= 3) & (df["_city_norm"].str.len() >= 2),
        "_phone_norm": lambda s: s.str.len() >= 7,
    }
    for key, validity in rules.items():
        series = df[key].astype(str)
        duplicate_mask |= validity(series) & df.duplicated(subset=[key], keep="first")

    duplicates = df[duplicate_mask].copy()
    cleaned = df[~duplicate_mask].copy().sort_values("_row_order")
    helper_cols = ["_row_order", "_email_norm", "_domain_norm", "_company_norm", "_city_norm", "_company_city_norm", "_phone_norm"]
    cleaned.drop(columns=helper_cols, errors="ignore", inplace=True)
    duplicates.drop(columns=helper_cols, errors="ignore", inplace=True)
    return cleaned, duplicates, len(duplicates)


def score_lead(row, brand, target_region, cols):
    score, reasons = 0, []
    email = normalize_email(row.get(cols.get("email"), "")) if cols.get("email") else ""
    company = normalize_text(row.get(cols.get("company"), "")) if cols.get("company") else ""
    website = normalize_text(row.get(cols.get("website"), "")) if cols.get("website") else ""
    city = normalize_text(row.get(cols.get("city"), "")) if cols.get("city") else ""
    country = normalize_text(row.get(cols.get("country"), "")) if cols.get("country") else ""
    category = normalize_text(row.get(cols.get("category"), "")) if cols.get("category") else ""
    domain = extract_domain_from_email(email)
    website_domain = extract_domain_from_website(website)

    status = row.get("email_status")
    if status == "valid":
        score += 4; reasons.append("verified business email")
    elif status == "risky":
        score += 1; reasons.append("usable but risky email")

    if website_domain:
        score += 1; reasons.append("website present")
    if domain and website_domain and domain == website_domain:
        score += 2; reasons.append("email matches website")
    elif domain in FREE_EMAIL_DOMAINS:
        reasons.append("free email provider")

    combined = f"{company} {category} {website}".lower()
    matches = [kw for kw in BRAND_KEYWORDS.get(brand, []) if kw in combined]
    if matches:
        points = min(2, len(matches))
        score += points; reasons.append("brand fit: " + ", ".join(matches[:3]))

    location_text = f"{city} {country}".lower()
    if target_region and target_region.lower().strip() in location_text:
        score += 1; reasons.append("target region")

    score = max(0, min(10, score))
    priority = "priority" if score >= 7 else "secondary" if score >= 4 else "low"
    return score, priority, "; ".join(reasons)


@app.get("/")
def root():
    return {"status": "Lead Cleaner API is running"}


@app.post("/process")
async def process_csv(file: UploadFile = File(...), brand: str = Form("JD"), target_region: str = Form("")):
    if not file.filename or not file.filename.lower().endswith(".csv"):
        raise HTTPException(status_code=400, detail="Please upload a CSV file.")

    content = await file.read()
    try:
        df = pd.read_csv(io.BytesIO(content), dtype=str, keep_default_na=False)
    except UnicodeDecodeError:
        try:
            df = pd.read_csv(io.BytesIO(content), dtype=str, keep_default_na=False, encoding="latin-1")
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Could not read CSV: {exc}")
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Could not read CSV: {exc}")

    if df.empty:
        raise HTTPException(status_code=400, detail="The CSV has no rows.")

    cols = {key: find_column(df.columns, key) for key in COLUMN_ALIASES}
    if not cols.get("email"):
        raise HTTPException(status_code=400, detail="No email column detected. Rename the email column to 'email'.")

    cleaned, duplicates, duplicate_count = dedupe_dataframe(df, cols)
    domain_cache = {}
    records = []

    for _, row in cleaned.iterrows():
        raw_email = row.get(cols["email"], "")
        format_ok, normalized_or_note = validate_email_basic(raw_email)
        email = normalized_or_note if format_ok else normalize_email(raw_email)
        domain = extract_domain_from_email(email)
        website_domain = extract_domain_from_website(row.get(cols.get("website"), "")) if cols.get("website") else ""

        if domain not in domain_cache:
            domain_cache[domain] = has_mx_record(domain) if format_ok else False
        mx_ok = domain_cache[domain]

        prefix = email.split("@", 1)[0] if "@" in email else ""
        is_role = prefix in ROLE_PREFIXES
        is_disposable = domain in DISPOSABLE_DOMAINS
        is_free = domain in FREE_EMAIL_DOMAINS
        domain_match = bool(domain and website_domain and domain == website_domain)

        if not format_ok:
            status = "invalid"
        elif is_disposable or not mx_ok:
            status = "invalid"
        elif is_role or is_free or (website_domain and not domain_match):
            status = "risky"
        else:
            status = "valid"

        notes = []
        notes.append("format ok" if format_ok else normalized_or_note)
        notes.append("MX found" if mx_ok else "no MX found")
        if is_role: notes.append("role-based inbox")
        if is_free: notes.append("free email provider")
        if is_disposable: notes.append("disposable domain")
        if website_domain:
            notes.append("domain matches website" if domain_match else "email/website mismatch")

        item = row.to_dict()
        item.update({
            "normalized_email": email,
            "email_domain": domain,
            "website_domain": website_domain,
            "email_status": status,
            "mx_record_found": mx_ok,
            "domain_matches_website": domain_match,
            "verification_notes": "; ".join(notes),
        })
        records.append(item)

    cleaned = pd.DataFrame(records)
    scores, priorities, score_reasons = [], [], []
    for _, row in cleaned.iterrows():
        score, priority, reason = score_lead(row, brand, target_region, cols)
        scores.append(score); priorities.append(priority); score_reasons.append(reason)
    cleaned["lead_score"] = scores
    cleaned["lead_priority"] = priorities
    cleaned["score_reasons"] = score_reasons
    cleaned = cleaned.sort_values(by=["lead_score", "email_status"], ascending=[False, True])

    output = io.StringIO()
    cleaned.to_csv(output, index=False)

    preview_cols = [c for c in [cols.get("company"), "normalized_email", "email_status", "lead_score", "lead_priority", "verification_notes"] if c]
    preview = cleaned[preview_cols].head(10).fillna("").to_dict(orient="records")

    valid_count = int((cleaned["email_status"] == "valid").sum())
    risky_count = int((cleaned["email_status"] == "risky").sum())
    invalid_count = int((cleaned["email_status"] == "invalid").sum())

    return {
        "total_uploaded": int(len(df)),
        "duplicates_removed": int(duplicate_count),
        "processed": int(len(cleaned)),
        "valid": valid_count,
        "risky": risky_count,
        "invalid": invalid_count,
        "average_score": round(float(cleaned["lead_score"].mean()) if len(cleaned) else 0, 2),
        "deliverable_rate": round(((valid_count + risky_count) / len(cleaned) * 100) if len(cleaned) else 0, 1),
        "detected_columns": {k: str(v) if v is not None else None for k, v in cols.items()},
        "preview": preview,
        "csv": output.getvalue(),
    }
