"""Character-level cleaning of loaded documents before chunking (stage 2.2, step 1).

Decision record: docs/decisions/2.2-text-normalization.md. The 2.1 PDF parser already
removes running headers and page numbers, re-joins hyphenated words and joins broken
lines, so this module only repairs characters and tidies whitespace.
"""

import hashlib
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass, field

from langchain_core.documents import Document


# Characters that PDF extraction leaves behind, and what each one should become.
# Named escapes (\N{...}) keep the invisible characters readable in the source.
CHARACTER_REPLACEMENTS = {
    "\N{LATIN SMALL LIGATURE FF}": "ff",
    "\N{LATIN SMALL LIGATURE FI}": "fi",
    "\N{LATIN SMALL LIGATURE FL}": "fl",
    "\N{LATIN SMALL LIGATURE FFI}": "ffi",
    "\N{LATIN SMALL LIGATURE FFL}": "ffl",
    "\N{NO-BREAK SPACE}": " ",
    "\N{SOFT HYPHEN}": "",
    "\N{ZERO WIDTH SPACE}": "",
    "\N{BYTE ORDER MARK}": "",
    "\N{LEFT DOUBLE QUOTATION MARK}": '"',
    "\N{RIGHT DOUBLE QUOTATION MARK}": '"',
    "\N{LEFT SINGLE QUOTATION MARK}": "'",
    "\N{RIGHT SINGLE QUOTATION MARK}": "'",
    "\N{MINUS SIGN}": "-",  # the real minus sign breaks C++ code such as "n - 1"
}
# str.maketrans turns the dictionary into a lookup table that .translate() applies in one pass.
CHARACTER_TABLE = str.maketrans(CHARACTER_REPLACEMENTS)

# A cleaned document shorter than this is dropped (e.g. a lone "## Chapter 5" heading).
MIN_DOCUMENT_CHARACTERS = 40

CODE_FENCE = "```"
KEPT_CONTROL_CHARACTERS = {"\n", "\t"}
# One or more spaces or tabs that follow a visible character, i.e. a gap between words.
# The look-behind (?<=\S) leaves leading indentation alone.
GAP_BETWEEN_WORDS = re.compile(r"(?<=\S)[ \t]+")
# A whole line that opens or closes a code fence; the brackets keep it in re.split's output.
FENCE_LINE = re.compile(r"(^[ \t]*```.*$)", re.MULTILINE)
# An HTML image tag, possibly spread over several lines (cp-algorithms pages have 89 of them).
HTML_IMAGE_TAG = re.compile(r"<img\b[^>]*>", re.IGNORECASE)


def unify_line_endings(text: str) -> str:
    """Turn Windows (\\r\\n) and old Mac (\\r) line endings into \\n."""
    text = text.replace("\r\n", "\n")  # must run first, or "\r\n" would become two newlines
    return text.replace("\r", "\n")


def replace_special_characters(text: str) -> str:
    """Replace ligatures, invisible characters, curly quotes and minus signs using the table."""
    return text.translate(CHARACTER_TABLE)


def remove_control_characters(text: str) -> str:
    """Drop control characters (Unicode category Cc), but keep newlines and tabs."""
    kept_characters = []
    for character in text:
        is_control = unicodedata.category(character) == "Cc"
        if is_control and character not in KEPT_CONTROL_CHARACTERS:
            continue
        kept_characters.append(character)
    return "".join(kept_characters)


def is_fence_line(line: str) -> bool:
    """True for a line that opens or closes a Markdown code fence, such as ```cpp."""
    return line.lstrip().startswith(CODE_FENCE)


def remove_image_tags(text: str) -> str:
    """Drop HTML <img> tags outside code fences; figure captions and other text stay.

    A text model cannot see the image, and the NVIDIA embedding API rejects chunks that contain
    these tags ("input rejected by content safety screening").
    """
    # re.split with a capturing group: even positions are text, odd positions are fence lines.
    parts = FENCE_LINE.split(text)
    inside_code_fence = False
    for position, part in enumerate(parts):
        if position % 2 == 1:
            inside_code_fence = not inside_code_fence
        elif not inside_code_fence:
            parts[position] = HTML_IMAGE_TAG.sub("", part)
    return "".join(parts)


def tidy_whitespace(text: str) -> str:
    """Strip trailing spaces everywhere; squash gaps and blank lines outside code fences only."""
    output_lines = []
    inside_code_fence = False
    for line in text.split("\n"):
        line = line.rstrip(" \t")
        if is_fence_line(line):
            inside_code_fence = not inside_code_fence
            output_lines.append(line)
            continue
        if inside_code_fence:
            output_lines.append(line)  # code: keep indentation, inner spaces and blank lines
            continue
        line = GAP_BETWEEN_WORDS.sub(" ", line)
        previous_line_is_blank = len(output_lines) > 0 and output_lines[-1] == ""
        if line == "" and previous_line_is_blank:
            continue  # 3+ newlines in a row become one blank line
        output_lines.append(line)
    return "\n".join(output_lines).strip()


def normalize_text(text: str) -> str:
    """Repair characters and tidy whitespace; the one cleaning function for documents AND queries.

    Steps, in order:
      1. \\r\\n and \\r become \\n.
      2. Ligatures, invisible characters, curly quotes and minus signs are replaced
         (CHARACTER_REPLACEMENTS).
      3. Control characters are removed, except \\n and \\t.
      4. Unicode NFC joins a letter and its combining accent into one character.
         It runs after steps 2 and 3 because removing a character there can bring a
         letter and its accent together; NFC then merges them, so the function is
         idempotent (running it twice gives the same text as running it once).
      5. HTML <img> tags outside code fences are removed (remove_image_tags).
      6. Whitespace: trailing spaces are stripped on every line. Outside ``` code
         fences, gaps of spaces/tabs between words become one space and 3+ newlines
         become one blank line. Inside code fences, indentation, inner spaces and blank
         lines are never touched.

    NFC, not NFKC: NFKC would turn "O(n²)" into "O(n2)". No lowercasing, stopwords,
    stemming or lemmatization: display text and citations stay in the book's own words.

    retrieve_node (stage 4.1) must call this exact function on the search query before
    embedding it. Documents and queries then go through identical cleaning, which avoids
    train/serve skew (a query typed with curly quotes still matches the cleaned index).
    """
    text = unify_line_endings(text)
    text = replace_special_characters(text)
    text = remove_control_characters(text)
    text = unicodedata.normalize("NFC", text)
    text = remove_image_tags(text)
    return tidy_whitespace(text)


@dataclass
class CleaningReport:
    """What clean_documents did: how many documents went in, came out, and why some were dropped."""

    documents_in: int = 0
    documents_out: int = 0
    dropped_too_short: int = 0
    dropped_duplicates: int = 0
    # Unicode character name -> how many times it was replaced, e.g. {"LATIN SMALL LIGATURE FI": 3}
    characters_replaced: Counter = field(default_factory=Counter)

    def summary(self) -> str:
        """One human-readable line, for logs and the index build output."""
        total_replaced = sum(self.characters_replaced.values())
        return (
            f"Cleaned {self.documents_in} documents: kept {self.documents_out}, "
            f"dropped {self.dropped_too_short} too short and {self.dropped_duplicates} duplicates; "
            f"replaced {total_replaced} characters"
        )


def count_special_characters(text: str) -> Counter:
    """Count each character from CHARACTER_REPLACEMENTS in the text, keyed by its Unicode name."""
    counts = Counter()
    for character in text:
        if character in CHARACTER_REPLACEMENTS:
            counts[unicodedata.name(character)] += 1
    return counts


def text_fingerprint(text: str) -> str:
    """SHA-256 of the text, used to spot exact duplicates."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def clean_documents(documents: list[Document]) -> tuple[list[Document], CleaningReport]:
    """Clean every document, drop too-short ones and exact duplicates, and report what happened."""
    report = CleaningReport(documents_in=len(documents))
    cleaned_documents = []
    seen_fingerprints = set()
    for document in documents:
        # Count on the original text, before normalize_text replaces the characters.
        report.characters_replaced.update(count_special_characters(document.page_content))
        cleaned_text = normalize_text(document.page_content)
        if len(cleaned_text) < MIN_DOCUMENT_CHARACTERS:
            report.dropped_too_short += 1
            continue
        fingerprint = text_fingerprint(cleaned_text)
        if fingerprint in seen_fingerprints:
            report.dropped_duplicates += 1  # keep the first copy, drop later ones
            continue
        seen_fingerprints.add(fingerprint)
        # A new Document with a copy of the metadata, so the caller's documents never change.
        cleaned_document = Document(page_content=cleaned_text, metadata=dict(document.metadata))
        cleaned_documents.append(cleaned_document)
    report.documents_out = len(cleaned_documents)
    return cleaned_documents, report
