"""Context engineering: budget token, prioritas, kompaksi, dedup.

Urutan prioritas: system -> pertanyaan -> konteks retrieval -> riwayat terbaru -> ringkasan.
"""
from dataclasses import dataclass, field
import os

BUDGET_DEFAULT = 6000
HISTORY_BUDGET_DEFAULT = 2000
TRUNC_MARK = "\n[…dipotong…]\n"

_enc = None
_enc_tried = False


def _encoding():
    global _enc, _enc_tried
    if not _enc_tried:
        _enc_tried = True
        try:
            import tiktoken

            _enc = tiktoken.get_encoding("cl100k_base")
        except Exception:
            _enc = None
    return _enc


def count(text: str) -> int:
    enc = _encoding()
    if enc is not None:
        return len(enc.encode(text))
    # ponytail: fallback kasar tanpa BPE; cukup untuk menjaga batas, bukan akurat.
    return max(1, len(text) // 4)


def truncate(text: str, max_tokens: int) -> str:
    """Potong head+tail dengan penanda. Hasil dijamin <= max_tokens, penanda ikut dihitung."""
    if max_tokens <= 0:
        return ""
    if count(text) <= max_tokens:
        return text
    keep = max_tokens - count(TRUNC_MARK)
    while keep > 0:
        out = _head_tail(text, keep)
        size = count(out)
        if size <= max_tokens:
            return out
        keep -= max(1, size - max_tokens)
    return ""


def _head_tail(text: str, keep: int) -> str:
    enc = _encoding()
    if enc is not None:
        ids = enc.encode(text)
        h = keep // 2
        t = keep - h
        tail = enc.decode(ids[-t:]) if t > 0 else ""
        return enc.decode(ids[:h]) + TRUNC_MARK + tail
    # ponytail: fallback kasar tanpa BPE, 1 token ~ 4 karakter.
    chars = keep * 4
    h = chars // 2
    t = chars - h
    tail = text[-t:] if t > 0 else ""
    return text[:h] + TRUNC_MARK + tail


def dedup(items) -> list:
    """Buang duplikat persis maupun hampir sama (normalisasi spasi)."""
    seen: set[str] = set()
    out = []
    for item in items:
        key = " ".join(str(item).split()).lower()
        if not key or key in seen:
            continue
        seen.add(key)
        out.append(item)
    return out


@dataclass
class Built:
    system: str
    history: list[tuple[str, str]] = field(default_factory=list)
    retrieved: list[str] = field(default_factory=list)
    question: str = ""
    meta: dict = field(default_factory=dict)

    def tokens(self) -> int:
        parts = [self.system, self.question, *self.retrieved, *(c for _, c in self.history)]
        return sum(count(p) for p in parts)


def build(
    system: str,
    question: str,
    history=(),
    retrieved=(),
    budget: int | None = None,
    history_budget: int | None = None,
) -> Built:
    """Susun konteks dalam batas token. Tidak memanggil LLM (kompaksi ekstraktif)."""
    budget = budget or int(os.getenv("CONTEXT_TOKEN_BUDGET", BUDGET_DEFAULT))
    history_budget = history_budget or int(os.getenv("HISTORY_TOKEN_BUDGET", HISTORY_BUDGET_DEFAULT))

    used = count(system) + count(question)
    chunks = []
    truncated_chunks = 0
    for chunk in dedup(retrieved):
        room = budget - used
        if room <= 40:
            truncated_chunks += 1
            continue
        piece = truncate(str(chunk), room)
        if not piece:
            truncated_chunks += 1
            continue
        if len(piece) != len(str(chunk)):
            truncated_chunks += 1
        chunks.append(piece)
        used += count(piece)

    kept: list[tuple[str, str]] = []
    summarized = 0
    history = [(r, c) for r, c in history if str(c).strip()]
    for role, content in reversed(history):
        room = min(budget - used, history_budget - sum(count(c) for _, c in kept))
        if room <= 20:
            summarized += 1
            continue
        piece = truncate(str(content), room)
        kept.insert(0, (role, piece))
        used += count(piece)

    if summarized:
        older = history[: len(history) - len(kept)]
        digest = " | ".join(" ".join(str(c).split())[:80] for _, c in older[-6:])
        note = f"[ringkasan {summarized} pesan lama] {digest}"
        note = truncate(note, max(20, history_budget // 4))
        kept.insert(0, ("user", note))
        used += count(note)

    return Built(
        system=system,
        history=kept,
        retrieved=chunks,
        question=question,
        meta={
            "tokens_in": used,
            "budget": budget,
            "history_kept": len(kept),
            "history_summarized": summarized,
            "chunks_included": len(chunks),
            "chunks_truncated": truncated_chunks,
        },
    )
