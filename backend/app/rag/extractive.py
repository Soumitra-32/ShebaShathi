"""Choose a cited excerpt only when it actually supports the question.

Without a provider, the copilot falls back to a retrieved source chunk. The
retriever ranks by cosine similarity, and an in-scope question can still score
highest on a chunk that shares only a service word ("passport") while answering
a different task. This module adds a deterministic support check:

* prefer a chunk from the section the question asks about (documents, fees,
  process, payment, warnings);
* accept the chunk when it shares a non-service task word with the question;
* otherwise accept only a very high retrieval score, which covers a paraphrase
  with no shared vocabulary;
* return ``None`` when neither condition holds, so the caller shows the safe
  fallback instead of an unrelated excerpt.
"""
from __future__ import annotations

import re
import unicodedata

from ..config import settings
from ..intake.engine import CORRECTION_PATTERN, detect_task
from ..services import loader
from .relevance import asks_duration, is_service_term, topic_text

_TOKEN_RE = re.compile(r"[a-z0-9\u0980-\u09FF]+", re.IGNORECASE)

_STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "been", "but", "by", "can",
    "could", "did", "do", "does", "for", "from", "has", "have", "how", "i",
    "if", "in", "is", "it", "its", "me", "my", "of", "on", "or", "our",
    "please", "should", "so", "that", "the", "their", "them", "there", "this",
    "to", "was", "we", "were", "what", "when", "where", "which", "who", "why",
    "will", "with", "would", "you", "your",
    "আমি", "আমার", "আমরা", "একটি", "এর", "এই", "ও", "এবং", "কি", "কী",
    "কীভাবে", "কিভাবে", "কোথায়", "কখন", "কেন", "কত", "জন্য", "করে", "করব",
    "হয়", "হবে", "আছে", "নেই", "একটা", "আমাকে", "আমারটা",
}

_SECTION_HINTS = {
    "documents": ("document", "documents", "paper", "papers", "paperwork",
                  "requirement", "requirements", "কাগজ", "কাগজপত্র", "নথি"),
    "fees": ("fee", "fees", "cost", "price", "taka", "tk", "bdt", "delivery",
             "processing time", "ফি", "টাকা", "মূল্য", "ডেলিভারি", "কত দিন", "কত সময়"),
    "payment": ("payment", "pay", "challan", "shurjopay", "পেমেন্ট", "পরিশোধ", "চালান"),
    "process": ("step", "steps", "process", "procedure", "how", "renew", "renewal",
                "reissue", "ধাপ", "পদ্ধতি", "প্রক্রিয়া", "নবায়ন",
                "কীভাবে", "কিভাবে", "আবেদন"),
    "warnings": ("warning", "warnings", "caution", "fraud", "agent", "broker",
                 "সতর্কতা", "প্রতারণা", "দালাল"),
}


def _tokens(text: str) -> set[str]:
    return {
        token.casefold()
        for token in _TOKEN_RE.findall(text or "")
        if len(token) > 1
    }


def _task_tokens(question: str) -> set[str]:
    return {
        token
        for token in _tokens(question)
        if token not in _STOPWORDS and not is_service_term(token)
    }


def _expected_section(question: str) -> str | None:
    value = topic_text(question)
    for section, terms in _SECTION_HINTS.items():
        if any(term in value for term in terms):
            return section
    return None


_SENTENCE_RE = re.compile(r"[^।.!?\n]+[।.!?]?")


def best_snippet(text: str, question: str, limit: int = 300) -> str:
    """Return the sentence that best supports the question.

    A citation must contain the supporting sentence, not merely the first 300
    characters of the chunk. The snippet is always a verbatim slice of the
    chunk; when no sentence shares a task word, the chunk start is used.
    """
    cleaned = (text or "").strip()
    if not cleaned:
        return ""
    task_words = _task_tokens(question)
    sentences = [item.strip() for item in _SENTENCE_RE.findall(cleaned) if item.strip()]
    best: str | None = None
    best_key: tuple[float, int] | None = None
    for index, sentence in enumerate(sentences):
        overlap = task_words & _tokens(sentence)
        if not overlap:
            continue
        key = (sum(1.0 + (0.5 if len(token) >= 5 else 0.0) for token in overlap), -index)
        if best_key is None or key > best_key:
            best, best_key = sentence, key
    snippet = best or cleaned
    return snippet if len(snippet) <= limit else snippet[:limit].rstrip()


def _support_score(doc: dict, task_words: set[str], expected: str | None) -> float:
    """Weighted task-word overlap for one candidate chunk.

    A rare, longer word is stronger evidence than a short generic one, and a
    chunk from the asked section wins a close call. Retrieval rank is only a
    tie-breaker, never the primary reason to pick a chunk.
    """
    overlap = task_words & _tokens(doc.get("text", ""))
    if not overlap:
        return 0.0
    weight = sum(1.0 + (0.5 if len(token) >= 5 else 0.0) for token in overlap)
    section = doc.get("metadata", {}).get("section") or ""
    if expected and section == expected:
        weight += 0.25
    return weight


# Steps for these situations mislead anyone who is not in them.
_SPECIAL_TASKS = {"minor", "track_status", "lost_passport", "duplicate", "reissue", "reprint", "cancellation", "review"}
# Renewal steps mention a re-test, which is not how a first driving test works.
_SPECIAL_SERVICE_TASKS = {("driving_licence", "renewal")}
# A length of time other than the 45-day registration window.
_LENGTH_OF_TIME_RE = re.compile(
    r"(?<![0-9০-৯])(?!45|৪৫)[0-9০-৯]+\s*(?:-\s*[0-9০-৯]+\s*)?"
    r"(?:কার্যদিবস|দিন|ঘণ্টা|মাস|বছর|working days?|days?|hours?|months?|years?)"
)


def _topic_re(pattern: str) -> re.Pattern[str]:
    return re.compile(unicodedata.normalize("NFC", pattern), re.IGNORECASE)


# A passage must mention the point of the question, not only its service.
_REQUIRED_TOPICS = tuple((_topic_re(asked), _topic_re(told)) for asked, told in (
    # Correcting something.
    (CORRECTION_PATTERN,
     r"correct|amend|change|mistake|wrong|ভুল|সংশোধন|পরিবর্তন"),
    # Applying from another country.
    (r"\b(?:abroad|overseas|embassy|mission|foreign country)\b|বিদেশ|দূতাবাস|প্রবাস",
     r"abroad|overseas|embassy|mission|বিদেশ|দূতাবাস|মিশন|প্রবাস"),
    # Following an application.
    (r"\bstatus\b|\btrack(?:ing)?\b|স্ট্যাটাস|আবেদনের অবস্থা|ট্র্যাক",
     r"status|track|স্ট্যাটাস|অবস্থা|ট্র্যাক"),
    # A faster service, or an appointment.
    (r"\b(?:urgent(?:ly)?|express|emergency)\b|জরুরি", r"urgent|express|emergency|জরুরি"),
    (r"\bappointments?\b|অ্যাপয়েন্টমেন্ট|এপয়েন্টমেন্ট", r"appointment|অ্যাপয়েন্টমেন্ট|এপয়েন্টমেন্ট"),
    # An age limit.
    (r"\b(?:how old|minimum age|age limit|what age)\b|বয়স[\u0980-\u09ff]*\s+কত|কত\s+বয়স|বয়সসীমা",
     r"\bage\b[^.\n]*\d|\byears old\b|বয়স[^।\n]*[0-9০-৯]"),
    # How long a document stays valid.
    (r"\bvalidity\b|\bhow long\b.*\bvalid\b|\bexpir\w* after\b|মেয়াদ[\u0980-\u09ff]*\s+কত|কত\s+মেয়াদ",
     r"\bvalid(?:ity)?\b[^.\n]*\d|\d[^.\n]*\bvalid(?:ity)?\b|মেয়াদ[^।\n]*[0-9০-৯]|[0-9০-৯][^।\n]*মেয়াদ"),
))


# A fee row answers a price, time or option question, nothing else.
_FEE_TOPIC_RE = _topic_re(
    r"ফি(?![\u0980-\u09ff])|ফি(?:র|তে|স)|টাকা|খরচ|মূল্য|কত|দেরি|বিলম্ব|জরুরি|মেয়াদ|ডেলিভারি"
    r"|\b(?:fees?|costs?|price|charges?|taka|tk|bdt|vat|pay\w*|how (?:much|long|many)|late|delay\w*|expir\w*"
    r"|deliver\w*|time|days?|valid\w*|pages?|express|urgent|free|within|deadline|kot[ao]|koto)\b"
)


def _covers_topic(question: str, text: str) -> bool:
    question = unicodedata.normalize("NFC", question)
    text = unicodedata.normalize("NFC", text)
    return all(told.search(text) for asked, told in _REQUIRED_TOPICS if asked.search(question))


def _is_unrelated_task(question: str, doc: dict) -> bool:
    """True for steps or papers of a special situation the question does not mention."""
    metadata = doc.get("metadata", {})
    if metadata.get("section") not in ("process", "documents"):
        return False
    service_id = metadata.get("service_id") or ""
    try:
        tasks = loader.get_service(service_id).get("tasks", [])
    except (KeyError, RuntimeError):
        return False
    heading = (doc.get("text") or "").split("\n", 1)[0]
    for task in tasks:
        task_id = task.get("id")
        if task_id not in _SPECIAL_TASKS and (service_id, task_id) not in _SPECIAL_SERVICE_TASKS:
            continue
        if any(label and heading.endswith(f"— {label}") for label in (task.get("label_bn"), task.get("label_en"))):
            return detect_task(question, service_id) != task_id
    return False


def supported_excerpt(question: str, docs: list[dict]) -> dict | None:
    """Return the best supported chunk, or ``None`` when none answers.

    The retrieved chunk text is never rewritten: a supported excerpt is shown
    unchanged with its citation. Only the *choice* of whether to show it is
    deterministic.
    """
    asks_price = bool(_FEE_TOPIC_RE.search(unicodedata.normalize("NFC", topic_text(question))))
    docs = [
        doc for doc in docs
        if not _is_unrelated_task(question, doc)
        and (doc.get("metadata", {}).get("section") != "fees" or asks_price)
        and _covers_topic(question, doc.get("text") or "")
    ]
    if asks_duration(question):
        # A passage without any length of time cannot answer "how long".
        docs = [doc for doc in docs if _LENGTH_OF_TIME_RE.search(doc.get("text") or "")]
    if not docs:
        return None
    expected = _expected_section(question)
    candidates = docs
    if expected:
        matching = [
            doc for doc in docs
            if (doc.get("metadata", {}).get("section") or "") == expected
        ]
        if matching:
            candidates = matching

    task_words = _task_tokens(question)
    best: dict | None = None
    best_key: tuple[float, float] | None = None
    for doc in candidates:
        support = _support_score(doc, task_words, expected)
        if support <= 0:
            continue
        key = (support, float(doc.get("score", 0.0)))
        if best_key is None or key > best_key:
            best, best_key = doc, key
    if best is not None:
        return best

    # A high-scoring paraphrase may share no words with the Bangla/English
    # source. Keep this threshold deliberately strict: a wrong excerpt is
    # worse than asking the user to check the official source.
    paraphrases = [
        doc for doc in candidates
        if float(doc.get("score", 0.0)) >= settings.extractive_min_score
    ]
    if not paraphrases:
        return None
    return max(paraphrases, key=lambda doc: float(doc.get("score", 0.0)))
