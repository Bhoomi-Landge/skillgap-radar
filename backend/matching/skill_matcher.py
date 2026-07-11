"""
skill_matcher.py

Shared matching logic: takes raw text (a job posting's "Key Skills" field,
or a phrase extracted from a curriculum PDF) and maps it onto a canonical
skill from data/skill_taxonomy.csv.

Both the job-postings pipeline and the curriculum pipeline import this
module, so a skill only ever needs to be defined once in the taxonomy CSV
and both sides of the gap analysis speak the same "language".

Matching strategy (deliberately simple to start — Cursor can help you
upgrade to embedding-based matching later if exact/fuzzy isn't catching
enough real-world phrasing):
    1. Normalize the input text (lowercase, strip punctuation/whitespace).
    2. Exact match against canonical_name or any alias.
    3. If no exact match, fuzzy match (rapidfuzz token_sort_ratio) against
       variants of length >= 4, above a similarity threshold (90). Short
       variants like "c" / "r" are exact-only to avoid false positives.
    4. Return None if nothing matches well enough — don't force a match.
"""

import re
import pandas as pd
from rapidfuzz import fuzz, process

TAXONOMY_PATH = "data/skill_taxonomy.csv"
FUZZY_MATCH_THRESHOLD = 90  # 0-100; raised from 85 to cut near-misses like "Working Set"→"networking"


def load_taxonomy(path: str = TAXONOMY_PATH) -> pd.DataFrame:
    """Load the skill taxonomy and expand aliases into a flat lookup table."""
    df = pd.read_csv(path)
    df["aliases"] = df["aliases"].fillna("")
    return df


def build_lookup(taxonomy: pd.DataFrame) -> dict:
    """
    Build a flat dict of {normalized_variant: skill_id} covering every
    canonical name AND every alias, so exact matching is a single dict lookup.
    """
    lookup = {}
    for _, row in taxonomy.iterrows():
        variants = [row["canonical_name"]] + [
            a for a in row["aliases"].split("|") if a
        ]
        for variant in variants:
            lookup[_normalize(variant)] = row["skill_id"]
    return lookup


def _normalize(text: str) -> str:
    text = text.lower().strip()
    text = re.sub(r"[^a-z0-9+.# ]", "", text)  # keep +, #, . for C++, C#, .NET
    text = re.sub(r"\s+", " ", text)
    return text


def match_skill(raw_text: str, lookup: dict, taxonomy: pd.DataFrame) -> str | None:
    """
    Match a single raw skill string (e.g. "reactjs", "Power-BI") to a
    skill_id from the taxonomy. Returns None if no good match is found —
    inspect unmatched terms regularly and add them to the taxonomy CSV.
    """
    normalized = _normalize(raw_text)
    if not normalized:
        return None

    # 1. Exact match
    if normalized in lookup:
        return lookup[normalized]

    # 2. Fuzzy match — but only for longer strings.
    # Short taxonomy variants ("c", "r", "go", "ai") cause WRatio to
    # falsely match unrelated words ("Coding"→C, "Software"→R). Restrict
    # fuzzy candidates to variants of length >= 4 and require the query
    # itself to be at least 3 chars; use token_sort_ratio for stricter
    # whole-string similarity than WRatio's partial matching.
    if len(normalized) < 3:
        return None

    fuzzy_choices = [c for c in lookup.keys() if len(c) >= 4]
    if not fuzzy_choices:
        return None

    result = process.extractOne(
        normalized, fuzzy_choices, scorer=fuzz.token_sort_ratio
    )
    if result and result[1] >= FUZZY_MATCH_THRESHOLD:
        matched_variant = result[0]
        return lookup[matched_variant]

    return None


def match_skill_list(raw_terms: list[str]) -> pd.DataFrame:
    """
    Convenience function: match a list of raw skill strings and return a
    DataFrame with the original term, matched skill_id, canonical_name,
    category, and whether it matched.
    """
    taxonomy = load_taxonomy()
    lookup = build_lookup(taxonomy)
    taxonomy_by_id = taxonomy.set_index("skill_id")

    rows = []
    for term in raw_terms:
        skill_id = match_skill(term, lookup, taxonomy)
        if skill_id:
            rows.append({
                "raw_term": term,
                "skill_id": skill_id,
                "canonical_name": taxonomy_by_id.loc[skill_id, "canonical_name"],
                "category": taxonomy_by_id.loc[skill_id, "category"],
                "matched": True,
            })
        else:
            rows.append({
                "raw_term": term,
                "skill_id": None,
                "canonical_name": None,
                "category": None,
                "matched": False,
            })
    return pd.DataFrame(rows)


if __name__ == "__main__":
    # Quick manual test — run this file directly to sanity-check matching.
    test_terms = ["Reactjs", "power bi", "ML", "Node JS", "totally made up skill"]
    print(match_skill_list(test_terms))
