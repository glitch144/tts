"""Text cleaning and chunking for long-form TTS.

Chunks are sized for zero-shot models (XTTS/F5) which degrade on very long
inputs. Paragraph boundaries are tracked so the assembler can insert pauses.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, asdict

# Abbreviations whose trailing period must not end a sentence.
_ABBREV = (
    "mr|mrs|ms|dr|prof|sr|jr|st|vs|e\\.g|i\\.e|etc|fig|figs|eq|eqs|no|vol|vols|"
    "pp|approx|dept|est|inc|ltd|co|corp|al|cf|ca|resp|ref|refs|min|max|avg"
)
_ABBREV_RE = re.compile(rf"\b({_ABBREV})\.", re.IGNORECASE)


@dataclass
class Chunk:
    index: int
    text: str
    paragraph: int
    pause_after: float = 0.0

    def to_dict(self) -> dict:
        return asdict(self)


def normalize_text(text: str) -> str:
    text = (text or "").replace("\r\n", "\n").replace("\r", "\n")
    text = text.replace("\u00a0", " ").replace("\u2028", "\n").replace("\u2029", "\n")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"[ \t]+\n", "\n", text)
    text = re.sub(r"\n[ \t]+", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _protect_sentence_periods(text: str) -> str:
    token = "\u0000DOT\u0000"
    text = _ABBREV_RE.sub(lambda m: m.group(1) + token, text)
    # Decimal points and section numbers: 3.5, 2.4.1
    text = re.sub(r"(?<=\d)\.(?=\d)", token, text)
    # Initials: J. Smith
    text = re.sub(r"(?<![A-Z.])\b([A-Z])\.(?=\s+[A-Z])", rf"\1{token}", text)
    return text


def split_sentences(paragraph: str) -> list[str]:
    paragraph = paragraph.strip()
    if not paragraph:
        return []
    protected = _protect_sentence_periods(paragraph)
    parts = re.split(r"(?<=[.!?])\s+(?=[\"'“”‘’(\[]?[A-Z0-9])", protected)
    out = []
    for part in parts:
        part = part.replace("\u0000DOT\u0000", ".").strip()
        if part:
            out.append(part)
    return out or [paragraph]


def _split_long(sentence: str, max_chars: int) -> list[str]:
    """Split an over-long sentence at punctuation, then at spaces."""
    sentence = sentence.strip()
    if len(sentence) <= max_chars:
        return [sentence]

    pieces: list[str] = []
    rest = sentence
    while len(rest) > max_chars:
        window = rest[: max_chars + 1]
        cut = max(
            window.rfind("; "),
            window.rfind(": "),
            window.rfind(", "),
            window.rfind(" - "),
            window.rfind(" "),
        )
        if cut < max_chars // 2:
            cut = max_chars
        piece = rest[:cut].strip()
        if piece:
            pieces.append(piece)
        rest = rest[cut:].strip()
    if rest:
        pieces.append(rest)
    return pieces


def chunk_text(
    text: str,
    max_chars: int = 320,
    min_chars: int = 60,
    paragraph_pause: float = 0.35,
) -> list[Chunk]:
    """Return sentence-ish chunks, preserving paragraph pauses.

    Short sentences are merged up to ``max_chars``. A paragraph's final chunk
    carries ``pause_after`` so the assembler can insert silence.
    """
    text = normalize_text(text)
    if not text:
        return []

    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    chunks: list[Chunk] = []
    index = 0

    for p_index, paragraph in enumerate(paragraphs):
        buffers: list[str] = []
        buffer = ""

        def flush() -> None:
            nonlocal index, buffer
            if not buffer.strip():
                buffer = ""
                return
            chunks.append(
                Chunk(
                    index=index,
                    text=buffer.strip(),
                    paragraph=p_index,
                    pause_after=0.0,
                )
            )
            index += 1
            buffer = ""

        for sentence in split_sentences(paragraph):
            for piece in _split_long(sentence, max_chars):
                if not buffer:
                    buffer = piece
                elif len(buffer) + 1 + len(piece) <= max_chars:
                    buffer = f"{buffer} {piece}"
                else:
                    flush()
                    buffer = piece
        flush()

        # Mark the last chunk of this paragraph; merge a tiny tail backwards.
        if chunks and chunks[-1].paragraph == p_index:
            if (
                len(chunks) >= 2
                and len(chunks[-1].text) < min_chars
                and chunks[-2].paragraph == p_index
                and len(chunks[-2].text) + 1 + len(chunks[-1].text) <= max_chars * 1.4
            ):
                tail = chunks.pop()
                chunks[-1].text = f"{chunks[-1].text} {tail.text}".strip()
                index -= 1
            if p_index < len(paragraphs) - 1:
                chunks[-1].pause_after = paragraph_pause

    return chunks
