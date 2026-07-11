"""
clean_job_postings.py

Loads a job-postings CSV (the Naukri Kaggle dataset, or the small
sample_job_postings.csv for testing), extracts skills from the "Key Skills"
column, matches each raw skill against the canonical taxonomy, and outputs
a demand-side frequency table: how often each canonical skill appears,
overall and broken down by location / role category.

Usage:
    python backend/data_cleaning/clean_job_postings.py \
        --input data/sample_job_postings.csv \
        --output data/job_skill_demand.csv

Once you download the full Naukri dataset from Kaggle, point --input at
that file instead — the column names should already line up. If the real
dataset uses slightly different column names, adjust COLUMN_MAP below
rather than renaming the raw file.
"""

import argparse
import sys
from pathlib import Path

import pandas as pd

sys.path.append(str(Path(__file__).resolve().parents[2]))  # repo root
from backend.matching.skill_matcher import load_taxonomy, build_lookup, match_skill

# If your downloaded dataset uses different column names, edit these.
COLUMN_MAP = {
    "skills_column": "Key Skills",
    "title_column": "Job Title",
    "location_column": "Location",
    "role_column": "Role Category",
}


def parse_skills_field(raw_value: str) -> list[str]:
    """Split a 'Key Skills' cell like 'Python, Django, SQL' into a list."""
    if not isinstance(raw_value, str) or not raw_value.strip():
        return []
    # Naukri-style data sometimes uses commas or pipes as separators
    separators = ["|", ","]
    parts = [raw_value]
    for sep in separators:
        parts = [p for chunk in parts for p in chunk.split(sep)]
    return [p.strip() for p in parts if p.strip()]


def clean_postings(input_path: str) -> pd.DataFrame:
    df = pd.read_csv(input_path)

    skills_col = COLUMN_MAP["skills_column"]
    if skills_col not in df.columns:
        raise ValueError(
            f"Expected a '{skills_col}' column. Found: {list(df.columns)}. "
            f"Update COLUMN_MAP in this script to match your dataset."
        )

    taxonomy = load_taxonomy()
    lookup = build_lookup(taxonomy)
    taxonomy_by_id = taxonomy.set_index("skill_id")

    exploded_rows = []
    unmatched_counts: dict[str, int] = {}

    for posting_id, row in df.iterrows():
        raw_skills = parse_skills_field(row[skills_col])
        # Deduplicate skills within a single posting so one posting can't
        # inflate a skill's count by listing the same term twice.
        seen_in_posting = set()
        for raw_skill in raw_skills:
            skill_id = match_skill(raw_skill, lookup, taxonomy)
            if skill_id:
                if skill_id in seen_in_posting:
                    continue
                seen_in_posting.add(skill_id)
                exploded_rows.append({
                    "posting_id": posting_id,
                    "job_title": row.get(COLUMN_MAP["title_column"]),
                    "location": row.get(COLUMN_MAP["location_column"]),
                    "role_category": row.get(COLUMN_MAP["role_column"]),
                    "raw_skill": raw_skill,
                    "skill_id": skill_id,
                    "canonical_name": taxonomy_by_id.loc[skill_id, "canonical_name"],
                    "category": taxonomy_by_id.loc[skill_id, "category"],
                })
            else:
                unmatched_counts[raw_skill] = unmatched_counts.get(raw_skill, 0) + 1

    exploded_df = pd.DataFrame(exploded_rows)
    # Stash total input postings for demand_pct (not unique titles — many
    # Naukri rows share titles like "Software Engineer").
    exploded_df.attrs["total_postings"] = len(df)

    if unmatched_counts:
        # Print most frequent unmatched terms first — those are the ones
        # worth adding to the taxonomy.
        ranked = sorted(unmatched_counts.items(), key=lambda x: (-x[1], x[0]))
        print(f"\n{len(unmatched_counts)} unmatched skill terms "
              f"({sum(unmatched_counts.values())} occurrences) — "
              f"consider adding repeated real skills to data/skill_taxonomy.csv:")
        for term, count in ranked[:40]:
            print(f"  - ({count}) {term}")
        if len(ranked) > 40:
            print(f"  ...and {len(ranked) - 40} more")

    return exploded_df


UMBRELLA_CATEGORY = "Meta / Umbrella"


def compute_demand(exploded_df: pd.DataFrame) -> pd.DataFrame:
    """Aggregate into overall skill demand frequency, sorted descending.

    Rows in the Meta / Umbrella category (e.g. "Software Engineering",
    "Coding") are kept in the output with is_umbrella=True so they can be
    reported separately, but Phase 3 gap scores should filter them out of
    the core ranked list — they are near-universal tags with little
    specific signal and would otherwise show artificially low gaps.
    """
    total_postings = exploded_df.attrs.get("total_postings")
    if not total_postings:
        total_postings = (
            exploded_df["posting_id"].nunique()
            if "posting_id" in exploded_df.columns and len(exploded_df)
            else max(exploded_df["job_title"].nunique(), 1) if len(exploded_df) else 1
        )
    demand = (
        exploded_df.groupby(["skill_id", "canonical_name", "category"])
        .size()
        .reset_index(name="posting_count")
    )
    demand["demand_pct"] = (demand["posting_count"] / total_postings * 100).round(1)
    demand["is_umbrella"] = demand["category"] == UMBRELLA_CATEGORY
    return demand.sort_values("posting_count", ascending=False)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", default="data/sample_job_postings.csv")
    parser.add_argument("--output", default="data/job_skill_demand.csv")
    args = parser.parse_args()

    exploded_df = clean_postings(args.input)
    demand_df = compute_demand(exploded_df)

    demand_df.to_csv(args.output, index=False)
    core = demand_df[~demand_df["is_umbrella"]]
    umbrella = demand_df[demand_df["is_umbrella"]]

    print(f"\nWrote {len(demand_df)} ranked skills to {args.output}"
          f" ({len(core)} core, {len(umbrella)} umbrella/meta)")
    if len(umbrella):
        print("\nUmbrella/meta terms (excluded from core ranking — see README):")
        print(umbrella[["skill_id", "canonical_name", "posting_count", "demand_pct"]]
              .to_string(index=False))
    print("\nTop skills by demand (core only):")
    print(core.head(10).to_string(index=False))


if __name__ == "__main__":
    main()
