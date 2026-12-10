"""The AWS assist tutor's corpus (docs/aws-assist-tutor.md): curated SAA-C03 notes and the repository's own docs, split
into chunks at `## ` headings and searched with BM25. Small enough to keep in memory; loaded once at start.
"""
from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

TOKEN_RE = re.compile(r"[a-z0-9]+")
K1 = 1.2
B = 0.75
# What the corpus reads, relative to its root (the repository, or /app/corpus in the image).
GLOBS = ("aws-assist-ui/notes/*.md", "docs/*.md")
FILES = ("README.md", "aws-assist-ui/README.md", "pod-inspector/README.md")
_HEADING_RE = re.compile(r"^## (.+)$", re.M)


@dataclass(frozen=True)
class Chunk:
    chunk_id: str
    source: str
    text: str


def _slug(heading: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", heading.lower()).strip("-")


def _tokens(text: str) -> list[str]:
    return TOKEN_RE.findall(text.lower())


def _paths(root: Path) -> list[Path]:
    paths = {path for pattern in GLOBS for path in root.glob(pattern) if path.is_file()}
    paths |= {root / name for name in FILES if (root / name).is_file()}
    return sorted(paths, key=lambda path: path.relative_to(root).as_posix())


def load(root: Path) -> list[Chunk]:
    """Every `## ` section of the corpus files under root, in path order; missing files are skipped."""
    chunks = []
    for path in _paths(root):
        source = path.relative_to(root).as_posix()
        text = path.read_text(encoding="utf-8")
        starts = [match.start() for match in _HEADING_RE.finditer(text)]
        for start, end in zip(starts, starts[1:] + [len(text)]):
            section = text[start:end].strip()
            heading = section.splitlines()[0][3:].strip()
            chunks.append(Chunk(chunk_id=f"{source}#{_slug(heading)}", source=source, text=section))
    return chunks


def search(chunks: list[Chunk], q: str, k: int = 6) -> list[dict]:
    """The best k chunks for q by BM25, best first; chunks that share no term with q are left out."""
    terms = set(_tokens(q))
    if not terms or not chunks or k <= 0:
        return []
    docs = [Counter(_tokens(chunk.text)) for chunk in chunks]
    lengths = [sum(doc.values()) for doc in docs]
    average = sum(lengths) / len(lengths) or 1.0
    n = len(chunks)
    scored = []
    for chunk, doc, length in zip(chunks, docs, lengths):
        score = 0.0
        for term in terms:
            tf = doc.get(term, 0)
            if not tf:
                continue
            df = sum(1 for other in docs if term in other)
            idf = math.log(1 + (n - df + 0.5) / (df + 0.5))
            score += idf * tf * (K1 + 1) / (tf + K1 * (1 - B + B * length / average))
        if score > 0:
            scored.append((score, chunk))
    scored.sort(key=lambda item: (-item[0], item[1].chunk_id))
    return [{"chunk_id": c.chunk_id, "source": c.source, "text": c.text, "score": round(s, 6)} for s, c in scored[:k]]
