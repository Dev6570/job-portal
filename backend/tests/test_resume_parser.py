"""Pure tests for the resume taxonomy, skill detection, scoring and file reading.
No database. The PDF/DOCX files are real files built in memory (resume_fixtures.py)."""
import io
import time

import pytest

from app.resume.parser import (
    MAX_BYTES,
    MAX_PDF_PAGES,
    TooLarge,
    Unreadable,
    UnsupportedType,
    extract_skills,
    extract_text,
    match_score,
    sniff_kind,
)
from app.resume.taxonomy import SKILLS, all_skill_names, canonical_skill, text_aliases
from tests.resume_fixtures import (
    make_blank_pdf,
    make_docx,
    make_pdf,
    make_plain_zip,
    make_zip_bomb_docx,
)


# ---------- taxonomy ----------

def test_canonical_skill_resolves_names_aliases_case_and_spaces():
    assert canonical_skill("python") == "Python"
    assert canonical_skill("  POSTGRES ") == "PostgreSQL"
    assert canonical_skill("k8s") == "Kubernetes"
    assert canonical_skill("node   js") == "Node.js"
    assert canonical_skill("Haskell") is None
    assert canonical_skill("") is None


def test_ambiguous_names_still_resolve_for_the_picker():
    assert canonical_skill("Go") == "Go"
    assert canonical_skill("r") == "R"
    assert canonical_skill("C") == "C"


def test_skill_list_is_sorted_and_unique():
    names = all_skill_names()
    assert names == sorted(names, key=str.casefold)
    assert len(names) == len(set(names)) == len(SKILLS)
    assert "Python" in names and "Go" in names


def test_ambiguous_names_are_not_searched_as_plain_words():
    assert "go" not in text_aliases("Go")
    assert "golang" in text_aliases("Go")
    assert "c" not in text_aliases("C") and "r" not in text_aliases("R")


# ---------- skill detection ----------

def test_finds_skills_regardless_of_case_and_punctuation():
    text = "SKILLS: python, JAVA; sql/postgresql\nDocker."
    assert extract_skills(text) == ["Docker", "Java", "PostgreSQL", "Python", "SQL"]


def test_java_is_not_found_inside_javascript_and_sql_not_inside_mysql():
    assert extract_skills("I know JavaScript") == ["JavaScript"]
    assert extract_skills("I use MySQL daily") == ["MySQL"]


def test_cpp_and_csharp_are_whole_tokens():
    assert extract_skills("Languages: C++, C#, Java") == ["C#", "C++", "Java"]
    assert "C" not in extract_skills("Languages: C++ and C#")


def test_single_letter_and_common_word_names_need_explicit_wording():
    assert extract_skills("I wrote some C code, will go to the market, R is a letter") == []
    assert extract_skills("C programming, R programming and golang") == ["C", "Go", "R"]


def test_plain_go_in_a_skills_list_is_a_known_limitation():
    # "Go" alone is not detected, because "go" is an ordinary English word.
    # Only "golang" counts. If detection is ever made smarter, change this test on purpose.
    assert extract_skills("Skills: Python, Go") == ["Python"]
    assert extract_skills("Skills: Python, Golang") == ["Go", "Python"]


def test_everyday_english_words_do_not_trigger_skills():
    assert extract_skills("go to the rest of the team, express interest, excel in your role, spring season") == []


def test_dotted_names_and_aliases():
    text = "Built with Node.js, React.js and .NET; deployed on k8s with CI/CD; golang services"
    assert extract_skills(text) == [".NET", "CI/CD", "Go", "Kubernetes", "Node.js", "React"]


def test_js_alias_does_not_fire_inside_dotted_framework_names():
    # Regression: "js" used to match inside "Node.js" / "React.js" and add JavaScript.
    assert extract_skills("Node.js") == ["Node.js"]
    assert extract_skills("React.js and Vue.js and Express.js") == ["Express.js", "React", "Vue.js"]
    assert extract_skills("I know JS and TS.") == ["JavaScript", "TypeScript"]
    assert extract_skills("Wrote Java.") == ["Java"]  # a full stop after a name is fine


def test_unicode_hyphens_and_line_breaks_are_tolerated():
    assert extract_skills("scikit\u2011learn and\nmachine\nlearning") == ["Machine Learning", "scikit-learn"]


def test_result_is_deduplicated_and_sorted():
    assert extract_skills("python Python PYTHON java python3") == ["Java", "Python"]


def test_empty_text_has_no_skills():
    assert extract_skills("") == []
    assert extract_skills("   \n  ") == []


def test_detection_stays_fast_on_huge_or_hostile_text():
    # Detection is linear in the (capped) text length: about 0.15s per input here
    # and roughly 1s per input on a slow Windows laptop. The bound is generous on
    # purpose: it exists to catch catastrophic regex backtracking, which would
    # take minutes, not to measure speed.
    started = time.monotonic()
    extract_skills("a" * 500_000)
    extract_skills(("c+ " * 100_000) + "python")
    extract_skills(("java " * 60_000))
    assert time.monotonic() - started < 10


# ---------- scoring ----------

def test_match_score_is_percent_of_required_skills_covered():
    assert match_score(["Python", "SQL"], ["Python", "SQL", "Go", "Docker"]) == 50
    assert match_score(["Python"], ["Python"]) == 100
    assert match_score(["Docker"], ["Python"]) == 0


def test_match_score_rounds_half_up():
    assert match_score(["Python"], ["Python", "Java", "SQL"]) == 33
    assert match_score(["Python", "Java"], ["Python", "Java", "SQL"]) == 67
    assert match_score(["Python"], ["Python"] + ["S" + str(i) for i in range(7)]) == 13  # 12.5 -> 13


def test_match_score_is_none_when_nothing_to_compare():
    assert match_score(None, ["Python"]) is None  # no resume uploaded
    assert match_score(["Python"], []) is None  # drive lists no skills
    assert match_score(["Python"], None) is None
    assert match_score(None, None) is None


def test_parsed_resume_with_no_skills_scores_zero_not_none():
    assert match_score([], ["Python"]) == 0


def test_match_score_ignores_case_aliases_and_duplicates():
    assert match_score(["PostgreSQL"], ["postgres"]) == 100
    assert match_score(["Python"], ["python", "Python", " PYTHON "]) == 100
    assert match_score(["Python"], ["python", "Python", "Java"]) == 50  # duplicates count once


def test_match_score_never_leaves_zero_to_one_hundred():
    for have in ([], ["A"], ["A", "B", "C"]):
        for need in (["A"], ["A", "B"], ["A", "B", "C", "D", "E", "F", "G"]):
            assert 0 <= match_score(have, need) <= 100


# ---------- file type sniffing ----------

def test_sniff_recognises_real_pdf_and_docx():
    assert sniff_kind(make_pdf(["hi"])) == "pdf"
    assert sniff_kind(make_docx(["hi"])) == "docx"


def test_sniff_rejects_everything_else():
    assert sniff_kind(b"") is None
    assert sniff_kind(b"just some text") is None
    assert sniff_kind(b"MZ\x90\x00 an exe") is None
    assert sniff_kind(make_plain_zip()) is None  # a zip that is not a Word file
    assert sniff_kind(make_docx(["hi"])[:200]) is None  # truncated zip


# ---------- reading real files ----------

def test_reads_a_text_pdf():
    kind, text = extract_text(make_pdf(["Skills: Python, Java", "PostgreSQL"]))
    assert kind == "pdf"
    assert extract_skills(text) == ["Java", "PostgreSQL", "Python"]


def test_pdf_text_with_brackets_and_backslashes_survives():
    kind, text = extract_text(make_pdf(["Docker (advanced) \\ Kubernetes"]))
    assert extract_skills(text) == ["Docker", "Kubernetes"]


def test_reads_a_docx_including_table_cells():
    kind, text = extract_text(make_docx(["Skills: Docker"], table_cells=["Node.js", "React"]))
    assert kind == "docx"
    assert extract_skills(text) == ["Docker", "Node.js", "React"]


def test_only_the_first_pdf_pages_are_read():
    from pypdf import PdfReader, PdfWriter

    writer = PdfWriter()
    for i in range(MAX_PDF_PAGES + 1):  # page numbers 1..16
        line = "Docker" if i == MAX_PDF_PAGES - 1 else ("Kubernetes" if i == MAX_PDF_PAGES else "filler")
        writer.add_page(PdfReader(io.BytesIO(make_pdf([line]))).pages[0])
    buf = io.BytesIO()
    writer.write(buf)
    _, text = extract_text(buf.getvalue())
    skills = extract_skills(text)
    assert "Docker" in skills  # last page inside the cap
    assert "Kubernetes" not in skills  # first page outside the cap


def test_scanned_or_blank_pdf_is_refused_with_a_helpful_message():
    with pytest.raises(Unreadable) as err:
        extract_text(make_blank_pdf())
    assert "No readable text" in err.value.message


def test_docx_with_no_text_is_refused():
    with pytest.raises(Unreadable):
        extract_text(make_docx([""]))


def test_empty_upload_is_refused():
    with pytest.raises(Unreadable):
        extract_text(b"")


def test_oversized_upload_is_refused():
    with pytest.raises(TooLarge):
        extract_text(b"%PDF-" + b"0" * MAX_BYTES)
    # exactly at the limit is not "too large" (it fails later as unreadable, not TooLarge)
    with pytest.raises(Unreadable):
        extract_text(b"%PDF-" + b"0" * (MAX_BYTES - 5))


@pytest.mark.parametrize(
    "data",
    [
        b"plain text pretending to be a resume",
        b"\x89PNG\r\n\x1a\n" + b"0" * 50,
        make_plain_zip(),
        make_docx(["hi"])[:200],
    ],
)
def test_other_file_types_are_refused(data):
    with pytest.raises(UnsupportedType):
        extract_text(data)


def test_pdf_header_with_garbage_inside_is_unreadable_not_a_crash():
    with pytest.raises(Unreadable):
        extract_text(b"%PDF-1.4\nthis is not really a pdf at all\n%%EOF")
    with pytest.raises(Unreadable):
        extract_text(make_pdf(["Python"])[:80])  # truncated


def test_zip_bomb_docx_is_refused_without_being_parsed():
    started = time.monotonic()
    with pytest.raises(Unreadable):
        extract_text(make_zip_bomb_docx(xml_megabytes=25))
    assert time.monotonic() - started < 5


def test_password_protected_pdf_is_refused():
    from pypdf import PdfReader, PdfWriter

    writer = PdfWriter()
    writer.append(PdfReader(io.BytesIO(make_pdf(["Skills: Python"]))))
    writer.encrypt("secret", algorithm="RC4-128")
    buf = io.BytesIO()
    writer.write(buf)
    with pytest.raises(Unreadable):
        extract_text(buf.getvalue())


def test_error_messages_are_plain_text_for_the_student():
    with pytest.raises(UnsupportedType) as err:
        extract_text(b"hello")
    assert "PDF" in err.value.message and "Traceback" not in err.value.message
