# Skill-Gap Radar

Compares what Indian tech job postings actually demand against what
engineering curricula (AICTE model curriculum + college syllabus) actually
teach, and surfaces the gap. Built as a portfolio project for Master's
applications (IT + business analytics programs).

## Why this project exists

Job postings and curricula describe skills in inconsistent language
("ML" vs "Machine Learning models" vs "machine learning"). This project
normalizes both sides against one shared skill taxonomy so they can be
directly compared, then computes a demand-vs-coverage gap score per skill.

## Current status

- [x] Skill taxonomy built (`data/skill_taxonomy.csv`) — ~220 skills, with
      aliases for fuzzy matching + Meta/Umbrella tags
- [x] Shared matching module (`backend/matching/skill_matcher.py`) — exact +
      fuzzy matching, tested and working
- [x] Job postings cleaning pipeline (`backend/data_cleaning/clean_job_postings.py`)
      — tested against sample data **and** ~96K real Naukri tech postings
- [x] Real demand table (`data/job_skill_demand.csv`) — ranked skills from
      thousands of Software Engineering + Data Science postings (Phase 1)
- [x] Curriculum PDF extraction (`backend/curriculum_extraction/`) — AICTE
      UG CSE model curriculum → `data/curriculum_skill_coverage.csv`
      (10 detailed_module + 16 title_only courses; Phase 2)
- [x] Gap-score computation (`backend/analysis/compute_gap_scores.py`) —
      demand vs weighted coverage → `data/skill_gap_analysis.csv` (Phase 3)
- [ ] Evaluation: manual labeling + precision/recall check
- [ ] Personal resume-readiness feature
- [ ] Flask API + React dashboard

## Project structure

```
skillgap-radar/
├── data/
│   ├── skill_taxonomy.csv              # canonical skill list
│   ├── sample_job_postings.csv         # small test dataset (12 rows)
│   ├── naukri_full_dataset.csv         # gitignored; rebuild via snippet below
│   ├── job_skill_demand.csv            # demand-side output (Phase 1)
│   ├── curriculum_skill_coverage.csv   # coverage-side output (Phase 2)
│   ├── skill_gap_analysis.csv          # gap scores (Phase 3)
│   └── curriculum/
│       └── aicte_cse.pdf               # AICTE UG CSE model curriculum
├── backend/
│   ├── matching/
│   │   └── skill_matcher.py            # shared exact+fuzzy matching logic
│   ├── data_cleaning/
│   │   └── clean_job_postings.py       # job postings -> demand table
│   ├── curriculum_extraction/
│   │   └── extract_curriculum_skills.py  # PDF -> coverage table
│   ├── analysis/
│   │   └── compute_gap_scores.py       # demand vs coverage gap scores
│   ├── models/                         # MongoDB schemas (not started)
│   └── app.py                          # Flask API (not started)
├── frontend/                           # React dashboard (not started)
├── notebooks/                          # exploratory analysis
└── requirements.txt
```

## Setup

```bash
python -m venv venv
source venv/bin/activate      # Windows: venv\Scripts\activate
pip install -r requirements.txt
```

## What's working right now

```bash
# Sample (12 rows) — quick sanity check
python backend/data_cleaning/clean_job_postings.py \
    --input data/sample_job_postings.csv \
    --output data/job_skill_demand.csv

# Full Naukri tech postings (~96K rows) — Phase 1 demand table
python backend/data_cleaning/clean_job_postings.py \
    --input data/naukri_full_dataset.csv \
    --output data/job_skill_demand.csv

# AICTE CSE curriculum PDF — Phase 2 coverage table
python backend/curriculum_extraction/extract_curriculum_skills.py \
    --input data/curriculum/aicte_cse.pdf \
    --output data/curriculum_skill_coverage.csv

# Gap scores — Phase 3 (excludes umbrella skills from core ranking)
python backend/analysis/compute_gap_scores.py \
    --demand data/job_skill_demand.csv \
    --coverage data/curriculum_skill_coverage.csv \
    --output data/skill_gap_analysis.csv
```

`data/naukri_full_dataset.csv` is gitignored (too large). Rebuild it from the
Hugging Face mirror of Naukri Software Engineer + Data Scientist postings
(columns already match `COLUMN_MAP`: Job Title / Key Skills / Location /
Role Category):

```bash
python -c "
from huggingface_hub import hf_hub_download
import json, pandas as pd
rows, seen = [], set()
for fn, role in [('naukri_software_engineer.jsonl','Software Engineering'),
                 ('naukri_data_scientist.jsonl','Data Science')]:
    path = hf_hub_download('muhammetakkurt/naukri-jobs-dataset', fn, repo_type='dataset')
    for line in open(path):
        o = json.loads(line)
        if o.get('jobId') in seen or not (o.get('tagsAndSkills') or '').strip():
            continue
        seen.add(o.get('jobId'))
        rows.append({'Job Title': o.get('title') or '',
                     'Key Skills': o['tagsAndSkills'].strip(),
                     'Job Experience Required': o.get('experience') or '',
                     'Location': o.get('location') or '',
                     'Role Category': role})
pd.DataFrame(rows).to_csv('data/naukri_full_dataset.csv', index=False)
print(len(rows), 'rows written')
"
```

Alternatively, download the classic PromptCloud Kaggle sample
(`PromptCloudHQ/jobs-on-naukricom`) — note its `skills` column is a role
category, not key skills; prefer the HF tech postings above for this project.

## Roadmap (six-month shape)

1. **Phase 0–1** — taxonomy + job postings demand pipeline on real Naukri
   data. **Done.**
2. **Phase 2** — curriculum PDF extraction from AICTE UG CSE model
   curriculum. **Done** for AICTE; college-specific syllabus (e.g. Don
   Bosco / University of Mumbai) still optional for a second comparison.
3. **Phase 3** — join demand + coverage tables, compute gap scores.
   **Done** (`data/skill_gap_analysis.csv`). Dashboard still TODO.
4. **Phase 4** — evaluation: manually label 20-30 postings and 5-10
   curriculum units, measure precision/recall of the matching pipeline
   against your own labels. This is the step that makes it read as
   research rather than a script — don't skip it.
5. **Phase 5** — personal resume-readiness feature: upload a resume,
   extract skills the same way, compare against the demand-weighted gap.
6. **Phase 6** — polish, extend to 2-3 cities/branches for a
   comparative angle, write up like a short paper (problem, method,
   evaluation, limitations).

## Data sources

### Job postings — what we intended vs what we used

**Originally planned:** the PromptCloud / DataStock Naukri dump on Kaggle
([`PromptCloudHQ/jobs-on-naukricom`](https://www.kaggle.com/datasets/PromptCloudHQ/jobs-on-naukricom)
— free ~22K sample; paid full set ~480K rows with structured
`Job Title` / `Key Skills` / `Location` / `Role Category` columns).

**What Phase 1 actually used:**
[`muhammetakkurt/naukri-jobs-dataset`](https://huggingface.co/datasets/muhammetakkurt/naukri-jobs-dataset)
on Hugging Face, because this environment had no Kaggle API credentials
and could not download the Kaggle file. That is an engineering substitute,
not the dataset named in the original project brief — documented here so
reviewers are not left to discover the swap from a buried PR comment.

| Field | Value |
|-------|-------|
| Source | Hugging Face `muhammetakkurt/naukri-jobs-dataset` (scraped from Naukri.com) |
| Files used | `naukri_software_engineer.jsonl` (89,966 rows) + `naukri_data_scientist.jsonl` (13,691 rows) |
| Rows after dedupe / empty-skills filter | **95,682** postings → `data/naukri_full_dataset.csv` (gitignored) |
| `createdDate` range in source files | 2015-04-17 → 2024-12-23 (bulk of rows concentrated in late 2024, esp. Nov–Dec) |
| License | **CC BY-NC 4.0** (non-commercial; fine for a portfolio / research write-up, not for a commercial product) |
| Skill field | `tagsAndSkills` (comma-separated), mapped to our `Key Skills` column |

**Why not the PromptCloud Kaggle sample as a fallback?** Its public
`skills` column is a *role/functional-area* label (e.g. "IT Software -
Application Programming"), not a key-skills list — the real skills sit
inside free-text `jobdescription`. The HF tech postings already expose
structured skill tags, so they were the better substitute for demand
ranking. If Kaggle credentials become available later, swapping
`--input` to the PromptCloud full dump (and adjusting `COLUMN_MAP` if
needed) is still the path to a broader, less role-filtered corpus.

### Curriculum

- **AICTE UG CSE model curriculum (Jan 2018)** saved at
  `data/curriculum/aicte_cse.pdf` (33 pages).
  - Intended source: https://www.aicte-india.org/sites/default/files/Model_Curriculum/AICTE%20-%20UG%20CSE.pdf
  - **Actually downloaded from** the IIIT-Delhi mirror
    https://www.iiitd.ac.in/sites/default/files/docs/about/AICTE2018-CSE-Curriculum.pdf
    because the AICTE host failed TLS in this environment (`SSL_ERROR_SYSCALL` /
    missing issuer cert). Same document content.
  - Structure verified before coding: professional-core courses headed
    `PCC-CS### Course Name … Credits`, each broken into **`Module N:`**
    topic lists (not `Unit N:` as the BUILD_GUIDE guessed — the splitter
    accepts both). OOP is the exception (bullet list, no module headers).
  - Pipeline output: `data/curriculum_skill_coverage.csv` (course/unit-level
    rows with the same `skill_id` / `canonical_name` / `category` columns
    as the demand table).
- **College syllabus** (Don Bosco Institute of Technology / University of
  Mumbai) — not yet ingested; add under `data/curriculum/` when available
  (may need a second splitting rule if headers differ).

### Methodology note — umbrella / meta skills

`Software Engineering` (S142) and `Coding` (S182) are tagged
`Meta / Umbrella` in `data/skill_taxonomy.csv`. They are near-universal
tags in both job postings and curricula, so they carry little
skill-specific signal. `clean_job_postings.py` still counts them (with
`is_umbrella=True` in `job_skill_demand.csv`) for transparency, but
**Phase 3 gap scores should exclude `is_umbrella` rows from the core
ranked gap list** and report them separately if at all — otherwise
`gap = demand − coverage` will look artificially small for terms every
syllabus "covers" in vague language. More umbrella terms can be moved
into this category the same way as the taxonomy grows.

## Limitations

### Curriculum coverage types (`detailed_module` vs `title_only`)

`data/curriculum_skill_coverage.csv` includes a `coverage_type` column:

| Type | Meaning |
|------|---------|
| `detailed_module` | Course has extractable `Module N:` / topic-list syllabus text in this PDF; skills come from course name + KeyBERT + topic fragments + lexicon hits. |
| `title_only` | Course appears only in credit / elective **tables** in this 33-page file (no module body). We match the **course title** against the taxonomy and do **not** fabricate module content. |

Phase 3 gap analysis should prefer `detailed_module` rows for topic-level claims, and treat `title_only` as weaker evidence (the curriculum *lists* the course, but this PDF does not spell out its units).

### Scope of this AICTE PDF: core PCC-CS + listed electives, no Volume II

This extract covers:

- Professional-core **PCC-CS** courses with full module detail in `aicte_cse.pdf`
- Table-listed **ESC** / **PEC** titles present in the same file (title_only)

It does **not** pull detailed syllabi from AICTE **Volume II** (common BSC / HSMC / shared ESC write-ups). Those live in other PDFs; adding them would need a separate ingest pass. Until then, coverage for Physics, Chemistry, Humanities, etc. is intentionally out of scope.

## Notes for working in Cursor

- `backend/matching/skill_matcher.py` is the shared foundation — both the
  job-postings and curriculum pipelines should import and reuse it rather
  than re-implementing matching logic.
- The taxonomy CSV is a first pass. Once you run the pipeline against the
  full Naukri dataset, `clean_job_postings.py` will print unmatched terms —
  review those regularly and add real ones to `data/skill_taxonomy.csv`.
- Keep `data/job_skill_demand.csv` and the future curriculum output in the
  same shape (skill_id, canonical_name, category, + a count/coverage
  column) so they can be joined with a single `pd.merge()` in the gap-score
  step. Filter `is_umbrella == False` (or `category != "Meta / Umbrella"`)
  before ranking gap scores — see the methodology note under Data sources.
