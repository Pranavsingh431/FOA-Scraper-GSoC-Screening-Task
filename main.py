"""
FOA Scraper – GSoC Screening Task
Fetches a single funding opportunity page from simpler.grants.gov,
extracts key fields, applies deterministic keyword-based tags, and
writes foa.json + foa.csv to the specified output directory.

Usage:
    python main.py --url "<FOA URL>" --out_dir ./out
"""

import argparse
import csv
import json
import os
import re
import sys

import requests
from bs4 import BeautifulSoup

# ---------------------------------------------------------------------------
# Tag rule definitions - map keywords (lowercase) to tag label
# ---------------------------------------------------------------------------
TAG_RULES = {
    "Environment": [
        "environment", "ecology", "ecological", "plant", "ecosystem",
        "invasive", "wildlife", "climate", "conservation", "habitat",
        "wetland", "forest", "biodiversity", "species", "phragmites",
        "bioherbicide", "herbicide",
    ],
    "Healthcare": [
        "health", "biomedical", "medical", "clinical", "disease",
        "patient", "hospital", "treatment", "therapeutic", "drug",
        "pharmaceutical", "mental health", "public health",
    ],
    "Agriculture": [
        "agriculture", "agricultural", "crop", "farming", "livestock",
        "food security", "soil", "rural", "irrigation", "pest",
    ],
    "Education": [
        "education", "school", "university", "college", "student",
        "curriculum", "learning", "training", "scholarship", "stem",
    ],
    "Research": [
        "research", "study", "investigation", "analysis", "data collection",
        "survey", "laboratory", "scientific", "experiment",
    ],
    "Technology": [
        "technology", "software", "computing", "digital", "cyber",
        "artificial intelligence", "machine learning", "robotics",
        "innovation", "engineering",
    ],
    "Energy": [
        "energy", "renewable", "solar", "wind", "fossil fuel",
        "electricity", "grid", "carbon", "emission", "nuclear",
    ],
    "Community": [
        "community", "social", "nonprofit", "housing", "poverty",
        "workforce", "economic development", "equity", "minority",
    ],
}


# ---------------------------------------------------------------------------
# 1. Fetch HTML
# ---------------------------------------------------------------------------
def fetch_html(url: str) -> str:
    """
    Fetch raw HTML from the given URL.
    Raises SystemExit if the request fails.
    """
    headers = {
        # Mimic a real browser to avoid bot-detection blocks
        "User-Agent": (
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/122.0.0.0 Safari/537.36"
        ),
        "Accept-Language": "en-US,en;q=0.9",
    }
    try:
        response = requests.get(url, headers=headers, timeout=30)
        response.raise_for_status()
        return response.text
    except requests.RequestException as exc:
        print(f"[ERROR] Could not fetch URL: {exc}", file=sys.stderr)
        sys.exit(1)


# ---------------------------------------------------------------------------
# 2. Extract fields from HTML
# ---------------------------------------------------------------------------
def extract_fields(html: str, url: str) -> dict:
    """
    Parse the HTML of a simpler.grants.gov opportunity page and return
    a dictionary of extracted fields.  Missing fields default to None.

    simpler.grants.gov is a Next.js app but renders HTML server-side (SSR).
    Selectors are based on inspecting the live page structure.
    """
    soup = BeautifulSoup(html, "html.parser")
    data = {
        "title": None,
        "agency": None,
        "description": None,
        "last_updated": None,
        "eligibility": None,
        "contact_email": None,
        "url": url,
        "tags": [],
    }

    # -- Title ---------------------------------------------------------------
    # The title is in the first <h2> inside the main gridContainer
    # (the site does not use <h1> for the opportunity title).
    # The gridContainer div holds: h2 (title), then divs with content.
    grid_container = soup.find("div", {"data-testid": "gridContainer"})
    if grid_container:
        h2 = grid_container.find("h2")
        if h2:
            data["title"] = h2.get_text(strip=True)

    # Fallback: strip prefix from <title> tag
    if not data["title"]:
        page_title = soup.find("title")
        if page_title:
            raw = page_title.get_text(strip=True)
            data["title"] = re.sub(r"^Opportunity Listing\s*[-–]\s*", "", raw)

    # -- Agency --------------------------------------------------------------
    # Agency is rendered in a <p class="usa-intro ..."> as:
    #   <span class="text-bold">Agency:</span>  Geological Survey
    # The text content after the span is the agency name.
    agency_p = soup.find("p", class_="usa-intro")
    if agency_p:
        # get_text() collapses the span and bare text; strip "Agency:" prefix
        full = agency_p.get_text(separator=" ", strip=True)
        match = re.sub(r"^Agency\s*:\s*", "", full, flags=re.I).strip()
        if match:
            data["agency"] = match

    # -- Description ---------------------------------------------------------
    # The description lives inside <div data-testid="opportunity-description">.
    # Its content is in one or more <p> tags inside a nested <div>.
    desc_div = soup.find("div", {"data-testid": "opportunity-description"})
    if desc_div:
        paras = desc_div.find_all("p")
        # Only include substantive paragraphs (>80 chars) to avoid picking up
        # short email-only <p> tags or link labels injected into the div.
        texts = [
            p.get_text(separator=" ", strip=True)
            for p in paras
            if len(p.get_text(strip=True)) > 80
        ]
        if texts:
            data["description"] = " ".join(texts)

    # Fallback: collect the longest paragraphs from the main content column
    if not data["description"]:
        content_col = soup.find("div", id="opportunity-detail-content")
        if content_col:
            paras = content_col.find_all("p")
            long_paras = [p.get_text(strip=True) for p in paras if len(p.get_text(strip=True)) > 80]
            if long_paras:
                data["description"] = " ".join(long_paras[:3])

    # -- Last Updated --------------------------------------------------------
    # Rendered as two sibling <span>s:
    #   <span class="text-base-darker">Last Updated:</span>
    #   <span> January 22, 2026 </span>
    last_updated_span = soup.find(
        "span", string=re.compile(r"Last\s+Updated", re.I)
    )
    if last_updated_span:
        # The date value is in the next sibling <span>
        next_span = last_updated_span.find_next_sibling("span")
        if next_span:
            data["last_updated"] = next_span.get_text(strip=True)

    # Fallback: find "Posted date:" label (older page format)
    if not data["last_updated"]:
        posted_label = soup.find(string=re.compile(r"posted\s+date", re.I))
        if posted_label:
            parent = posted_label.find_parent()
            if parent:
                next_sib = parent.find_next_sibling()
                if next_sib:
                    data["last_updated"] = next_sib.get_text(strip=True)

    # Last resort: regex date search in full HTML
    if not data["last_updated"]:
        date_pattern = re.compile(
            r"(January|February|March|April|May|June|July|August|September"
            r"|October|November|December)\s+\d{1,2},\s+\d{4}",
            re.I,
        )
        m = date_pattern.search(html)
        if m:
            data["last_updated"] = m.group(0)

    # -- Eligibility ---------------------------------------------------------
    # The Eligibility section has an <h2>Eligibility</h2> followed by
    # an <h3>Eligible applicants</h3> and then a <ul> with <li> items.
    elig_h2 = soup.find("h2", string=re.compile(r"^Eligibility$", re.I))
    if elig_h2:
        # Gather all text content until the next sibling h2
        parts = []
        for sibling in elig_h2.find_next_siblings():
            if sibling.name == "h2":
                break
            # Grab list items if present
            lis = sibling.find_all("li")
            if lis:
                parts.extend(li.get_text(strip=True) for li in lis if li.get_text(strip=True))
            else:
                text = sibling.get_text(separator=" ", strip=True)
                # Skip sub-heading text (already captured via li)
                if text and sibling.name not in ("h3", "h4"):
                    parts.append(text)
        data["eligibility"] = "; ".join(parts) if parts else None

    # -- Contact Email -------------------------------------------------------
    # The "Grantor contact information" section contains a mailto: link.
    # We skip the generic footer emails (simpler@, support@grants.gov).
    footer_emails = {"simpler@grants.gov", "support@grants.gov"}

    contact_h2 = soup.find("h2", string=re.compile(r"Grantor contact", re.I))
    if contact_h2:
        # Search for mailto links within the same parent section
        section = contact_h2.parent
        for _ in range(3):   # walk up at most 3 levels to find the section div
            for link in section.find_all("a", href=re.compile(r"^mailto:", re.I)):
                email = link["href"].replace("mailto:", "").strip()
                if email.lower() not in footer_emails:
                    data["contact_email"] = email
                    break
            if data["contact_email"]:
                break
            section = section.parent

    # Fallback: any mailto link not in the exclusion list
    if not data["contact_email"]:
        for link in soup.find_all("a", href=re.compile(r"^mailto:", re.I)):
            email = link["href"].replace("mailto:", "").strip()
            if email.lower() not in footer_emails:
                data["contact_email"] = email
                break

    return data


# ---------------------------------------------------------------------------
# 3. Apply deterministic keyword-based tags
# ---------------------------------------------------------------------------
def apply_tags(data: dict) -> dict:
    """
    Match keywords from TAG_RULES against the title + description combined
    text and assign matching category tags.  Matching is case-insensitive
    and uses whole-word boundaries.
    """
    # Build the corpus text from relevant fields
    corpus_parts = [
        data.get("title") or "",
        data.get("description") or "",
        data.get("eligibility") or "",
        data.get("agency") or "",
    ]
    corpus = " ".join(corpus_parts).lower()

    matched_tags = []
    for tag_label, keywords in TAG_RULES.items():
        for kw in keywords:
            # Use word-boundary regex for more precise matching
            pattern = r"\b" + re.escape(kw) + r"\b"
            if re.search(pattern, corpus):
                matched_tags.append(tag_label)
                break  # one keyword match is enough for this tag

    data["tags"] = matched_tags
    return data


# ---------------------------------------------------------------------------
# 4. Save outputs
# ---------------------------------------------------------------------------
def save_outputs(data: dict, out_dir: str) -> None:
    """
    Write foa.json (append list) and foa.csv (append rows) to out_dir.
    Adds foa_id as first field (extracted from URL if possible).
    """
    import os
    import json
    import csv
    import uuid

    os.makedirs(out_dir, exist_ok=True)

    # --- Generate FOA ID ----------------------------------------------------
    url = data.get("url", "")
    if url and "/" in url:
        foa_id = url.rstrip("/").split("/")[-1]
    else:
        foa_id = str(uuid.uuid4())

    data_with_id = {"foa_id": foa_id, **data}

    # -- JSON ----------------------------------------------------------------
    json_path = os.path.join(out_dir, "foa.json")

    if os.path.isfile(json_path):
        with open(json_path, "r", encoding="utf-8") as f:
            try:
                existing_data = json.load(f)
                if not isinstance(existing_data, list):
                    existing_data = [existing_data]
            except json.JSONDecodeError:
                existing_data = []
    else:
        existing_data = []

    existing_data.append(data_with_id)

    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(existing_data, f, indent=2, ensure_ascii=False)

    print(f"[OK] JSON updated:  {json_path}")

    # -- CSV -----------------------------------------------------------------
    csv_path = os.path.join(out_dir, "foa.csv")

    csv_row = {
        **data_with_id,
        "tags": ";".join(data.get("tags", [])),
    }

    fieldnames = [
        "foa_id",
        "title",
        "agency",
        "description",
        "last_updated",
        "eligibility",
        "contact_email",
        "url",
        "tags",
    ]

    file_exists = os.path.isfile(csv_path)

    with open(csv_path, "a" if file_exists else "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)

        if not file_exists:
            writer.writeheader()

        writer.writerow(csv_row)

    print(f"[OK] CSV written/appended: {csv_path}")

# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------
def main():
    parser = argparse.ArgumentParser(
        description="Scrape a simpler.grants.gov opportunity page and export foa.json + foa.csv"
    )
    parser.add_argument(
        "--url",
        required=True,
        help="Full URL of the funding opportunity detail page",
    )
    parser.add_argument(
        "--out_dir",
        default="./out",
        help="Directory to write output files (default: ./out)",
    )
    args = parser.parse_args()

    print(f"[INFO] Fetching: {args.url}")
    html = fetch_html(args.url)

    print("[INFO] Extracting fields …")
    data = extract_fields(html, args.url)

    print("[INFO] Applying tags …")
    data = apply_tags(data)

    print(f"[INFO] Tags matched: {data['tags'] or '(none)'}")

    save_outputs(data, args.out_dir)
    print("[DONE] Extraction complete.")


if __name__ == "__main__":
    main()
