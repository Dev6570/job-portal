"""
Helpers that build real PDF and DOCX files in memory for the resume tests.
Not a test module (no test_ functions). PDFs are hand-assembled so the tests
need nothing beyond the runtime dependencies (pypdf, python-docx).
"""
import io
import zipfile


def _pdf_escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def make_pdf(lines: list[str]) -> bytes:
    """A one-page text PDF with each string on its own line."""
    body = "BT /F1 12 Tf 72 720 Td 14 TL " + " ".join("(" + _pdf_escape(l) + ") Tj T*" for l in lines) + " ET"
    objects = [
        "<< /Type /Catalog /Pages 2 0 R >>",
        "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R "
        "/Resources << /Font << /F1 5 0 R >> >> >>",
        "<< /Length " + str(len(body)) + " >>\nstream\n" + body + "\nendstream",
        "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for number, obj in enumerate(objects, start=1):
        offsets.append(len(out))
        out += (str(number) + " 0 obj\n" + obj + "\nendobj\n").encode("latin-1")
    xref_at = len(out)
    out += ("xref\n0 " + str(len(objects) + 1) + "\n0000000000 65535 f \n").encode("latin-1")
    for offset in offsets:
        out += (str(offset).zfill(10) + " 00000 n \n").encode("latin-1")
    out += (
        "trailer\n<< /Size " + str(len(objects) + 1) + " /Root 1 0 R >>\nstartxref\n" + str(xref_at) + "\n%%EOF\n"
    ).encode("latin-1")
    return bytes(out)


def make_blank_pdf() -> bytes:
    """A valid PDF with one page and no text at all (like a scan with no text layer)."""
    from pypdf import PdfWriter

    writer = PdfWriter()
    writer.add_blank_page(width=612, height=792)
    buf = io.BytesIO()
    writer.write(buf)
    return buf.getvalue()


def make_docx(paragraphs: list[str], table_cells: list[str] | None = None) -> bytes:
    import docx

    document = docx.Document()
    for text in paragraphs:
        document.add_paragraph(text)
    if table_cells:
        table = document.add_table(rows=1, cols=len(table_cells))
        for cell, text in zip(table.rows[0].cells, table_cells):
            cell.text = text
    buf = io.BytesIO()
    document.save(buf)
    return buf.getvalue()


def make_zip_bomb_docx(xml_megabytes: int) -> bytes:
    """A zip that LOOKS like a docx but whose document.xml expands to
    `xml_megabytes` MB of zeros. Deflate shrinks it to a few KB."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", "<Types/>")
        zf.writestr("word/document.xml", b"\0" * (xml_megabytes * 1024 * 1024))
    return buf.getvalue()


def make_plain_zip() -> bytes:
    """A real zip that is not a Word document."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("notes.txt", "hello")
    return buf.getvalue()
