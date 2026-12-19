import json
from pathlib import Path

from langchain_core.documents import Document

from agentic_rag.ingestion.clean import (
    CHARACTER_REPLACEMENTS,
    MIN_DOCUMENT_CHARACTERS,
    CleaningReport,
    clean_documents,
    normalize_text,
)
from agentic_rag.ingestion.pdf import load_pdf_documents


REPO_ROOT = Path(__file__).resolve().parents[1]
SAMPLE_PDF = REPO_ROOT / "tests" / "data" / "sample.pdf"
SOURCES_PATH = REPO_ROOT / "data" / "sources.json"
LONG_ENOUGH = "A hash table stores items in an array of lists, one list per hash value."


def make_document(text: str, chapter: str = "Hash Tables") -> Document:
    """A small book Document with loader-style metadata."""
    return Document(page_content=text, metadata={"source_id": "ods", "chapter": chapter})


def test_nfc_merges_letter_and_combining_diaeresis():
    decomposed = "nai\N{COMBINING DIAERESIS}ve"

    cleaned = normalize_text(decomposed)

    assert cleaned == "na\N{LATIN SMALL LETTER I WITH DIAERESIS}ve"
    assert len(cleaned) == 5


def test_every_replacement_table_entry_is_applied():
    for special_character, replacement in CHARACTER_REPLACEMENTS.items():
        text = f"left{special_character}right"

        assert normalize_text(text) == f"left{replacement}right", repr(special_character)


def test_superscript_two_and_less_or_equal_are_kept():
    text = "Sorting takes O(n\N{SUPERSCRIPT TWO}) when i \N{LESS-THAN OR EQUAL TO} n."

    assert normalize_text(text) == text


def test_code_fence_keeps_indentation_and_inner_spaces_but_prose_is_collapsed():
    text = "a  b    c\n\n```cpp\nint main() {\n    int  x = 1;   \n}\n```"

    cleaned = normalize_text(text)

    assert cleaned == "a b c\n\n```cpp\nint main() {\n    int  x = 1;\n}\n```"


def test_three_or_more_newlines_become_one_blank_line():
    assert normalize_text("first\n\n\n\n\nsecond") == "first\n\nsecond"


def test_windows_and_old_mac_line_endings_become_newlines():
    assert normalize_text("one\r\ntwo\rthree") == "one\ntwo\nthree"


def test_image_tags_are_removed_outside_code_but_captions_stay():
    text = (
        'The tree looks like this:\n\n<figure><img src="https://example.org/tree.svg"\n'
        'width="500px"/>\n<figcaption>A binary tree</figcaption></figure>\n\n'
        '```cpp\nstd::string html = "<img src=x>";\n```'
    )

    cleaned = normalize_text(text)

    assert "https://example.org" not in cleaned
    assert "<figcaption>A binary tree</figcaption>" in cleaned
    assert '```cpp\nstd::string html = "<img src=x>";\n```' in cleaned


def test_control_characters_are_removed_but_newline_and_tab_are_kept():
    text = "bell\N{ALERT} null\N{NULL} escape\N{ESCAPE}\n\tindented"

    assert normalize_text(text) == "bell null escape\n\tindented"


def test_normalize_text_is_idempotent_on_a_mixed_sample():
    sample = (
        "\N{BYTE ORDER MARK}# Hash Tables\r\n\r\n\r\n"
        "An e\N{LATIN SMALL LIGATURE FFI}cient   \N{LEFT DOUBLE QUOTATION MARK}hash"
        "\N{RIGHT DOUBLE QUOTATION MARK}\N{NO-BREAK SPACE}table, n \N{MINUS SIGN} 1.   \n"
        "nai\N{ZERO WIDTH SPACE}\N{COMBINING DIAERESIS}ve O(n\N{SUPERSCRIPT TWO})\N{ALERT}\n\n\n\n"
        "```cpp\nfor (int i = 0;  i < n; i++) {\n\n\n    sum  += a[i];   \n}\n```\n"
    )

    once = normalize_text(sample)

    assert normalize_text(once) == once


def test_clean_documents_copies_metadata_and_does_not_mutate_inputs():
    original_text = f"{LONG_ENOUGH}   \N{LATIN SMALL LIGATURE FI}rst"
    document = make_document(original_text)
    original_metadata = dict(document.metadata)

    cleaned_documents, _ = clean_documents([document])

    assert cleaned_documents[0].metadata == original_metadata
    assert cleaned_documents[0].metadata is not document.metadata
    assert cleaned_documents[0] is not document
    assert document.page_content == original_text
    assert document.metadata == original_metadata


def test_clean_documents_drops_too_short_documents():
    heading_only = make_document("## Chapter 5")
    assert len("## Chapter 5") < MIN_DOCUMENT_CHARACTERS

    cleaned_documents, report = clean_documents([heading_only, make_document(LONG_ENOUGH)])

    assert [document.page_content for document in cleaned_documents] == [LONG_ENOUGH]
    assert report.dropped_too_short == 1


def test_clean_documents_drops_exact_duplicates_after_cleaning_and_keeps_the_first():
    first = make_document(LONG_ENOUGH, chapter="first copy")
    # Differs only in whitespace, so it is identical once cleaned.
    second = make_document(LONG_ENOUGH.replace(" ", "   ") + "\n\n\n", chapter="second copy")

    cleaned_documents, report = clean_documents([first, second])

    assert len(cleaned_documents) == 1
    assert cleaned_documents[0].metadata["chapter"] == "first copy"
    assert report.dropped_duplicates == 1


def test_clean_documents_report_counts_are_correct():
    ligature_text = (
        f"{LONG_ENOUGH} The \N{LATIN SMALL LIGATURE FI}rst "
        f"e\N{LATIN SMALL LIGATURE FFI}cient \N{LATIN SMALL LIGATURE FI}x."
    )
    quoted_text = f"\N{LEFT DOUBLE QUOTATION MARK}{LONG_ENOUGH}\N{RIGHT DOUBLE QUOTATION MARK}"
    documents = [
        make_document(ligature_text),
        make_document("## Chapter 5"),
        make_document(quoted_text),
        make_document(ligature_text),
    ]

    cleaned_documents, report = clean_documents(documents)

    assert isinstance(report, CleaningReport)
    assert report.documents_in == 4
    assert report.documents_out == 2 == len(cleaned_documents)
    assert report.dropped_too_short == 1
    assert report.dropped_duplicates == 1
    # Counted on every input text before replacement, so the duplicate's ligatures count too.
    assert report.characters_replaced == {
        "LATIN SMALL LIGATURE FI": 4,
        "LATIN SMALL LIGATURE FFI": 2,
        "LEFT DOUBLE QUOTATION MARK": 1,
        "RIGHT DOUBLE QUOTATION MARK": 1,
    }
    assert report.summary() == (
        "Cleaned 4 documents: kept 2, dropped 1 too short and 1 duplicates; replaced 8 characters"
    )


def test_clean_documents_preserves_order():
    texts = [f"{LONG_ENOUGH} Part {number}." for number in range(5)]
    documents = []
    for text in texts:
        documents.append(make_document(text))

    cleaned_documents, _ = clean_documents(documents)

    assert [document.page_content for document in cleaned_documents] == texts


def test_clean_documents_on_real_parser_output_removes_ligatures_and_keeps_structure():
    with open(SOURCES_PATH, encoding="utf-8") as sources_file:
        sources = json.load(sources_file)
    source = next(source for source in sources if source["id"] == "ods")
    source["skip_pages"] = []
    parsed_documents = load_pdf_documents(SAMPLE_PDF, source)

    cleaned_documents, report = clean_documents(parsed_documents)

    assert len(parsed_documents) == 2  # "## Chapter 5" alone, then the Hash Tables chapter
    assert report.dropped_too_short == 1
    assert len(cleaned_documents) == 1
    cleaned_text = cleaned_documents[0].page_content
    for special_character in CHARACTER_REPLACEMENTS:
        assert special_character not in cleaned_text
    assert report.characters_replaced["LATIN SMALL LIGATURE FI"] > 0
    assert "efficient" in cleaned_text
    assert cleaned_text.startswith("# Hash Tables")
    assert "```cpp" in cleaned_text
    assert "\n  if (find(x) != null) return false;" in cleaned_text  # code indentation kept
    assert "\N{LESS-THAN OR EQUAL TO}" in cleaned_text
