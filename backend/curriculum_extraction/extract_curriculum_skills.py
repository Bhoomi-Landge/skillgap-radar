"""
extract_curriculum_skills.py

STATUS: stub — this is the next piece to build in Cursor.

Goal: parse a curriculum PDF (AICTE model curriculum, or your college's
actual syllabus) and extract the skills/topics it covers, matched against
the same taxonomy used for job postings (backend/matching/skill_matcher.py).

Planned approach:
    1. Extract raw text from the PDF using pdfplumber, page by page.
    2. Split text into unit/topic chunks (curriculum PDFs are usually
       structured as "Unit 1: ...", "Unit 2: ...", or course-wise tables —
       inspect the actual PDF structure first, this step is dataset-specific).
    3. For each chunk, extract candidate skill phrases using KeyBERT
       (combines sentence-transformer embeddings with keyword scoring).
    4. Match each candidate phrase against the taxonomy using
       backend/matching/skill_matcher.match_skill() — reuse, don't duplicate.
    5. Output a DataFrame: course_name, unit_number, matched skill_id,
       canonical_name, category — mirroring the shape of job_skill_demand.csv
       so the two sides can be joined directly in the gap-analysis step.

Suggested prompt for Cursor once you have a real curriculum PDF in hand:
    "Implement extract_curriculum_skills.py: use pdfplumber to read
    <path_to_pdf>, split the text into unit-level chunks (the PDF uses
    'Unit N:' headers), run KeyBERT on each chunk to get top 5 keyphrases,
    then call match_skill() from backend/matching/skill_matcher.py on each
    keyphrase. Output a CSV with columns: course_name, unit_number,
    raw_phrase, skill_id, canonical_name, category."

Dependencies to add when you build this out: pdfplumber, keybert,
sentence-transformers (already in requirements.txt).
"""

import pandas as pd


def extract_text_from_pdf(pdf_path: str) -> str:
    """TODO: implement with pdfplumber. Return full extracted text."""
    raise NotImplementedError("Build this in Cursor once you have a real syllabus PDF")


def split_into_units(text: str) -> list[dict]:
    """
    TODO: split raw text into chunks by unit/course.
    Return a list of {"course_name": ..., "unit_number": ..., "text": ...}
    Inspect your actual PDF structure first — AICTE PDFs and your college's
    syllabus may be formatted differently.
    """
    raise NotImplementedError


def extract_keyphrases(unit_text: str, top_n: int = 5) -> list[str]:
    """TODO: implement with KeyBERT. Return top_n candidate skill phrases."""
    raise NotImplementedError


def build_curriculum_skill_table(pdf_path: str) -> pd.DataFrame:
    """
    TODO: orchestrate the full pipeline — extract text, split into units,
    extract keyphrases per unit, match against taxonomy, return a DataFrame
    matching the shape of job_skill_demand.csv.
    """
    raise NotImplementedError


if __name__ == "__main__":
    print("This module is a stub. See the module docstring for the Cursor prompt "
          "to use once you have a real curriculum PDF to test against.")
