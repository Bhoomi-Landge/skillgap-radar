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

Coverage types:
  - detailed_module — course has extractable Module/Unit syllabus text
  - title_only — course appears only in credit/elective tables in this PDF
    (no module body); we match the course title against the taxonomy and
    do not fabricate module content. Scoped to core PCC-CS + listed ESC/PEC
    titles in this file — Volume II common-course detail is out of scope.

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

# Filler prefixes stripped before match_skill() so
# "Basic concepts of Cryptography" → "Cryptography".
FILLER_PREFIX_RE = re.compile(
    r"^(?:basic\s+concepts?\s+of|introduction\s+to|basics?\s+of|"
    r"overview\s+of|fundamentals?\s+of)\s+",
    re.IGNORECASE,
)

# Courses that appear in this PDF's credit / elective tables but have no
# extractable Module body here. Matched title-only (coverage_type=title_only).
TITLE_ONLY_COURSES: list[dict] = [
    {"course_code": "PCC-CS302", "course_name": "IT Workshop (Sci Lab/MATLAB)"},
    {"course_code": "ESC101", "course_name": "Basic Electrical Engineering"},
    {"course_code": "ESC102", "course_name": "Engineering Graphics & Design"},
    {"course_code": "ESC201", "course_name": "Programming for Problem Solving"},
    {"course_code": "ESC202", "course_name": "Workshop/Manufacturing Practices"},
    {"course_code": "ESC301", "course_name": "Analog Electronic Circuits"},
    {"course_code": "ESC302", "course_name": "Digital Electronics"},
    {"course_code": "ESC501", "course_name": "Signals and Systems"},
    {"course_code": "PEC-CS-GT", "course_name": "Graph Theory"},
    {"course_code": "PEC-CS-SE", "course_name": "Software Engineering"},
    {"course_code": "PEC-CS-ES", "course_name": "Embedded Systems"},
    {"course_code": "PEC-CS-AI", "course_name": "Artificial Intelligence"},
    {"course_code": "PEC-CS-CNS", "course_name": "Cryptography & Network Security"},
    {"course_code": "PEC-CS-IOT", "course_name": "Internet-of-Things"},
    {"course_code": "PEC-CS-DA", "course_name": "Data Analytics"},
    {"course_code": "PEC-CS-ML", "course_name": "Machine Learning"},
]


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


def clean_phrase_for_matching(phrase: str) -> str:
    """Strip common syllabus filler prefixes before taxonomy matching."""
    cleaned = re.sub(r"\s+", " ", phrase).strip(" .:-")
    cleaned = FILLER_PREFIX_RE.sub("", cleaned).strip(" .:-")
    return cleaned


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


def match_title_only_courses(taxonomy: pd.DataFrame, lookup: dict) -> list[dict]:
    """
    Match TITLE_ONLY_COURSES by course title alone (no fabricated modules).

    unit_number is empty for these rows; coverage_type=title_only.
    Meta/Umbrella matches are kept here — e.g. a course literally named
    "Software Engineering" should still appear as title_only coverage.
    """
    taxonomy_by_id = taxonomy.set_index("skill_id")
    rows: list[dict] = []
    for course in TITLE_ONLY_COURSES:
        phrase = clean_phrase_for_matching(course["course_name"])
        # Strip parenthetical lab notes: "IT Workshop (Sci Lab/MATLAB)" → try both
        bare = re.sub(r"\s*\([^)]*\)\s*", " ", phrase).strip()
        skill_id = match_skill(phrase, lookup, taxonomy)
        if not skill_id and bare != phrase:
            skill_id = match_skill(bare, lookup, taxonomy)
        if not skill_id:
            alt = phrase.replace("&", "and").replace("-", " ")
            skill_id = match_skill(alt, lookup, taxonomy)
        if not skill_id:
            print(f"  title_only unmatched: {course['course_code']} "
                  f"{course['course_name']}")
            continue
        rows.append({
            "course_code": course["course_code"],
            "course_name": course["course_name"],
            "unit_number": "",
            "raw_phrase": course["course_name"],
            "skill_id": skill_id,
            "canonical_name": taxonomy_by_id.loc[skill_id, "canonical_name"],
            "category": taxonomy_by_id.loc[skill_id, "category"],
            "coverage_type": "title_only",
        })
    return rows


def rematch_unmatched_csv(
    unmatched_csv: str,
    taxonomy: pd.DataFrame,
    lookup: dict,
) -> dict:
    """
    Re-score a previous unmatched-terms CSV after phrase cleaning (+ current
    taxonomy). Returns counts for the validation report.
    """
    path = Path(unmatched_csv)
    if not path.exists():
        return {"previous_total": 0, "now_matched": 0, "examples": []}

    prev = pd.read_csv(path)
    previous_total = len(prev)
    now_matched = 0
    examples: list[tuple[str, str, str]] = []
    taxonomy_by_id = taxonomy.set_index("skill_id")

    for phrase in prev["raw_phrase"].astype(str):
        cleaned = clean_phrase_for_matching(phrase)
        skill_id = match_skill(cleaned, lookup, taxonomy)
        if skill_id and taxonomy_by_id.loc[skill_id, "category"] != "Meta / Umbrella":
            now_matched += 1
            if len(examples) < 15:
                examples.append((
                    phrase,
                    cleaned,
                    taxonomy_by_id.loc[skill_id, "canonical_name"],
                ))

    return {
        "previous_total": previous_total,
        "now_matched": now_matched,
        "examples": examples,
    }


def build_curriculum_skill_table(
    pdf_path: str,
    top_n: int = 5,
    unmatched_path: str | None = "data/curriculum_unmatched_terms.csv",
    rematch_from: str | None = None,
) -> pd.DataFrame:
    """
    Full pipeline: PDF → units → candidate phrases → taxonomy matches,
    plus title-only rows for table-listed courses without module bodies.

    Candidates per detailed unit:
      1. course name
      2. KeyBERT top_n keyphrases
      3. comma/semicolon topic-list fragments
      4. direct lexicon hits of taxonomy variants inside the unit text

    Every candidate is passed through clean_phrase_for_matching() before
    match_skill(). Failures are written to unmatched_path when set.

    If rematch_from points at a previous unmatched CSV, print how many of
    those phrases now match after cleaning + current taxonomy.

    Output columns:
        course_code, course_name, unit_number, raw_phrase,
        skill_id, canonical_name, category, coverage_type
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

    rematch_stats = {"previous_total": 0, "now_matched": 0, "examples": []}
    if rematch_from:
        rematch_stats = rematch_unmatched_csv(rematch_from, taxonomy, lookup)
        if rematch_stats["previous_total"]:
            print(
                f"\nPhrase-cleaning rematch on previous unmatched CSV "
                f"({rematch_from}): "
                f"{rematch_stats['now_matched']}/{rematch_stats['previous_total']} "
                f"now match"
            )
            for raw, cleaned, name in rematch_stats["examples"]:
                print(f"  ✓ {raw!r} → {cleaned!r} → {name}")

    rows: list[dict] = []
    unmatched: dict[str, dict] = {}
    # Deduplicate by (course, unit, skill_id, coverage_type).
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
            cleaned = clean_phrase_for_matching(phrase)
            if not cleaned:
                continue
            skill_id = match_skill(cleaned, lookup, taxonomy)
            if not skill_id:
                entry = unmatched.get(phrase)
                if entry is None:
                    unmatched[phrase] = {
                        "occurrence_count": 1,
                        "example_course": unit["course_name"],
                        "example_unit": unit["unit_number"],
                        "example_source": source,
                        "cleaned_phrase": cleaned,
                    }
                else:
                    entry["occurrence_count"] += 1
                continue

            if taxonomy_by_id.loc[skill_id, "category"] == "Meta / Umbrella":
                continue

            skill_key = (
                unit["course_code"], unit["unit_number"], skill_id, "detailed_module"
            )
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
                "coverage_type": "detailed_module",
            })

    print(f"\nTitle-only courses ({len(TITLE_ONLY_COURSES)} candidates):")
    title_rows = match_title_only_courses(taxonomy, lookup)
    rows.extend(title_rows)
    print(f"  matched {len(title_rows)} / {len(TITLE_ONLY_COURSES)} title-only courses")

    unmatched_df = pd.DataFrame([
        {
            "raw_phrase": phrase,
            "cleaned_phrase": meta.get("cleaned_phrase", phrase),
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
    n_courses = df["course_name"].nunique() if len(df) else 0
    print(f"\nParsed {len(units)} detailed course/module units from {pdf_path}")
    print(f"Matched {len(df)} skill rows across {n_courses} courses")
    if len(df):
        print("Rows by coverage_type:")
        print(df["coverage_type"].value_counts().to_string())

    df.attrs["rematch_stats"] = rematch_stats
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

    unmatched_path = Path(args.unmatched_output)
    rematch_from = None
    if unmatched_path.exists():
        rematch_from = str(unmatched_path.with_suffix(".csv.prev"))
        Path(rematch_from).write_bytes(unmatched_path.read_bytes())

    df = build_curriculum_skill_table(
        args.input,
        top_n=args.top_n,
        unmatched_path=args.unmatched_output,
        rematch_from=rematch_from,
    )
    if df.empty:
        raise SystemExit("No skills matched — check PDF structure / taxonomy.")

    Path(args.output).parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(args.output, index=False)
    print(f"\nWrote {len(df)} rows to {args.output}")
    print(f"Distinct courses: {df['course_name'].nunique()}")
    print("\nRows by coverage_type:")
    print(df["coverage_type"].value_counts().to_string())
    print("\nCourses by coverage_type:")
    print(
        df.groupby("coverage_type")["course_name"]
        .nunique()
        .to_string()
    )
    rematch = df.attrs.get("rematch_stats", {})
    if rematch.get("previous_total"):
        print(
            f"\nPreviously-unmatched terms now matching: "
            f"{rematch['now_matched']} / {rematch['previous_total']}"
        )
    print("\nSample matched skills:")
    cols = [
        "course_name", "unit_number", "raw_phrase",
        "canonical_name", "coverage_type",
    ]
    print(df[cols].head(25).to_string(index=False))
    print("\nTitle-only rows:")
    title_df = df[df["coverage_type"] == "title_only"]
    if len(title_df):
        print(
            title_df[["course_code", "course_name", "canonical_name"]]
            .to_string(index=False)
        )
    else:
        print("  (none)")


if __name__ == "__main__":
    main()
