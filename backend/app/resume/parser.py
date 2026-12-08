"""
Resume parsing (Member D): text extraction, skill detection, match scoring.

No database and no FastAPI in here. The router passes in raw upload bytes and
gets back plain Python values or one of the ResumeError subclasses, which it
maps to HTTP status codes.

SECURITY: the upload is untrusted binary input. The checks here are:
  * the file type comes from the file's own first bytes, never from the
    filename or the Content-Type header (both are attacker-controlled);
  * a size cap (checked by the router while reading, and again here);
  * DOCX is a zip file, so the zip directory is inspected BEFORE parsing, to
    refuse a "decompression bomb" (a tiny file that expands to gigabytes);
  * PDFs are read for at most MAX_PDF_PAGES pages, encrypted PDFs are refused,
    and the extracted text is capped at MAX_TEXT_CHARS;
  * any parser failure becomes a plain "could not read" error, never a 500.
The upload is never written to disk and never stored: only the detected skill
names are kept.
"""
import io
import re
import zipfile

from app.resume.taxonomy import SKILLS, canonical_skill, text_aliases

MAX_BYTES = 5 * 1024 * 1024
MAX_PDF_PAGES = 15
MAX_TEXT_CHARS = 200_000
# DOCX zip limits (declared, uncompressed sizes from the zip directory).
MAX_ZIP_ENTRIES = 2000
MAX_DOCX_TOTAL_BYTES = 50 * 1024 * 1024
MAX_DOCX_XML_BYTES = 20 * 1024 * 1024


class ResumeError(Exception):
    """Base class; `message` is safe to show to the student."""

    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


class UnsupportedType(ResumeError):
    pass


class TooLarge(ResumeError):
    pass


class Unreadable(ResumeError):
    pass


# ---------------------------------------------------------------- file type

def sniff_kind(data: bytes) -> str | None:
    """"pdf", "docx", or None, decided from the bytes alone."""
    if data.startswith(b"%PDF-"):
        return "pdf"
    if data.startswith(b"PK\x03\x04"):
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as zf:
                names = set(zf.namelist())
        except (zipfile.BadZipFile, ValueError, OSError):
            return None
        if "word/document.xml" in names and "[Content_Types].xml" in names:
            return "docx"
    return None


def _check_docx_zip(data: bytes) -> None:
    """Refuse zip bombs before python-docx touches the file."""
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            infos = zf.infolist()
            if len(infos) > MAX_ZIP_ENTRIES:
                raise Unreadable("This Word file has too many parts to read safely")
            total = sum(i.file_size for i in infos)
            if total > MAX_DOCX_TOTAL_BYTES:
                raise Unreadable("This Word file is too large once unpacked")
            for info in infos:
                if info.filename.endswith(".xml") and info.file_size > MAX_DOCX_XML_BYTES:
                    raise Unreadable("This Word file is too large once unpacked")
    except zipfile.BadZipFile:
        raise Unreadable("Could not read this Word file")


# ---------------------------------------------------------------- extraction

def _pdf_text(data: bytes) -> str:
    from pypdf import PdfReader

    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            # An owner-password-only PDF opens with an empty user password.
            if reader.decrypt("") == 0:
                raise Unreadable("This PDF is password-protected. Remove the password and upload it again")
        parts = []
        for i in range(min(len(reader.pages), MAX_PDF_PAGES)):
            parts.append(reader.pages[i].extract_text() or "")
            if sum(len(p) for p in parts) > MAX_TEXT_CHARS:
                break
        return "\n".join(parts)
    except ResumeError:
        raise
    except Exception:  # corrupt/hostile PDFs raise many different errors
        raise Unreadable("Could not read this PDF. Try exporting it again from your editor")


def _docx_text(data: bytes) -> str:
    _check_docx_zip(data)
    import docx

    try:
        document = docx.Document(io.BytesIO(data))
        parts = [p.text for p in document.paragraphs]
        # Many resume templates are laid out as tables.
        for table in document.tables:
            for row in table.rows:
                for cell in row.cells:
                    parts.append(cell.text)
        return "\n".join(parts)
    except Exception:
        raise Unreadable("Could not read this Word file. Try saving it as .docx again")


def extract_text(data: bytes) -> tuple[str, str]:
    """Return (kind, text) for an uploaded resume, or raise a ResumeError."""
    if len(data) == 0:
        raise Unreadable("The file is empty")
    if len(data) > MAX_BYTES:
        raise TooLarge("The file is larger than " + str(MAX_BYTES // (1024 * 1024)) + " MB")
    kind = sniff_kind(data)
    if kind is None:
        raise UnsupportedType("Upload a PDF or a .docx Word file")
    text = _pdf_text(data) if kind == "pdf" else _docx_text(data)
    text = text[:MAX_TEXT_CHARS]
    if not text.strip():
        raise Unreadable(
            "No readable text found. Scanned or image-only resumes are not supported; "
            "export a text-based PDF or use a .docx file"
        )
    return kind, text


# ---------------------------------------------------------------- skills

_DASHES = dict.fromkeys(map(ord, "\u2010\u2011\u2012\u2013\u2014\u2212"), "-")


def normalise_text(text: str) -> str:
    """Casefold, unify dash characters, collapse all whitespace to single spaces."""
    return " ".join(text.translate(_DASHES).split()).casefold()


def _compile(canonical: str) -> re.Pattern:
    alternatives = "|".join(re.escape(a) for a in text_aliases(canonical))
    # Whole-token match: the name must not be glued to other letters/digits or
    # to "+" / "#" ("java" must not match inside "javascript", "c" not "c++").
    # A "." directly BEFORE the name also blocks the match, so the "js" alias
    # cannot fire inside "Node.js" or "React.js". A "." after is fine (end of sentence).
    return re.compile(r"(?<![a-z0-9+#.])(?:" + alternatives + r")(?![a-z0-9+#])")


_PATTERNS = {name: _compile(name) for name in SKILLS}


def extract_skills(text: str) -> list[str]:
    """Canonical names of every taxonomy skill mentioned in `text`, sorted."""
    haystack = normalise_text(text[:MAX_TEXT_CHARS])
    found = [name for name, pattern in _PATTERNS.items() if pattern.search(haystack)]
    return sorted(found, key=str.casefold)


# ---------------------------------------------------------------- scoring

def _norm_skill(name: str) -> str:
    return (canonical_skill(name) or " ".join(str(name).split())).casefold()


def match_score(student_skills: list[str] | None, required_skills: list[str] | None) -> int | None:
    """
    Percentage (0-100, rounded half up) of the drive's required skills that the
    student's resume covers.

    None means "no score": the drive lists no required skills, or the student
    has not uploaded a resume. A student whose resume was parsed but contained
    none of the skills scores 0, which is a real result, not "unknown".
    """
    if student_skills is None:
        return None
    required = {_norm_skill(s) for s in (required_skills or []) if str(s).strip()}
    if not required:
        return None
    have = {_norm_skill(s) for s in student_skills}
    matched = len(required & have)
    return (matched * 100 * 2 + len(required)) // (len(required) * 2)
