"""
compute_gap_scores.py

Join job-side demand (data/job_skill_demand.csv) with curriculum-side
coverage (data/curriculum_skill_coverage.csv) on skill_id, then score the
gap between what industry asks for and what the syllabus covers.

Scoring:
  demand_score   = min-max normalize posting_count → 0–100
  coverage_score = min-max normalize weighted curriculum mentions → 0–100
                   detailed_module row weight = 1.0
                   title_only row weight      = 0.4
  gap_score      = demand_score - coverage_score

Meta / Umbrella skills (is_umbrella=True on the demand table, or
category == "Meta / Umbrella") are excluded from the core ranked output
and printed separately — they would otherwise dominate both sides and
deflate meaningful gaps.

Usage:
    python backend/analysis/compute_gap_scores.py \
        --demand data/job_skill_demand.csv \
        --coverage data/curriculum_skill_coverage.csv \
        --output data/skill_gap_analysis.csv
"""

from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

DETAILED_WEIGHT = 1.0
TITLE_ONLY_WEIGHT = 0.4


def _minmax_0_100(series: pd.Series) -> pd.Series:
    """Min-max scale a numeric series onto [0, 100]. Flat series → all 0."""
    lo = series.min()
    hi = series.max()
    if pd.isna(lo) or pd.isna(hi) or hi == lo:
        return pd.Series(0.0, index=series.index)
    return (series - lo) / (hi - lo) * 100.0


def _is_umbrella_row(row: pd.Series) -> bool:
    if "is_umbrella" in row.index and bool(row["is_umbrella"]) is True:
        return True
    if "category" in row.index and row["category"] == "Meta / Umbrella":
        return True
    return False


def build_coverage_weights(coverage: pd.DataFrame) -> pd.DataFrame:
    """Aggregate curriculum rows into a weighted mention count per skill_id."""
    df = coverage.copy()
    if "coverage_type" not in df.columns:
        df["coverage_type"] = "detailed_module"

    def weight(ctype: str) -> float:
        if ctype == "title_only":
            return TITLE_ONLY_WEIGHT
        return DETAILED_WEIGHT

    df["weight"] = df["coverage_type"].map(weight)
    agg = (
        df.groupby("skill_id", as_index=False)
        .agg(
            weighted_coverage=("weight", "sum"),
            canonical_name=("canonical_name", "first"),
            category=("category", "first"),
        )
    )
    return agg


def compute_gap_scores(
    demand_path: str,
    coverage_path: str,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """
    Return (core_gaps, umbrella_gaps), both sorted by gap_score descending.
    """
    demand = pd.read_csv(demand_path)
    coverage = pd.read_csv(coverage_path)

    required_demand = {"skill_id", "canonical_name", "category", "posting_count"}
    missing = required_demand - set(demand.columns)
    if missing:
        raise ValueError(f"Demand CSV missing columns: {sorted(missing)}")
    if "skill_id" not in coverage.columns:
        raise ValueError("Coverage CSV missing skill_id")

    cov = build_coverage_weights(coverage)
    demand_cols = ["skill_id", "canonical_name", "category", "posting_count"]
    if "is_umbrella" in demand.columns:
        demand_cols.append("is_umbrella")

    # Outer join: demand-only → coverage 0; coverage-only → demand 0.
    merged = pd.merge(
        demand[demand_cols],
        cov[["skill_id", "weighted_coverage"]],
        on="skill_id",
        how="outer",
    )

    # Curriculum-only skills: pull names/categories from coverage.
    cov_meta = coverage.drop_duplicates("skill_id").set_index("skill_id")
    missing_name = merged["canonical_name"].isna()
    if missing_name.any():
        merged.loc[missing_name, "canonical_name"] = merged.loc[
            missing_name, "skill_id"
        ].map(cov_meta["canonical_name"])
        merged.loc[missing_name, "category"] = merged.loc[
            missing_name, "skill_id"
        ].map(cov_meta["category"])

    merged["posting_count"] = merged["posting_count"].fillna(0)
    merged["weighted_coverage"] = merged["weighted_coverage"].fillna(0.0)

    if "is_umbrella" not in merged.columns:
        merged["is_umbrella"] = False
    merged["is_umbrella"] = merged["is_umbrella"].fillna(False) | (
        merged["category"].fillna("") == "Meta / Umbrella"
    )

    # Normalize across the full joined skill set (before umbrella split) so
    # core and umbrella scores share the same 0–100 scale.
    demand_raw = _minmax_0_100(merged["posting_count"])
    coverage_raw = _minmax_0_100(merged["weighted_coverage"])

    # Sanity check: are top-gap "0.0" coverage scores genuinely zero, or
    # tiny non-zeros that round down at 2 d.p.?
    check_ids = ["S003", "S019", "S121", "S042", "S064", "S020"]
    print("\ncoverage_score (6 d.p., pre-round) for selected skills:")
    for sid in check_ids:
        rows = merged.loc[merged["skill_id"] == sid]
        if rows.empty:
            print(f"  {sid}: NOT IN JOINED TABLE")
            continue
        row = rows.iloc[0]
        raw = float(coverage_raw.loc[row.name])
        w = float(row["weighted_coverage"])
        print(
            f"  {sid} {row['canonical_name']}: "
            f"coverage_score={raw:.6f}  "
            f"(weighted_coverage={w:.6f})"
        )

    merged["demand_score"] = demand_raw.round(2)
    merged["coverage_score"] = coverage_raw.round(2)
    merged["gap_score"] = (merged["demand_score"] - merged["coverage_score"]).round(2)

    cols = [
        "skill_id", "canonical_name", "category",
        "demand_score", "coverage_score", "gap_score",
    ]
    core = (
        merged.loc[~merged["is_umbrella"], cols]
        .sort_values(["gap_score", "demand_score"], ascending=[False, False])
        .reset_index(drop=True)
    )
    umbrella = (
        merged.loc[merged["is_umbrella"], cols]
        .sort_values(["gap_score", "demand_score"], ascending=[False, False])
        .reset_index(drop=True)
    )
    return core, umbrella


def main():
    parser = argparse.ArgumentParser(
        description="Compute demand-vs-coverage skill gap scores."
    )
    parser.add_argument("--demand", default="data/job_skill_demand.csv")
    parser.add_argument("--coverage", default="data/curriculum_skill_coverage.csv")
    parser.add_argument("--output", default="data/skill_gap_analysis.csv")
    args = parser.parse_args()

    core, umbrella = compute_gap_scores(args.demand, args.coverage)

    Path(args.output).parent.mkdir(parents=True, exist_ok=True)
    core.to_csv(args.output, index=False)

    print(f"\nWrote {len(core)} core skills to {args.output}")
    print(f"(excluded {len(umbrella)} umbrella/meta skills from core ranking)")

    print("\nTop 15 highest-gap skills (demand >> coverage):")
    print(
        core.head(15)[
            ["skill_id", "canonical_name", "category",
             "demand_score", "coverage_score", "gap_score"]
        ].to_string(index=False)
    )

    if len(umbrella):
        print("\nUmbrella / meta skills (reported separately, not in core CSV):")
        print(umbrella.to_string(index=False))

    print("\nBottom 5 (coverage >= demand — taught more than demanded):")
    print(
        core.tail(5)[
            ["skill_id", "canonical_name", "demand_score",
             "coverage_score", "gap_score"]
        ].to_string(index=False)
    )


if __name__ == "__main__":
    main()
