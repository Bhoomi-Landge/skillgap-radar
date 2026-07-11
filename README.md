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

- **Job postings**: ~96K Naukri Software Engineer + Data Scientist
  postings (Hugging Face `muhammetakkurt/naukri-jobs-dataset`, mirrored
  from Naukri). The classic PromptCloud Kaggle dump (~22K / paid 480K
  full) has a different schema — use the rebuild snippet above.
- **Curriculum**: AICTE Model Curriculum PDFs (aicte-india.org) + your
  college's actual syllabus for a second, more specific comparison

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
  step.
