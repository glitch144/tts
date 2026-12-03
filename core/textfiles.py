"""Extract text from pasted or uploaded documents."""

from __future__ import annotations

from pathlib import Path


class TextFileError(RuntimeError):
    pass


def extract_text(path: str | Path) -> str:
    path = Path(path)
    suffix = path.suffix.lower()
    if suffix in (".txt", ".md", ".markdown", ".csv"):
        return path.read_text(encoding="utf-8-sig", errors="replace")
    if suffix == ".docx":
        return _docx_text(path)
    if suffix == ".doc":
        raise TextFileError("Legacy .doc is not supported. Save as .docx or .txt.")
    if suffix == ".pdf":
        raise TextFileError("PDF is not supported yet. Export the Doc as .docx or .txt.")
    raise TextFileError(f"Unsupported file type: {suffix or '(none)'}")


def _docx_text(path: Path) -> str:
    try:
        from docx import Document
    except Exception as exc:  # pragma: no cover
        raise TextFileError("python-docx is not installed; use .txt instead") from exc

    try:
        doc = Document(str(path))
    except Exception as exc:
        raise TextFileError(f"Could not read .docx: {exc}") from exc

    parts: list[str] = []
    for paragraph in doc.paragraphs:
        text = paragraph.text.strip()
        if text:
            parts.append(text)
    for table in doc.tables:
        for row in table.rows:
            cells = [cell.text.strip() for cell in row.cells if cell.text.strip()]
            if cells:
                parts.append(" | ".join(cells))
    return "\n\n".join(parts)
