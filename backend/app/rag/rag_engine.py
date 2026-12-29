from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity


def _default_kb_path() -> Path:
    return Path(__file__).resolve().parent / "disease_kb.json"


def _normalize_key(value: str) -> str:
    """Normalize a disease key/name for matching (case/spacing/punctuation tolerant)."""
    return re.sub(r"[^a-z0-9]+", " ", (value or "").lower()).strip()


def _readable_query(text: str) -> str:
    """Turn PlantVillage class labels into natural language for TF-IDF matching."""
    return (text or "").replace("___", " ").replace("_", " ")


def _entry_to_text(entry: dict[str, Any]) -> str:
    """Flatten a KB entry into a single searchable text document."""
    parts: list[str] = [
        str(entry.get("disease_key", "")),
        str(entry.get("crop", "")),
        str(entry.get("disease_name", "")),
    ]
    for field in ("symptoms", "causes", "organic_treatment", "chemical_treatment", "prevention"):
        value = entry.get(field, [])
        if isinstance(value, list):
            parts.extend(str(item) for item in value)
        elif value:
            parts.append(str(value))
    # Repeat key/name lightly to bias exact disease queries toward the right entry.
    parts.append(str(entry.get("disease_key", "")).replace("_", " "))
    parts.append(str(entry.get("disease_name", "")))
    return " \n ".join(p for p in parts if p)


@dataclass(frozen=True)
class RetrievalResult:
    entry: dict[str, Any]
    score: float


class PlantDiseaseRAG:
    """
    Lightweight RAG engine for plant-disease advisory.

    - Loads a curated local JSON knowledge base once at initialization.
    - Builds a TF-IDF index (scikit-learn) for retrieval (no GPU / no paid API).
    - Retrieves top-matching entries and synthesizes a grounded advisory response.
    """

    def __init__(self, kb_path: str | Path | None = None) -> None:
        self.kb_path = Path(kb_path) if kb_path is not None else _default_kb_path()
        self.entries: list[dict[str, Any]] = self._load_kb(self.kb_path)
        self._entries_by_key: dict[str, dict[str, Any]] = {
            str(e["disease_key"]): e for e in self.entries if e.get("disease_key")
        }
        self._entries_by_norm: dict[str, dict[str, Any]] = {
            _normalize_key(str(e.get("disease_key", ""))): e for e in self.entries
        }
        # Also index by disease name for friendlier queries.
        for e in self.entries:
            norm_name = _normalize_key(str(e.get("disease_name", "")))
            if norm_name and norm_name not in self._entries_by_norm:
                self._entries_by_norm[norm_name] = e

        self._vectorizer = TfidfVectorizer(
            lowercase=True,
            stop_words="english",
            ngram_range=(1, 2),
            max_features=8000,
        )
        self._doc_texts = [_entry_to_text(e) for e in self.entries]
        # Fit once at init; small KB so this is cheap and keeps runtime requests fast.
        self._matrix = self._vectorizer.fit_transform(self._doc_texts)

    @staticmethod
    def _load_kb(path: Path) -> list[dict[str, Any]]:
        if not path.exists():
            raise FileNotFoundError(f"Knowledge base not found: {path}")
        with path.open("r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, list) or not data:
            raise ValueError("Knowledge base must be a non-empty JSON list of entries.")
        normalized: list[dict[str, Any]] = []
        required = {
            "disease_key",
            "crop",
            "disease_name",
            "symptoms",
            "causes",
            "organic_treatment",
            "chemical_treatment",
            "prevention",
        }
        for i, entry in enumerate(data):
            if not isinstance(entry, dict):
                raise ValueError(f"KB entry at index {i} must be an object.")
            missing = required - set(entry.keys())
            if missing:
                raise ValueError(f"KB entry at index {i} missing fields: {sorted(missing)}")
            normalized.append(entry)
        return normalized

    def get_entry(self, disease_class: str) -> dict[str, Any] | None:
        """Exact/normalized lookup for a disease class key."""
        if not disease_class:
            return None
        if disease_class in self._entries_by_key:
            return self._entries_by_key[disease_class]
        return self._entries_by_norm.get(_normalize_key(disease_class))

    def retrieve(
        self,
        query: str,
        disease_class: str | None = None,
        top_k: int = 2,
    ) -> list[RetrievalResult]:
        """
        Retrieve the most relevant KB entries for a query/disease class.

        If disease_class is provided, an exact (or normalized) KB match is
        prioritized so the response is grounded in the correct disease entry.
        """
        if top_k < 1:
            raise ValueError("top_k must be >= 1")

        k = min(top_k, len(self.entries))
        query_text = _readable_query(query).strip()

        # Prioritize an explicit disease_class match (most common / safest path).
        prioritized: dict[str, Any] | None = None
        if disease_class:
            prioritized = self.get_entry(disease_class)
            # If no direct match, include the class name in the query to improve retrieval.
            if prioritized is None and _readable_query(disease_class).strip() not in query_text:
                query_text = f"{_readable_query(disease_class).strip()} {query_text}".strip()

        if not query_text:
            query_text = _readable_query(disease_class or "plant disease treatment prevention").strip()

        query_vec = self._vectorizer.transform([query_text])
        sims = cosine_similarity(query_vec, self._matrix).ravel()

        ranked_indices = sims.argsort()[::-1]
        results: list[RetrievalResult] = []
        seen_keys: set[str] = set()

        if prioritized is not None:
            key = str(prioritized.get("disease_key"))
            # Score 1.0 for an explicit exact/normalized class match; otherwise use computed sim.
            p_idx = next((i for i, e in enumerate(self.entries) if e is prioritized), None)
            score = float(sims[p_idx]) if p_idx is not None else 1.0
            results.append(RetrievalResult(entry=prioritized, score=round(max(score, 0.0), 6)))
            seen_keys.add(key)

        # For an unrecognized disease_class, always ground with the general fallback entry first.
        if disease_class and prioritized is None:
            general = self._entries_by_key.get("__general__")
            if general is not None:
                g_idx = next((i for i, e in enumerate(self.entries) if e is general), None)
                g_score = float(sims[g_idx]) if g_idx is not None else 0.0
                g_key = str(general.get("disease_key"))
                if g_key not in seen_keys:
                    results.append(RetrievalResult(entry=general, score=round(max(g_score, 0.0), 6)))
                    seen_keys.add(g_key)
                    if len(results) >= k:
                        return results[:k]

        for idx in ranked_indices:
            entry = self.entries[idx]
            key = str(entry.get("disease_key"))
            if key in seen_keys:
                continue
            score = float(sims[idx])
            # Skip very weak matches unless we have nothing else.
            if score <= 0.0 and results:
                continue
            results.append(RetrievalResult(entry=entry, score=round(score, 6)))
            seen_keys.add(key)
            if len(results) >= k:
                break

        # Fallback: if nothing matched (e.g., empty vector space edge case), return general entry.
        if not results:
            general = self._entries_by_key.get("__general__")
            if general is not None:
                results = [RetrievalResult(entry=general, score=0.0)]

        return results[:k]

    @staticmethod
    def _format_bullets(items: Any) -> str:
        if not isinstance(items, list) or not items:
            return "- Not available."
        return "\n".join(f"- {str(item)}" for item in items)

    def _synthesize_answer(
        self,
        disease_class: str,
        question: str | None,
        retrieved: list[RetrievalResult],
    ) -> str:
        primary = retrieved[0].entry if retrieved else (self._entries_by_key.get("__general__") or {})
        crop = str(primary.get("crop", "Unknown"))
        disease_name = str(primary.get("disease_name", disease_class or "Unknown"))
        key = str(primary.get("disease_key", disease_class or "unknown"))
        is_healthy = "healthy" in key.lower() or "healthy" in disease_name.lower()
        is_general = key == "__general__"

        header_lines = [
            "## Plant Disease Advisory",
            f"**Detected class:** {disease_class or key}",
            f"**Crop:** {crop}",
            f"**Condition:** {disease_name}",
        ]
        if question:
            header_lines.append(f"**User question:** {question.strip()}")

        if is_general:
            overview = (
                "No exact disease entry was found for the provided class. "
                "Below is general, safety-first guidance based on the closest matching knowledge."
            )
        elif is_healthy:
            overview = (
                "The selected class appears healthy. No disease treatment is required. "
                "Focus on prevention and routine monitoring."
            )
        else:
            overview = (
                f"This advisory is grounded in the local plant-disease knowledge base for {disease_name} "
                f"on {crop}. Confirm symptoms in the field before applying chemicals."
            )

        sections = [
            "\n".join(header_lines),
            "### Overview",
            overview,
            "### Symptoms to look for",
            self._format_bullets(primary.get("symptoms")),
            "### Likely causes / risk factors",
            self._format_bullets(primary.get("causes")),
            "### Organic treatment options",
            self._format_bullets(primary.get("organic_treatment")),
            "### Chemical treatment options",
            self._format_bullets(primary.get("chemical_treatment")),
            "### Prevention tips",
            self._format_bullets(primary.get("prevention")),
            "### Safety note",
            (
                "- Use pesticides only according to the product label and local regulations.\n"
                "- If you are unsure, consult a local agricultural extension service for crop-specific guidance."
            ),
        ]

        # If multiple sources were retrieved, make the grounding explicit.
        if len(retrieved) > 1:
            other = [str(r.entry.get("disease_key")) for r in retrieved[1:]]
            sections.extend(
                [
                    "### Related knowledge base matches",
                    "Additional retrieved context considered: " + ", ".join(other) + ".",
                ]
            )

        return "\n\n".join(sections).strip()

    def generate_advisory(
        self,
        disease_class: str,
        question: str | None = None,
        top_k: int = 2,
    ) -> dict[str, Any]:
        """
        Generate a grounded advisory response for a predicted disease class.

        Returns a dict with the answer, retrieved sources, and similarity scores.
        """
        disease_class = (disease_class or "").strip()
        if not disease_class:
            raise ValueError("disease_class is required")

        query_parts = [_readable_query(disease_class)]
        if question and question.strip():
            query_parts.append(question.strip())
        query = ". ".join(query_parts)

        retrieved = self.retrieve(query=query, disease_class=disease_class, top_k=top_k)
        answer = self._synthesize_answer(disease_class=disease_class, question=question, retrieved=retrieved)

        sources: list[dict[str, Any]] = []
        scores: list[dict[str, Any]] = []
        for r in retrieved:
            entry = r.entry
            source = {
                "disease_key": entry.get("disease_key"),
                "crop": entry.get("crop"),
                "disease_name": entry.get("disease_name"),
                "symptoms": entry.get("symptoms", []),
                "causes": entry.get("causes", []),
                "organic_treatment": entry.get("organic_treatment", []),
                "chemical_treatment": entry.get("chemical_treatment", []),
                "prevention": entry.get("prevention", []),
                "score": r.score,
            }
            sources.append(source)
            scores.append(
                {
                    "disease_key": entry.get("disease_key"),
                    "disease_name": entry.get("disease_name"),
                    "score": r.score,
                }
            )

        return {
            "disease_class": disease_class,
            "answer": answer,
            "sources": sources,
            "retrieval_scores": scores,
        }
