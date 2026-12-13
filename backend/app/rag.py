"""Document ingestion and retrieval.

Retrieval uses BM25 over text chunks. It needs no embedding model or vector DB, so it runs on a
512 MB free-tier instance, and it works well for the small, keyword-rich knowledge bases this
app targets (guest guides, house rules, FAQs).
"""
import io
import math
import re
import threading
from collections import Counter
from dataclasses import dataclass

from pypdf import PdfReader
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .db import Chunk, Document

SUPPORTED_EXTENSIONS = {".pdf", ".txt", ".md"}
CHUNK_SIZE = 900
CHUNK_OVERLAP = 150

# --- extraction & chunking ----------------------------------------------------------------


def extract_text(filename: str, data: bytes) -> str:
    name = filename.lower()
    if name.endswith(".pdf"):
        reader = PdfReader(io.BytesIO(data))
        text = "\n".join(page.extract_text() or "" for page in reader.pages)
    else:
        text = data.decode("utf-8", errors="replace")
    # Normalise whitespace while keeping paragraph breaks.
    text = text.replace("\r", "")
    text = re.sub(r"[ \t ]+", " ", text)
    text = re.sub(r"\n\s*\n+", "\n\n", text)
    return text.strip()


def chunk_text(text: str, size: int = CHUNK_SIZE, overlap: int = CHUNK_OVERLAP) -> list[str]:
    """Split on line boundaries into ~size-char chunks, carrying `overlap` chars of context."""
    lines = [ln.strip() for ln in text.split("\n") if ln.strip()]
    chunks: list[str] = []
    current = ""
    for line in lines:
        while len(line) > size:  # hard-split very long lines
            head, line = line[:size], line[size - overlap:]
            if current:
                chunks.append(current)
                current = ""
            chunks.append(head)
        if current and len(current) + 1 + len(line) > size:
            chunks.append(current)
            tail = current[-overlap:]
            tail = tail[tail.find(" ") + 1:] if " " in tail else tail
            current = f"{tail}\n{line}"
        else:
            current = f"{current}\n{line}" if current else line
    if current:
        chunks.append(current)
    return chunks


# --- tokenisation ---------------------------------------------------------------------------

_STOPWORDS = set(
    """a an and are as at be but by can could do does did for from had has have how i if in
    into is it its me my of on or our please so than that the their them then there these they
    this to us was we were what when where which who why will with would you your yours""".split()
)
_WORD = re.compile(r"[a-z0-9]+(?:['’-][a-z0-9]+)*")


def _stem(tok: str) -> str:
    for suffix in ("ing", "ies", "s", "ed"):
        if len(tok) > len(suffix) + 2 and tok.endswith(suffix):
            if suffix == "ies":
                return tok[:-3] + "y"
            if suffix == "s" and tok.endswith("ss"):
                return tok
            return tok[: -len(suffix)]
    return tok


def tokenize(text: str) -> list[str]:
    out: list[str] = []
    for word in _WORD.findall(text.lower()):
        parts = re.split(r"['’-]", word)
        # "check-out" -> check, out, checkout ; "wi-fi" -> wi, fi, wifi
        candidates = parts + (["".join(parts)] if len(parts) > 1 else [])
        out.extend(_stem(p) for p in candidates if p and p not in _STOPWORDS)
    return out


# --- BM25 index -----------------------------------------------------------------------------


@dataclass
class Hit:
    chunk_id: int
    filename: str
    text: str
    score: float


class BM25Index:
    def __init__(self, k1: float = 1.5, b: float = 0.75):
        self.k1, self.b = k1, b
        self._lock = threading.Lock()
        self._docs: list[tuple[int, str, str, Counter, int]] = []
        self._idf: dict[str, float] = {}
        self._avgdl = 0.0
        self._fp: tuple | None = None

    @staticmethod
    def _fingerprint(db: Session) -> tuple:
        return tuple(db.execute(select(func.count(Chunk.id), func.max(Chunk.id))).one())

    def ensure_fresh(self, db: Session) -> None:
        """Rebuild if the knowledge base changed in another process (serverless / multi-worker)."""
        if self._fingerprint(db) != self._fp:
            self.rebuild(db)

    def rebuild(self, db: Session) -> None:
        fp = self._fingerprint(db)
        rows = db.execute(
            select(Chunk.id, Document.filename, Chunk.text).join(Document)
        ).all()
        docs, df = [], Counter()
        for cid, fname, text in rows:
            toks = tokenize(f"{fname.rsplit('.', 1)[0].replace('_', ' ')} {text}")
            tf = Counter(toks)
            df.update(tf.keys())
            docs.append((cid, fname, text, tf, len(toks)))
        n = len(docs)
        idf = {t: math.log(1 + (n - f + 0.5) / (f + 0.5)) for t, f in df.items()}
        avgdl = (sum(d[4] for d in docs) / n) if n else 0.0
        with self._lock:
            self._docs, self._idf, self._avgdl, self._fp = docs, idf, avgdl, fp

    @property
    def size(self) -> int:
        return len(self._docs)

    def search(self, query: str, k: int = 4) -> list[Hit]:
        q = set(tokenize(query))
        with self._lock:
            docs, idf, avgdl = self._docs, self._idf, self._avgdl
        if not q or not docs:
            return []
        scored = []
        for cid, fname, text, tf, dl in docs:
            score = 0.0
            for t in q:
                f = tf.get(t)
                if f:
                    denom = f + self.k1 * (1 - self.b + self.b * dl / (avgdl or 1))
                    score += idf.get(t, 0.0) * f * (self.k1 + 1) / denom
            if score > 0:
                scored.append(Hit(cid, fname, text, score))
        scored.sort(key=lambda h: h.score, reverse=True)
        return scored[:k]


index = BM25Index()


def ingest(db: Session, filename: str, data: bytes) -> Document:
    """Extract, chunk and store a document, then refresh the index. Raises ValueError on bad input."""
    text = extract_text(filename, data)
    if len(text) < 20:
        raise ValueError("No readable text found (is it a scanned PDF without a text layer?)")
    chunks = chunk_text(text)
    doc = Document(filename=filename, size_bytes=len(data))
    doc.chunks = [Chunk(idx=i, text=c) for i, c in enumerate(chunks)]
    db.add(doc)
    db.commit()
    index.rebuild(db)
    return doc
