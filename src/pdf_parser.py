"""Page-by-page PDF and plain-text contract parser using PyMuPDF."""

from __future__ import annotations

import re
from pathlib import Path

try:
    import pymupdf as fitz
except ImportError:  # pragma: no cover
    import fitz  # type: ignore[no-redef]


class ContractParseError(Exception):
    """Raised when a contract PDF or text file cannot be parsed safely."""


_PAGE_MARKER_RE = re.compile(r"(?im)^\s*---\s*PAGE\s+(\d+)\s*---\s*$")


def parse_pdf_bytes(file_bytes: bytes) -> list[tuple[int, str]]:
    """Extract 1-indexed (page_number, text) pairs from raw PDF bytes."""
    if not file_bytes:
        raise ContractParseError("The uploaded PDF file is empty.")

    doc = None
    try:
        doc = fitz.open(stream=file_bytes, filetype="pdf")
    except Exception as exc:
        raise ContractParseError(f"Unable to open PDF document: {exc}") from exc

    try:
        if getattr(doc, "is_encrypted", False):
            # Try empty password for owner-locked PDFs before failing
            if hasattr(doc, "authenticate") and doc.authenticate("") == 0:
                raise ContractParseError(
                    "The PDF document is password-protected or encrypted."
                )

        page_count = len(doc)
        if page_count == 0:
            raise ContractParseError("The PDF document contains zero pages.")

        pages: list[tuple[int, str]] = []
        for idx in range(page_count):
            page = doc[idx]
            text = (page.get_text("text") or "").strip()
            pages.append((idx + 1, text))

        if not any(text for _, text in pages):
            raise ContractParseError(
                "No extractable text was found in the PDF (it may be a scanned image)."
            )

        return pages
    except ContractParseError:
        raise
    except Exception as exc:
        raise ContractParseError(f"Failed while reading PDF pages: {exc}") from exc
    finally:
        if doc is not None:
            doc.close()


def parse_text_content(raw_text: str) -> list[tuple[int, str]]:
    """Parse plain-text contract content, splitting by '--- PAGE X ---' markers if present."""
    stripped = (raw_text or "").strip()
    if not stripped:
        raise ContractParseError("The contract text file is empty.")

    matches = list(_PAGE_MARKER_RE.finditer(stripped))
    if not matches:
        return [(1, stripped)]

    pages: list[tuple[int, str]] = []
    for idx, match in enumerate(matches):
        page_num = int(match.group(1))
        content_start = match.end()
        content_end = matches[idx + 1].start() if idx + 1 < len(matches) else len(stripped)
        page_body = stripped[content_start:content_end].strip()
        pages.append((page_num, page_body))

    if not any(text for _, text in pages):
        raise ContractParseError("No non-empty pages found in the text contract.")

    return pages


def parse_file(file_path: str | Path) -> list[tuple[int, str]]:
    """Parse a .pdf or .txt contract file from disk into 1-indexed (page_number, text) pairs."""
    path = Path(file_path)
    if not path.exists() or not path.is_file():
        raise ContractParseError(f"Contract file not found: {path}")

    suffix = path.suffix.lower()
    if suffix == ".pdf":
        return parse_pdf_bytes(path.read_bytes())
    if suffix == ".txt":
        try:
            raw_text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError as exc:
            raise ContractParseError(f"Unable to decode text file as UTF-8: {exc}") from exc
        return parse_text_content(raw_text)

    raise ContractParseError(
        f"Unsupported file type '{path.suffix}'. Only .pdf and .txt files are supported."
    )


def format_pages_with_markers(pages: list[tuple[int, str]]) -> str:
    """Format (page_number, text) pairs with explicit [PAGE N] markers for LLM citations."""
    return "\n\n".join(
        f"[PAGE {page_num}]\n{page_text.strip()}" for page_num, page_text in pages
    )
