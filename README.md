<<<<<<< HEAD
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

- [x] Skill taxonomy built (`data/skill_taxonomy.csv`) — 150 skills, 20
      categories, with aliases for fuzzy matching
- [x] Shared matching module (`backend/matching/skill_matcher.py`) — exact +
      fuzzy matching, tested and working
- [x] Job postings cleaning pipeline (`backend/data_cleaning/clean_job_postings.py`)
      — tested against sample data, works end to end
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
python backend/data_cleaning/clean_job_postings.py \
    --input data/sample_job_postings.csv \
    --output data/job_skill_demand.csv
```

This parses the sample postings, matches skills against the taxonomy, and
outputs a ranked demand table. Swap `--input` for the full Naukri Kaggle
dataset (https://www.kaggle.com/datasets — search "naukri job postings")
once downloaded, adjusting `COLUMN_MAP` in the script if column names differ.

## Roadmap (six-month shape)

1. **Weeks 1-3** — taxonomy + job postings demand pipeline. **Done.**
2. **Weeks 4-7** — curriculum PDF extraction: get AICTE model curriculum
   PDFs and your college's actual syllabus, implement
   `extract_curriculum_skills.py` (see docstring for the Cursor prompt to
   use — the PDF text-splitting logic is dataset-specific so it needs a
   real PDF in hand to build against).
3. **Weeks 8-10** — join demand + coverage tables, compute gap scores,
   build the dashboard (React, reusing GIS-project dashboard patterns).
4. **Weeks 11-13** — evaluation: manually label 20-30 postings and 5-10
   curriculum units, measure precision/recall of the matching pipeline
   against your own labels. This is the step that makes it read as
   research rather than a script — don't skip it.
5. **Weeks 14-16** — personal resume-readiness feature: upload a resume,
   extract skills the same way, compare against the demand-weighted gap.
6. **Weeks 17-24** — polish, extend to 2-3 cities/branches for a
   comparative angle, write up like a short paper (problem, method,
   evaluation, limitations).

## Data sources

- **Job postings**: Naukri.com dataset on Kaggle (~480K postings, has
  Job Title / Key Skills / Location / Role Category as structured fields)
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
=======
# skillgap-radar
>>>>>>> 0a764083199125edbabb34bbd4e03e9642ec93fe
