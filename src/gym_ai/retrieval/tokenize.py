"""Токенизация для BM25 (R-5)."""
from __future__ import annotations

import re
from functools import lru_cache

_TOKEN_RE = re.compile(r"[а-яёa-z0-9]+", re.IGNORECASE)

_STEMMER = None
_STEMMER_READY = False


def _get_stemmer():
    global _STEMMER, _STEMMER_READY
    if _STEMMER_READY:
        return _STEMMER
    _STEMMER_READY = True
    try:
        from nltk.stem.snowball import SnowballStemmer

        _STEMMER = SnowballStemmer("russian")
    except Exception:  # pragma: no cover - nltk optional
        _STEMMER = None
    return _STEMMER


@lru_cache(maxsize=8192)
def tokenize(text: str, stem: bool = True) -> tuple[str, ...]:
    """Lower, regex [а-яёa-z0-9]+, ё→е, SnowballStemmer('russian') при наличии."""
    lowered = (text or "").lower().replace("ё", "е")
    tokens = _TOKEN_RE.findall(lowered)
    stemmer = _get_stemmer() if stem else None
    if stemmer is None:
        return tuple(tokens)
    return tuple(stemmer.stem(tok) for tok in tokens)
