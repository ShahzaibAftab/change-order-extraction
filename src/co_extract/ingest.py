"""Turn an input file (PDF or text) into clean document text."""

from __future__ import annotations

import io
import logging
import sys
from dataclasses import dataclass, field
from pathlib import Path

from .normalize import clean_text

log = logging.getLogger(__name__)
# pypdf logs recoverable parse problems as warnings; we report outcomes ourselves.
logging.getLogger("pypdf").setLevel(logging.ERROR)

# Below this many non-whitespace characters per page we assume the PDF is a
# scan with no text layer (OCR is out of scope; see README).
MIN_CHARS_PER_PAGE = 40


class IngestError(Exception):
    """The input does not exist (a usage error). Unreadable files are not
    errors: they become an empty Document with a warning, so the pipeline
    still emits one schema-valid object (all null, needs_review) per input."""


@dataclass
class Document:
    text: str
    source: str
    kind: str  # "pdf" | "text"
    pages: int = 1
    warnings: list[str] = field(default_factory=list)

    @property
    def has_text(self) -> bool:
        return len("".join(self.text.split())) >= MIN_CHARS_PER_PAGE // 2


def load(path: str) -> Document:
    """Load ``path``; ``-`` reads pasted text from stdin."""
    if path == "-":
        return from_text(sys.stdin.read(), source="<stdin>")
    p = Path(path)
    if not p.is_file():
        raise IngestError(f"file not found: {path}")
    data = p.read_bytes()
    if data[:5] == b"%PDF-" or p.suffix.lower() == ".pdf":
        return from_pdf_bytes(data, source=str(p))
    if b"\x00" in data[:4096]:
        return Document(text="", source=str(p), kind="unknown",
                        warnings=["file is neither a PDF nor a text document; nothing could be extracted"])
    return from_text(data.decode("utf-8", errors="replace"), source=str(p))


def from_text(text: str, source: str = "<text>") -> Document:
    return Document(text=clean_text(text), source=source, kind="text")


def from_pdf_bytes(data: bytes, source: str = "<pdf>") -> Document:
    from pypdf import PdfReader

    def unreadable(why: str) -> Document:
        return Document(text="", source=source, kind="pdf", pages=0,
                        warnings=[f"PDF could not be read ({why}); nothing could be extracted"])

    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            try:
                if not reader.decrypt(""):
                    return unreadable("password-protected")
            except Exception:
                return unreadable("encrypted")
        pages_text = []
        for page in reader.pages:
            try:
                # Layout mode keeps "Label:   value" columns on one line,
                # which matters for forms.
                txt = page.extract_text(extraction_mode="layout") or ""
            except Exception:  # some PDFs break the layout extractor
                txt = page.extract_text() or ""
            pages_text.append(txt)
    except Exception as exc:  # pypdf raises a variety of errors on damaged files
        return unreadable(f"damaged or not a PDF: {exc}")

    doc = Document(
        text=clean_text("\n\n".join(pages_text)),
        source=source,
        kind="pdf",
        pages=len(pages_text),
    )
    thin = [i + 1 for i, t in enumerate(pages_text) if len("".join(t.split())) < MIN_CHARS_PER_PAGE]
    if thin and len(thin) == len(pages_text):
        doc.warnings.append(
            "PDF has no usable text layer (likely a scanned image); OCR is not supported, "
            "so nothing could be extracted"
        )
    elif thin:
        doc.warnings.append(f"PDF pages {thin} have no text layer and were skipped")
    return doc
