"""Read the text of a CV sent as a PDF, Word file or plain text.

The file is never kept: only its text is read, once, to build the profile. Files are judged by their
first bytes, not their name, and are limited in size, pages and unpacked size.
"""
from __future__ import annotations

import io
import re
import zipfile

MAX_BYTES = 10 * 1024 * 1024
MAX_PAGES = 15
MAX_CHARS = 12000
MAX_UNPACKED = 40 * 1024 * 1024


class CVError(Exception):
    """A problem the person can fix. The message is safe to show them."""


def _tidy(text: str) -> str:
    text = text.replace("\x00", "")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n\s*\n\s*\n+", "\n\n", text)
    return text.strip()[:MAX_CHARS]


def _pdf(data: bytes) -> str:
    from pypdf import PdfReader
    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted and not reader.decrypt(""):
            raise CVError("That PDF is password protected. Please send an unlocked copy.")
        parts = [(page.extract_text() or "") for page in reader.pages[:MAX_PAGES]]
    except CVError:
        raise
    except Exception:
        raise CVError("I couldn't read that PDF. Try saving it again, or paste the text of your CV here.")
    return "\n\n".join(parts)


def _docx(data: bytes) -> str:
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            if sum(i.file_size for i in z.infolist()) > MAX_UNPACKED or "word/document.xml" not in z.namelist():
                raise CVError("I couldn't read that Word file. Try saving it as a PDF, or paste the text here.")
        from docx import Document
        doc = Document(io.BytesIO(data))
        lines = [p.text for p in doc.paragraphs]
        for table in doc.tables:
            for row in table.rows:
                lines.append(" | ".join(dict.fromkeys(c.text.strip() for c in row.cells if c.text.strip())))
    except CVError:
        raise
    except Exception:
        raise CVError("I couldn't read that Word file. Try saving it as a PDF, or paste the text here.")
    return "\n".join(lines)


def read_cv(filename: str, data: bytes) -> str:
    """The CV's text. Raises CVError with a friendly message when it can't be used."""
    if not data:
        raise CVError("That file is empty.")
    if len(data) > MAX_BYTES:
        raise CVError("That file is too big (over 10 MB). Send a smaller PDF or paste the text here.")
    if data.startswith(b"%PDF"):
        text = _pdf(data)
    elif data.startswith(b"PK"):
        text = _docx(data)
    elif (filename or "").lower().endswith((".txt", ".md")):
        text = data.decode("utf-8", errors="ignore")
    else:
        raise CVError("I can read PDF and Word (.docx) files. Older .doc files and images aren't supported yet: "
                      "save it as a PDF, or paste the text here.")
    text = _tidy(text)
    if len(text) < 50:
        raise CVError("I couldn't find readable text in that file. If it's a scan or photo, paste the text of your CV here.")
    return text
