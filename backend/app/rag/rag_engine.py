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

    # -------------------- Chat (conversational, KB-grounded) --------------------

    _INTENT_KEYWORDS = {
        "symptoms": ("symptom", "sign", "look like", "identify", "spot", "lesion", "appear", "recognize", "detect"),
        "causes": ("cause", "why", "reason", "how did", "where does", "spread", "pathogen", "fungus", "bacteria", "virus", "pest"),
        "organic_treatment": ("organic", "natural", "home remedy", "homemade", "bio", "non-chemical", "neem", "compost"),
        "chemical_treatment": ("chemical", "pesticide", "fungicide", "spray", "insecticide", "bactericide", "medicine", "curative"),
        "prevention": ("prevent", "avoid", "protect", "stop", "future", "management", "control long term", "resistant"),
    }

    _SUGGESTIONS_BY_INTENT = {
        "symptoms": [
            "What organic treatments can I use?",
            "How can I prevent this from spreading?",
            "What causes this disease?",
        ],
        "causes": [
            "What are the common symptoms?",
            "How do I treat it organically?",
            "How can I prevent it next season?",
        ],
        "organic_treatment": [
            "Are there chemical treatment options?",
            "How can I prevent this disease?",
            "What symptoms should I watch for?",
        ],
        "chemical_treatment": [
            "What organic options are available?",
            "What safety precautions should I take?",
            "How can I prevent recurrence?",
        ],
        "prevention": [
            "What are the early symptoms to watch for?",
            "What organic treatments help if it appears?",
            "What causes this disease to develop?",
        ],
        "overview": [
            "What are the symptoms of this disease?",
            "What organic treatments do you recommend?",
            "How can I prevent this in the future?",
        ],
    }

    def _detect_intent(self, message: str) -> str:
        msg = (message or "").lower()
        scores = {k: 0 for k in self._INTENT_KEYWORDS}
        for intent, keywords in self._INTENT_KEYWORDS.items():
            for kw in keywords:
                if kw in msg:
                    scores[intent] += 1
        best_intent = max(scores, key=lambda k: scores[k])
        if scores[best_intent] <= 0:
            return "overview"
        return best_intent

    def _resolve_chat_disease(self, message, disease_class=None, history=None):
        if disease_class and self.get_entry(disease_class):
            return disease_class
        if disease_class and disease_class.strip():
            normalized = _normalize_key(disease_class)
            for e in self.entries:
                if _normalize_key(str(e.get("disease_key", ""))) == normalized:
                    return str(e.get("disease_key"))

        text_blobs = [message or ""]
        for item in (history or [])[-6:]:
            if isinstance(item, dict):
                text_blobs.append(str(item.get("content", "")))
        haystack = _normalize_key(" ".join(text_blobs))
        for entry in sorted(self.entries, key=lambda e: len(str(e.get("disease_key", ""))), reverse=True):
            key = str(entry.get("disease_key", ""))
            if not key or key == "__general__":
                continue
            key_norm = _normalize_key(key)
            name_norm = _normalize_key(str(entry.get("disease_name", "")))
            crop_norm = _normalize_key(str(entry.get("crop", "")))
            if key_norm and key_norm in haystack:
                return key
            if name_norm and len(name_norm) >= 4 and name_norm in haystack:
                return key
            combined = _normalize_key(f"{crop_norm} {name_norm}")
            if combined and len(combined) >= 6 and combined in haystack:
                return key
        return disease_class.strip() if disease_class and disease_class.strip() else None

    @staticmethod
    def _as_bullets(items, limit=6):
        if not isinstance(items, list) or not items:
            return "- Not available in the local knowledge base."
        picked = [str(x) for x in items[:limit]]
        return "\n".join(f"- {x}" for x in picked)

    def _chat_answer(self, entry, intent, message):
        crop = str(entry.get("crop", "Plant"))
        disease_name = str(entry.get("disease_name", "this condition"))
        key = str(entry.get("disease_key", ""))
        is_healthy = "healthy" in key.lower() or "healthy" in disease_name.lower()
        is_general = key == "__general__"

        intro = f"For **{crop} - {disease_name}** ({key}):"
        if is_general:
            intro = (
                "I couldn't match a specific disease entry with confidence, so here is grounded general guidance "
                "from the local knowledge base."
            )
        elif is_healthy:
            intro = f"Good news - **{crop} - {disease_name}** looks healthy. No disease treatment is needed."

        if intent == "symptoms":
            body = "Here are the key symptoms to look for:\n" + self._as_bullets(entry.get("symptoms"))
            tip = "Tip: compare symptoms on multiple leaves and check the underside of leaves too."
        elif intent == "causes":
            body = "Likely causes and risk factors:\n" + self._as_bullets(entry.get("causes"))
            tip = "Understanding the cause helps you target the right prevention and treatment."
        elif intent == "organic_treatment":
            body = "Organic / low-impact treatment options:\n" + self._as_bullets(entry.get("organic_treatment"))
            tip = "Start with cultural controls (sanitation, airflow, watering) and use labeled organic products only as needed."
        elif intent == "chemical_treatment":
            body = "Chemical treatment options (use only when appropriate):\n" + self._as_bullets(entry.get("chemical_treatment"))
            tip = "Always follow the product label and local regulations, and rotate modes of action to reduce resistance."
        elif intent == "prevention":
            body = "Prevention and management tips:\n" + self._as_bullets(entry.get("prevention"))
            tip = "Prevention is most effective when combined with regular scouting."
        else:
            parts = [
                "Here's a quick overview grounded in the local knowledge base:",
                "",
                "**Symptoms**",
                self._as_bullets(entry.get("symptoms"), limit=4),
                "",
                "**Causes / risk factors**",
                self._as_bullets(entry.get("causes"), limit=4),
                "",
                "**Organic treatment**",
                self._as_bullets(entry.get("organic_treatment"), limit=4),
                "",
                "**Chemical treatment**",
                self._as_bullets(entry.get("chemical_treatment"), limit=3),
                "",
                "**Prevention**",
                self._as_bullets(entry.get("prevention"), limit=4),
            ]
            body = "\n".join(parts)
            tip = "Ask me about symptoms, causes, organic treatment, chemical treatment, or prevention for more detail."

        safety = (
            "Safety note: confirm the diagnosis before applying chemicals, follow label directions, and consult local "
            "agricultural extension for region-specific advice."
        )
        return "\n\n".join([intro, body, tip, safety]).strip()

    def _suggested_questions(self, intent, entry):
        base = list(self._SUGGESTIONS_BY_INTENT.get(intent, self._SUGGESTIONS_BY_INTENT["overview"]))
        disease_name = str(entry.get("disease_name", "")).strip()
        key = str(entry.get("disease_key", ""))
        if key == "__general__":
            return [
                "Which crop and disease should I look up?",
                "What are common signs of fungal leaf disease?",
                "How can I prevent plant diseases organically?",
            ]
        if intent != "symptoms" and disease_name and "healthy" not in disease_name.lower():
            base[0] = f"What are the symptoms of {disease_name}?"
        return base[:3]

    def chat(self, message, disease_class=None, history=None, top_k=2):
        # Conversational, KB-grounded chat response (local, no paid API).
        message = (message or "").strip()
        if not message:
            raise ValueError("message is required")

        resolved_class = self._resolve_chat_disease(message=message, disease_class=disease_class, history=history)
        query = f"{_readable_query(resolved_class or '')} {message}".strip()
        retrieved = self.retrieve(query=query, disease_class=resolved_class, top_k=top_k)

        primary = retrieved[0].entry if retrieved else (self._entries_by_key.get("__general__") or {})
        intent = self._detect_intent(message)
        reply = self._chat_answer(primary, intent=intent, message=message)

        sources = []
        for r in retrieved:
            e = r.entry
            sources.append(
                {
                    "disease_key": e.get("disease_key"),
                    "crop": e.get("crop"),
                    "disease_name": e.get("disease_name"),
                    "score": r.score,
                }
            )

        return {
            "reply": reply,
            "disease_class": str(primary.get("disease_key") or resolved_class or "") or None,
            "sources": sources,
            "suggested_questions": self._suggested_questions(intent, primary),
            "intent": intent,
        }

