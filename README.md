# FOA Scraper – GSoC Screening Task

A minimal Python CLI tool that ingests a single funding opportunity detail page from simpler.grants.gov, extracts structured information, applies deterministic keyword-based tags, and exports results as `foa.json` and `foa.csv`.

## Purpose

This project fulfills a Google Summer of Code (GSoC) screening task, demonstrating:

- Clean HTML scraping with Python (`requests` + `BeautifulSoup`)
- Clear, modular function design
- Deterministic, rule-based tagging (no ML dependencies)
- Structured data export (JSON + CSV)
- Minimal, readable, reproducible implementation

## Installation

Clone or download the repository.

Create and activate a virtual environment (recommended):

```bash
python3 -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
```

Install dependencies:

```bash
pip install -r requirements.txt
```

## Usage

```bash
python main.py --url "<FOA URL>" --out_dir ./out
```

**Example:**

```bash
python main.py \
  --url "https://simpler.grants.gov/opportunity/14bbe0f7-ca3f-40cf-94bc-a1bcae6b5499" \
  --out_dir ./out
```

The script prints status messages and writes results to the specified output directory.

## Arguments

| Argument | Required | Default | Description |
|---|---|---|---|
| `--url` | Yes | — | Full URL of an opportunity detail page |
| `--out_dir` | No | `./out` | Output directory for JSON and CSV files |

## Extracted Fields

Each opportunity record contains:

- `foa_id` (extracted from URL; generated if missing)
- `title`
- `agency`
- `description`
- `last_updated`
- `eligibility`
- `contact_email`
- `url`
- `tags`

## Output Behavior

### JSON (`foa.json`)

- Stores a list of FOA records
- Appends new entries on each run
- Pretty-printed and UTF-8 encoded

Example:

```json
[
  {
    "foa_id": "14bbe0f7-ca3f-40cf-94bc-a1bcae6b5499",
    "title": "Cooperative Agreement for affiliated Partner …",
    "agency": "Geological Survey",
    "description": "U.S. Geological Survey's (USGS) Great Lakes …",
    "last_updated": "December 17, 2025",
    "eligibility": "Eligible applicants | Other",
    "contact_email": "rachelmiller@usgs.gov",
    "url": "https://simpler.grants.gov/opportunity/14bbe0f7-…",
    "tags": ["Environment", "Research"]
  }
]
```

### CSV (`foa.csv`)

- Appends rows on each run
- Header written only once
- Tags stored as semicolon-separated values

Example:

```csv
foa_id,title,agency,description,last_updated,eligibility,contact_email,url,tags
14bbe0f7-ca3f-40cf-94bc-a1bcae6b5499,"Cooperative Agreement …","Geological Survey","…","December 17, 2025","…","rachelmiller@usgs.gov","https://…","Environment;Research"
```

## Tagging Logic

Tags are assigned deterministically using keyword matching across:

- Title
- Description
- Agency
- Eligibility

No machine learning is used.

### Tag Categories

| Tag | Example Keywords |
|---|---|
| Environment | environment, ecology, plant, invasive, ecosystem, wildlife |
| Healthcare | health, biomedical, medical, clinical, disease |
| Agriculture | agriculture, crop, farming, livestock, food |
| Education | education, school, university, student, stem |
| Research | research, study, investigation, scientific, experiment |
| Technology | technology, software, computing, digital, AI |
| Energy | energy, renewable, solar, wind, carbon |
| Community | community, social, nonprofit, housing, equity |

Multiple tags may be assigned.
If no keywords match, tags remains an empty list.

## Project Structure

```
project_root/
├── main.py           # CLI entry point + scraping logic
├── requirements.txt  # requests, beautifulsoup4
├── README.md         # Documentation
└── out/              # Output directory (auto-created)
```

## Code Overview

| Function | Responsibility |
|---|---|
| `fetch_html(url)` | Fetch page with browser-like headers |
| `extract_fields(html, url)` | Parse opportunity detail page into structured fields |
| `apply_tags(data)` | Apply deterministic keyword-based tagging |
| `save_outputs(data, out_dir)` | Append to JSON and CSV outputs |
| `main()` | Argument parsing and orchestration |

## Data Source Note

During development of this screening task, the primary Grants.gov portal and the NSF funding portal were temporarily under scheduled maintenance, which limited direct access to live FOA pages.
To ensure consistent testing and reproducible results, this implementation uses opportunity detail pages from Simpler.Grants.gov, an official modernization initiative that mirrors Grants.gov opportunity data in a more accessible and structured format.

The scraping pipeline is designed generically so that it can be adapted to other FOA sources (e.g., Grants.gov or NSF) with minimal changes once those portals are fully accessible.

## Design Principles

- Minimal dependencies
- Deterministic behavior
- Clean CLI interface
- Robust handling of missing fields
- No unnecessary abstractions

This implementation intentionally prioritizes clarity, reproducibility, and correctness over sophistication, in line with the screening task requirements.

## Future Improvements

- Semantic tagging using embeddings
- FOA similarity search
- Multi-source ingestion support
- Ontology-driven classification
