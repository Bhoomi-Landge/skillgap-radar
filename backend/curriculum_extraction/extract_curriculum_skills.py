"""
extract_curriculum_skills.py

Parse an AICTE (or similar) curriculum PDF and extract the skills/topics it
covers, matched against the same taxonomy used for job postings
(backend/matching/skill_matcher.py).

Verified against data/curriculum/aicte_cse.pdf (AICTE UG CSE model
curriculum, Jan 2018, IIIT-Delhi mirror). That PDF is structured as:

    PCC-CS### Course Name  3L:0T:4P  N Credits
    ...
    Detailed contents
    Module 1:
      <comma-separated / prose topic list>
    Module 2:
      ...

Note: the BUILD_GUIDE assumed "Unit N:" headers; this AICTE CSE PDF uses
"Module N:" instead. split_into_units() matches Module headers (and will
also accept Unit headers if a future syllabus uses them). Courses without
module breaks (e.g. Object Oriented Programming) are kept as a single
unit_number=0 chunk of their detailed-contents section.

Usage:
    python backend/curriculum_extraction/extract_curriculum_skills.py \
        --input data/curriculum/aicte_cse.pdf \
        --output data/curriculum_skill_coverage.csv
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

import pandas as pd
import pdfplumber

sys.path.append(str(Path(__file__).resolve().parents[2]))  # repo root
from backend.matching.skill_matcher import (  # noqa: E402
    build_lookup,
    load_taxonomy,
    match_skill,
)

# Lazy-loaded so --help / import doesn't download the embedding model.
_keybert_model = None

# Professional-core course header, e.g.
#   "PCC-CS301 Data Structure & Algorithms 3L:0T: 4P 5 credits"
#   "PCC- CS403 Operating Systems 3L:0T:4P 5 Credits"
COURSE_HEADER_RE = re.compile(
    r"(PCC-?\s*CS-?\s*\d+)\s+([^\n]+?)\s+(\d\s*L\s*:\s*\d\s*T\s*:[^\n]*)",
    re.IGNORECASE,
)

# Module / Unit markers used inside a course body.
MODULE_HEADER_RE = re.compile(
    r"(?im)^(?:Module|Unit)\s*([0-9IVX]+)\s*:?\s*$"
)

PAGE_NOISE_RE = re.compile(
    r"(?m)^(?:AICTE Model Curriculum.*|"
    r"All India Council for Technical Education|"
    r".*\|\s*P\s*a\s*ge\s*|"
    r"\d+\s*\|\s*P\s*a\s*ge.*)$"
)


def extract_text_from_pdf(pdf_path: str) -> str:
    """Extract full text from a curriculum PDF with pdfplumber, page by page."""
    pages: list[str] = []
    with pdfplumber.open(pdf_path) as pdf:
        for page in pdf.pages:
            pages.append(page.extract_text() or "")
    text = "\n".join(pages)
    # Drop repeating running headers / page footers that confuse splitting.
    text = PAGE_NOISE_RE.sub("", text)
    return text


def _normalize_course_code(code: str) -> str:
    return re.sub(r"\s+", "", code.upper().replace("PCC-", "PCC-"))


def _clean_course_title(title: str) -> str:
    title = re.sub(r"\s+", " ", title).strip(" -–")
    # Titles sometimes wrap mid-phrase onto the credit line; keep readable form.
    return title


def _module_number(raw: str) -> int:
    raw = raw.strip().upper()
    roman = {"I": 1, "II": 2, "III": 3, "IV": 4, "V": 5, "VI": 6, "VII": 7, "VIII": 8}
    if raw in roman:
        return roman[raw]
    try:
        return int(raw)
    except ValueError:
        return 0


def _slice_detailed_contents(body: str) -> str:
    """Prefer the 'Detailed contents' section when present; else use full body."""
    m = re.search(r"(?is)Detailed\s+contents\s*:?\s*(.*)", body)
    if m:
        body = m.group(1)
    # Cut trailing book lists / outcomes — they are not taught topics.
    body = re.split(
        r"(?im)^(?:Suggested\s+books|Suggested\s+reference\s+books|"
        r"Course\s+Outcomes|Text\s+Books|Reference\s+Books)\b",
        body,
        maxsplit=1,
    )[0]
    return body.strip()


def split_into_units(text: str) -> list[dict]:
    """
    Split AICTE-style curriculum text into course/module chunks.

    Returns a list of dicts:
        {"course_code", "course_name", "unit_number", "text"}

    unit_number follows Module/Unit numbering in the PDF (1, 2, 3...).
    Courses with no Module/Unit headers get unit_number=0.
    """
    matches = list(COURSE_HEADER_RE.finditer(text))
    units: list[dict] = []

    for i, match in enumerate(matches):
        code = _normalize_course_code(match.group(1))
        title = _clean_course_title(match.group(2))
        start = match.end()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        body = _slice_detailed_contents(text[start:end])
        if not body or len(body) < 40:
            continue

        module_matches = list(MODULE_HEADER_RE.finditer(body))
        if not module_matches:
            units.append({
                "course_code": code,
                "course_name": title,
                "unit_number": 0,
                "text": body,
            })
            continue

        for j, mod in enumerate(module_matches):
            mod_start = mod.end()
            mod_end = (
                module_matches[j + 1].start()
                if j + 1 < len(module_matches)
                else len(body)
            )
            mod_text = body[mod_start:mod_end].strip()
            if len(mod_text) < 20:
                continue
            units.append({
                "course_code": code,
                "course_name": title,
                "unit_number": _module_number(mod.group(1)),
                "text": mod_text,
            })

    return units


def _get_keybert():
    global _keybert_model
    if _keybert_model is None:
        from keybert import KeyBERT
        # MiniLM is the KeyBERT default — small enough for CPU, good enough
        # for short syllabus topic paragraphs.
        _keybert_model = KeyBERT(model="all-MiniLM-L6-v2")
    return _keybert_model


def extract_keyphrases(unit_text: str, top_n: int = 5) -> list[str]:
    """Return top_n candidate skill phrases for a unit via KeyBERT."""
    cleaned = re.sub(r"\s+", " ", unit_text).strip()
    if len(cleaned) < 20:
        return []

    kw_model = _get_keybert()
    # Prefer multi-word phrases — single tokens like "data"/"system" are noisy.
    raw = kw_model.extract_keywords(
        cleaned,
        keyphrase_ngram_range=(1, 3),
        stop_words="english",
        top_n=top_n,
        use_maxsum=True,
        nr_candidates=max(20, top_n * 4),
    )
    return [phrase for phrase, _score in raw]


def topic_list_phrases(unit_text: str) -> list[str]:
    """
    Pull short topic fragments from AICTE-style comma/semicolon lists.

    These are often closer to taxonomy names than KeyBERT phrases alone
    (e.g. "Deadlock Avoidance", "System Calls", "Relational algebra").
    """
    cleaned = re.sub(r"\s+", " ", unit_text).strip()
    phrases: list[str] = []
    for fragment in re.split(r"[,;]", cleaned):
        frag = fragment.strip(" .:-")
        # Drop leading labels like "Introduction:" / "Processes:"
        frag = re.sub(r"^[A-Za-z][A-Za-z0-9 /&+-]{0,40}:\s*", "", frag).strip()
        words = frag.split()
        if 2 <= len(words) <= 6 and 8 <= len(frag) <= 60:
            phrases.append(frag)
    return phrases


def lexicon_hits(unit_text: str, lookup: dict, taxonomy_by_id) -> list[str]:
    """
    Find taxonomy variants that appear as whole phrases inside unit text.

    Curriculum prose often names skills directly ("Operating Systems",
    "Machine Learning", "SQL") even when KeyBERT misses them. Longer
    variants are checked first so "machine learning" wins over "learning".
    Skips Meta/Umbrella skills and very short/generic single-token variants.
    """
    from backend.matching.skill_matcher import _normalize

    normalized = f" {_normalize(unit_text)} "
    hits: list[str] = []
    for variant in sorted(lookup.keys(), key=len, reverse=True):
        # Skip ultra-short / single-token generics ("network", "algorithms")
        # that appear in many unrelated modules.
        if len(variant) < 6 or " " not in variant and len(variant) < 12:
            continue
        skill_id = lookup[variant]
        if taxonomy_by_id.loc[skill_id, "category"] == "Meta / Umbrella":
            continue
        needle = f" {variant} "
        if needle in normalized:
            hits.append(variant)
            normalized = normalized.replace(needle, " ")
    return hits


def build_curriculum_skill_table(
    pdf_path: str,
    top_n: int = 5,
    unmatched_path: str | None = "data/curriculum_unmatched_terms.csv",
) -> pd.DataFrame:
    """
    Full pipeline: PDF → units → candidate phrases → taxonomy matches.

    Candidates per unit:
      1. course name (courses map cleanly onto taxonomy fundamentals)
      2. KeyBERT top_n keyphrases
      3. comma/semicolon topic-list fragments from the syllabus text
      4. direct lexicon hits of taxonomy variants inside the unit text

    Every candidate that fails match_skill() (threshold 90) is counted and,
    when unmatched_path is set, written to a CSV for review:
        raw_phrase, occurrence_count, example_course, example_unit,
        example_source

    Output columns (row-level matches, ready to aggregate later):
        course_code, course_name, unit_number, raw_phrase,
        skill_id, canonical_name, category
    """
    text = extract_text_from_pdf(pdf_path)
    units = split_into_units(text)
    if not units:
        raise RuntimeError(
            f"No course/module units found in {pdf_path}. "
            "Check that the PDF uses PCC-CS course headers and Module/Unit sections."
        )

    taxonomy = load_taxonomy()
    lookup = build_lookup(taxonomy)
    taxonomy_by_id = taxonomy.set_index("skill_id")

    rows: list[dict] = []
    # phrase -> {count, example_course, example_unit, example_source}
    unmatched: dict[str, dict] = {}
    # Deduplicate by (course, unit, skill_id) — keep first raw_phrase that matched.
    seen_skill_keys: set[tuple] = set()

    for unit in units:
        tagged_candidates: list[tuple[str, str]] = [
            (unit["course_name"], "course_name")
        ]
        tagged_candidates.extend(
            (p, "keybert") for p in extract_keyphrases(unit["text"], top_n=top_n)
        )
        tagged_candidates.extend(
            (p, "topic_fragment") for p in topic_list_phrases(unit["text"])
        )
        tagged_candidates.extend(
            (p, "lexicon")
            for p in lexicon_hits(unit["text"], lookup, taxonomy_by_id)
        )

        # Deduplicate candidate strings (case-insensitive) preserving order.
        seen_phrases: set[str] = set()
        unique_candidates: list[tuple[str, str]] = []
        for phrase, source in tagged_candidates:
            key = phrase.lower().strip()
            if key and key not in seen_phrases:
                seen_phrases.add(key)
                unique_candidates.append((phrase.strip(), source))

        for phrase, source in unique_candidates:
            skill_id = match_skill(phrase, lookup, taxonomy)
            if not skill_id:
                entry = unmatched.get(phrase)
                if entry is None:
                    unmatched[phrase] = {
                        "occurrence_count": 1,
                        "example_course": unit["course_name"],
                        "example_unit": unit["unit_number"],
                        "example_source": source,
                    }
                else:
                    entry["occurrence_count"] += 1
                continue

            # Umbrella tags add little coverage signal for gap analysis.
            if taxonomy_by_id.loc[skill_id, "category"] == "Meta / Umbrella":
                continue

            skill_key = (unit["course_code"], unit["unit_number"], skill_id)
            if skill_key in seen_skill_keys:
                continue
            seen_skill_keys.add(skill_key)

            rows.append({
                "course_code": unit["course_code"],
                "course_name": unit["course_name"],
                "unit_number": unit["unit_number"],
                "raw_phrase": phrase,
                "skill_id": skill_id,
                "canonical_name": taxonomy_by_id.loc[skill_id, "canonical_name"],
                "category": taxonomy_by_id.loc[skill_id, "category"],
            })

    unmatched_df = pd.DataFrame([
        {
            "raw_phrase": phrase,
            "occurrence_count": meta["occurrence_count"],
            "example_course": meta["example_course"],
            "example_unit": meta["example_unit"],
            "example_source": meta["example_source"],
        }
        for phrase, meta in unmatched.items()
    ])
    if len(unmatched_df):
        unmatched_df = unmatched_df.sort_values(
            ["occurrence_count", "raw_phrase"], ascending=[False, True]
        ).reset_index(drop=True)

    if unmatched_path:
        Path(unmatched_path).parent.mkdir(parents=True, exist_ok=True)
        unmatched_df.to_csv(unmatched_path, index=False)
        print(f"\nWrote {len(unmatched_df)} unmatched phrases to {unmatched_path}")

    if len(unmatched_df):
        print(f"\nTop 30 unmatched curriculum phrases "
              f"(of {len(unmatched_df)} distinct, "
              f"{int(unmatched_df['occurrence_count'].sum())} occurrences):")
        for _, row in unmatched_df.head(30).iterrows():
            print(
                f"  - ({row['occurrence_count']}) {row['raw_phrase']}  "
                f"[{row['example_source']} | {row['example_course']} "
                f"unit {row['example_unit']}]"
            )

    df = pd.DataFrame(rows)
    print(f"\nParsed {len(units)} course/module units from {pdf_path}")
    print(f"Matched {len(df)} skill rows across "
          f"{df['course_name'].nunique() if len(df) else 0} courses")
    return df


def main():
    parser = argparse.ArgumentParser(
        description="Extract taxonomy-matched skills from a curriculum PDF."
    )
    parser.add_argument(
        "--input",
        default="data/curriculum/aicte_cse.pdf",
        help="Path to curriculum PDF",
    )
    parser.add_argument(
        "--output",
        default="data/curriculum_skill_coverage.csv",
        help="Output CSV path",
    )
    parser.add_argument(
        "--unmatched-output",
        default="data/curriculum_unmatched_terms.csv",
        help="CSV of candidate phrases that did not match the taxonomy",
    )
    parser.add_argument(
        "--top-n",
        type=int,
        default=5,
        help="KeyBERT keyphrases per unit (default 5)",
    )
    args = parser.parse_args()

    df = build_curriculum_skill_table(
        args.input,
        top_n=args.top_n,
        unmatched_path=args.unmatched_output,
    )
    if df.empty:
        raise SystemExit("No skills matched — check PDF structure / taxonomy.")

    Path(args.output).parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(args.output, index=False)
    print(f"\nWrote {len(df)} rows to {args.output}")
    print("\nSample matched skills:")
    print(
        df[["course_name", "unit_number", "raw_phrase", "canonical_name", "category"]]
        .head(20)
        .to_string(index=False)
    )
    print("\nSkills per course:")
    print(
        df.groupby("course_name")["skill_id"]
        .nunique()
        .sort_values(ascending=False)
        .to_string()
    )


if __name__ == "__main__":
    main()
