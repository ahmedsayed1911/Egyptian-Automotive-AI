"""Semantic retrieval with two interchangeable backends.

``sentence_transformers``
    A multilingual sentence encoder (paraphrase-multilingual-MiniLM-L12-v2)
    used when the package *and* a locally cached model are both present. No
    paid API, no fine-tuning, CPU-only.

``hashing_lsa``
    The offline fallback: character n-gram TF-IDF projected through a seeded
    truncated SVD. It needs no download, is byte-deterministic, and handles
    exactly the variation this product sees — Arabic morphology, ة/ه wobble
    and STT-style misspellings.

The default is ``auto``: prefer the neural encoder, fall back silently, and
record which one was used in the index metadata so a stale index built with a
different encoder is never loaded by accident.

Neither backend is allowed to be the source of mechanical truth. They only
decide *which curated entry the driver is talking about*.
"""

from __future__ import annotations

import warnings
from dataclasses import dataclass, field
from typing import Any

import numpy as np

from .config import SemanticConfig
from .documents import RetrievalDocument
from .normalizer import normalize_user_input

BACKEND_SENTENCE_TRANSFORMERS = "sentence_transformers"
BACKEND_HASHING_LSA = "hashing_lsa"


def sentence_transformers_available(model_name: str) -> bool:
    """True when the encoder can be loaded without touching the network."""
    try:  # pragma: no cover - depends on the machine
        import os

        from sentence_transformers import SentenceTransformer  # noqa: F401
    except Exception:
        return False
    try:  # pragma: no cover
        os.environ.setdefault("HF_HUB_OFFLINE", "1")
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            SentenceTransformer(model_name)
        return True
    except Exception:
        return False


# --------------------------------------------------------------------------
# Backends
# --------------------------------------------------------------------------
class _HashingLsaEncoder:
    """Deterministic offline encoder: char+word TF-IDF -> seeded SVD."""

    name = BACKEND_HASHING_LSA

    def __init__(self, config: SemanticConfig) -> None:
        self.config = config
        self._char_vectorizer = None
        self._word_vectorizer = None
        self._svd = None
        self.dimension = 0

    def fit(self, texts: list[str]) -> np.ndarray:
        from sklearn.decomposition import TruncatedSVD
        from sklearn.feature_extraction.text import TfidfVectorizer
        from sklearn.preprocessing import normalize

        self._char_vectorizer = TfidfVectorizer(
            analyzer="char_wb",
            ngram_range=self.config.char_ngram_range,
            min_df=1,
            sublinear_tf=True,
        )
        self._word_vectorizer = TfidfVectorizer(
            analyzer="word",
            ngram_range=self.config.word_ngram_range,
            min_df=1,
            sublinear_tf=True,
        )
        char_matrix = self._char_vectorizer.fit_transform(texts)
        word_matrix = self._word_vectorizer.fit_transform(texts)

        from scipy.sparse import hstack

        combined = hstack([char_matrix, word_matrix]).tocsr()
        components = min(self.config.svd_components,
                         max(2, min(combined.shape) - 1))
        self._svd = TruncatedSVD(
            n_components=components,
            random_state=self.config.random_seed,
            algorithm="arpack",  # deterministic, unlike randomized SVD
        )
        dense = self._svd.fit_transform(combined)
        self.dimension = dense.shape[1]
        return normalize(dense).astype(np.float32)

    def encode(self, texts: list[str]) -> np.ndarray:
        from scipy.sparse import hstack
        from sklearn.preprocessing import normalize

        if self._svd is None:
            raise RuntimeError("encoder not fitted")
        char_matrix = self._char_vectorizer.transform(texts)
        word_matrix = self._word_vectorizer.transform(texts)
        combined = hstack([char_matrix, word_matrix]).tocsr()
        dense = self._svd.transform(combined)
        return normalize(dense).astype(np.float32)


class _SentenceTransformerEncoder:
    """Multilingual neural encoder. Loaded from the local cache only."""

    name = BACKEND_SENTENCE_TRANSFORMERS

    def __init__(self, config: SemanticConfig) -> None:
        import os

        from sentence_transformers import SentenceTransformer

        os.environ.setdefault("HF_HUB_OFFLINE", "1")
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            self._model = SentenceTransformer(config.sentence_transformer_model)
        self.config = config
        self.dimension = int(self._model.get_sentence_embedding_dimension())

    def fit(self, texts: list[str]) -> np.ndarray:
        return self.encode(texts)

    def encode(self, texts: list[str]) -> np.ndarray:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            vectors = self._model.encode(
                texts,
                normalize_embeddings=True,
                show_progress_bar=False,
                convert_to_numpy=True,
            )
        return np.asarray(vectors, dtype=np.float32)


def make_encoder(config: SemanticConfig):
    """Resolve the configured backend, falling back when unavailable."""
    backend = config.backend
    if backend in ("auto", BACKEND_SENTENCE_TRANSFORMERS):
        if sentence_transformers_available(config.sentence_transformer_model):
            return _SentenceTransformerEncoder(config)
        if backend == BACKEND_SENTENCE_TRANSFORMERS:
            warnings.warn(
                "sentence-transformers backend requested but the model is not "
                "available locally; falling back to the offline encoder.",
                RuntimeWarning,
                stacklevel=2,
            )
    return _HashingLsaEncoder(config)


# --------------------------------------------------------------------------
# Vector index
# --------------------------------------------------------------------------
@dataclass
class SemanticIndex:
    """Dense vectors plus exact cosine search.

    At this corpus size (a few hundred short documents) an exact numpy
    matrix-vector product is both faster and more reproducible than an ANN
    structure, so FAISS is used only when the corpus is large enough to earn
    it. The interface does not change either way.
    """

    encoder: Any
    vectors: np.ndarray
    backend: str
    dimension: int
    faiss_index: Any = field(default=None, repr=False)

    #: Above this many documents an ANN index starts paying for itself.
    FAISS_THRESHOLD = 5000

    @classmethod
    def build(cls, documents: list[RetrievalDocument],
              config: SemanticConfig) -> "SemanticIndex":
        encoder = make_encoder(config)
        texts = [_document_text(d) for d in documents]
        vectors = encoder.fit(texts) if texts else np.zeros((0, 1), np.float32)

        faiss_index = None
        if len(documents) >= cls.FAISS_THRESHOLD:  # pragma: no cover
            try:
                import faiss

                faiss_index = faiss.IndexFlatIP(vectors.shape[1])
                faiss_index.add(vectors)
            except Exception:
                faiss_index = None

        return cls(
            encoder=encoder,
            vectors=vectors,
            backend=encoder.name,
            dimension=int(vectors.shape[1]) if vectors.size else 0,
            faiss_index=faiss_index,
        )

    def query(self, text: str) -> np.ndarray:
        """Cosine similarity against every document, clipped to 0..1."""
        if self.vectors.size == 0:
            return np.zeros(0, dtype=np.float32)
        vector = self.encoder.encode([_query_text(text)])
        if self.faiss_index is not None:  # pragma: no cover
            scores, ids = self.faiss_index.search(vector, len(self.vectors))
            out = np.zeros(len(self.vectors), dtype=np.float32)
            out[ids[0]] = scores[0]
            return np.clip(out, 0.0, 1.0)
        similarities = self.vectors @ vector[0]
        return np.clip(similarities, 0.0, 1.0)

    def semantic_scores(self, text: str) -> dict[int, float]:
        scores = self.query(text)
        return {i: float(round(s, 4)) for i, s in enumerate(scores) if s > 0.01}


def _document_text(doc: RetrievalDocument) -> str:
    return normalize_user_input(doc.text).normalized_text


def _query_text(text: str) -> str:
    return normalize_user_input(text).normalized_text
