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

- [x] Skill taxonomy built (`data/skill_taxonomy.csv`) — ~200 skills, 20
      categories, with aliases for fuzzy matching
- [x] Shared matching module (`backend/matching/skill_matcher.py`) — exact +
      fuzzy matching, tested and working
- [x] Job postings cleaning pipeline (`backend/data_cleaning/clean_job_postings.py`)
      — tested against sample data **and** ~96K real Naukri tech postings
- [x] Real demand table (`data/job_skill_demand.csv`) — ranked skills from
      thousands of Software Engineering + Data Science postings (Phase 1)
- [ ] Curriculum PDF extraction (`backend/curriculum_extraction/`) — **stub,
      build this next.** See docstring in that file for the plan.
- [ ] Gap-score computation (join demand + coverage tables)
- [ ] Evaluation: manual labeling + precision/recall check
- [ ] Personal resume-readiness feature
- [ ] Flask API + React dashboard

## Project structure

```
skillgap-radar/
├── data/
│   ├── skill_taxonomy.csv        # canonical skill list (done)
│   ├── sample_job_postings.csv   # small test dataset (12 rows)
│   └── job_skill_demand.csv      # output of clean_job_postings.py
├── backend/
│   ├── matching/
│   │   └── skill_matcher.py      # shared exact+fuzzy matching logic
│   ├── data_cleaning/
│   │   └── clean_job_postings.py # job postings -> demand table (DONE)
│   ├── curriculum_extraction/
│   │   └── extract_curriculum_skills.py  # PDF -> coverage table (TODO)
│   ├── models/                   # MongoDB schemas (not started)
│   └── app.py                    # Flask API (not started)
├── frontend/                     # React dashboard (not started)
├── notebooks/                    # exploratory analysis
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
2. **Phase 2** — curriculum PDF extraction: get AICTE model curriculum
   PDFs and your college's actual syllabus, implement
   `extract_curriculum_skills.py` (see docstring for the Cursor prompt to
   use — the PDF text-splitting logic is dataset-specific so it needs a
   real PDF in hand to build against).
3. **Phase 3** — join demand + coverage tables, compute gap scores,
   build the dashboard (React, reusing GIS-project dashboard patterns).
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

AICTE Model Curriculum PDFs (aicte-india.org) + your college's actual
syllabus for a second, more specific comparison.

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
