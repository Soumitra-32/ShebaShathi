"""Direct answers to a few short, frequently asked rule questions.

Questions such as "can I pay at a bank counter?" used to be taken over by the
fee, checklist or step tools, which returned correct but off-target text. The
facts live in ``quick_answers`` in ``data/services/*.json`` with their official
sources; this module only decides which published answer, if any, was asked
for. A question that does not clearly match returns ``None`` and continues
through the other tools.
"""
from __future__ import annotations

import re
import unicodedata
from typing import Any, Callable

from ..intake.engine import detect_service
from ..services import loader
from .payment_answer import asks_amount, is_payment_question
from .relevance import is_explicitly_unsupported


def _nfc(text: str) -> str:
    # Bangla letters such as য় have two encodings; compare one form only.
    return unicodedata.normalize("NFC", text)


def _re(pattern: str) -> re.Pattern[str]:
    return re.compile(_nfc(pattern))


_FEE = _re(r"\b(?:fees?|cost|price|taka)\b|ফি(?![\u0980-\u09ff])|টাকা|খরচ")
_CORRECT_EN = r"(?:correct|chang|edit|amend)\w*"
_CORRECT_BN = r"(?:সংশোধন|পরিবর্তন)"
_BIRTH_BN = r"জন্ম\s*(?:নিবন্ধন|সনদ)"

_ATTESTATION = _re(r"\battest\w*|\bcertified (?:photo)?cop(?:y|ies)\b|সত্যায়")

_CORRECTION_LIMIT = (
    _re(rf"\b(?:how many times|how often|number of times|more than (?:once|twice|\w+ times))\b.*\b{_CORRECT_EN}"),
    _re(rf"\b{_CORRECT_EN}\b.*\b(?:how many times|how often|more than (?:once|twice|\w+ times)|twice|(?:two|three|four|\d) times)\b"),
    _re(rf"\b(?:limit|maximum)\b.*\b{_CORRECT_EN}|\b{_CORRECT_EN}\b.*\blimit\b"),
    _re(rf"(?:কত|কয়|কয়েক|একাধিক|দুই|তিন|চার|\d)\s*বার\s*(?:{_BIRTH_BN}[\u0980-\u09ff]*\s*)?(?:তথ্য\s*)?{_CORRECT_BN}"),
    _re(rf"{_CORRECT_BN}.*(?:(?:কত|কয়|একাধিক)\s*বার|সীমা)"),
)
# A deadline is a different question from a count.
_TIME_LIMIT = _re(r"\btime limit\b|\bdeadline\b|সময়\s*সীমা")

_BIRTH_EN = r"birth (?:registration|certificate|record)s?"
_PARENT_EN = r"(?:parent|father|mother)(?:s'|'s|s)?"
_PARENT_BN = r"(?:পিতা|মাতা|বাবা|মা|মায়ে|অভিভাবকে)র?"
_PARENTS_RECORD = (
    _re(rf"\b{_PARENT_EN}(?:\s+(?:and|or|both|{_PARENT_EN}))*\s+(?:own |online |digital )?{_BIRTH_EN}"),
    _re(rf"\b{_BIRTH_EN} of (?:my |the |both |his |her |our )*{_PARENT_EN}"),
    _re(rf"\b{_PARENT_EN} (?:[\w']+ ){{0,2}}(?:have|has|had|without|lack) (?:\w+ ){{0,2}}{_BIRTH_EN}"),
    _re(rf"(?<![\u0980-\u09ff]){_PARENT_BN}(?:[\s/,-]*(?:ও|এবং|বা|{_PARENT_BN}))*\s*(?:অনলাইন |ডিজিটাল )?{_BIRTH_BN}"),
)
_REQUIRED = _re(
    r"\b(?:need(?:ed|s)?|requir\w+|mandatory|compulsory|necessary|must|without|don'?t have|do not have|have no)\b"
    r"|লাগ|প্রয়োজন|দরকার|আবশ্যক|বাধ্যতামূলক|ছাড়া|নেই|না থাকলে"
)
# "What do I need for my mother's birth registration?" is about registering
# her, and a name correction or another service is a different rule.
_PARENTS_OTHER = _re(
    rf"\b(?:for|get|make|register|find) (?:my |the |our )?{_PARENT_EN}"
    rf"|{_BIRTH_BN}(?:ের|এর)?\s*(?:জন্য|কর)"
    rf"|\b{_CORRECT_EN}|{_CORRECT_BN}|\bnames?\b|নাম|passport|পাসপোর্ট|\bnid\b|এনআইডি"
)


_IDENTITY_PAPERS = ("nid", "birth_registration")


_POLICE_VERIFICATION = _re(r"\b(?:police|sb) (?:verification|clearance|check|investigation)\b|(?:পুলিশ|এসবি)\s*(?:ভেরিফিকেশন|যাচাই|তদন্ত)")
# What a status line means belongs to the status tool.
_STATUS = _re(r"\bstatus\b|\bpending\b|\bcertificate\b|\bhow long\b|স্ট্যাটাস|অবস্থা|পেন্ডিং|সনদ|সার্টিফিকেট|কত\s*(?:দিন|সময়)")


_WHO_CAN_APPLY = _re(
    r"\bwho (?:can|may|should|is allowed to|must)\b.*\b(?:appl|regist|report)"
    r"|\bcan (?:i|a|an|my|someone|anyone)\b.*\b(?:appl|regist|report)"
    r"|(?:^|\s)(?:কে|কারা|কাকে)\s.*(?:কর|দি)|(?:কে|কারা)\s*(?:আবেদন|নিবন্ধন)"
)
_ENGLISH_COPY = _re(r"\b(?:in|into|to) english\b|\benglish (?:version|copy|certificate|birth|death)\b|ইংরেজি|ইংরেজী")
_CORRECTING = _re(rf"\b{_CORRECT_EN}|{_CORRECT_BN}|wrong|mistake|spelling|ভুল|বানান")
_HOW_OR_WHERE = _re(r"\bhow\b|\bwhere\b|\bonline\b|কীভাবে|কিভাবে|কোথায়|অনলাইন")
_OTHER_SERVICE = _re(r"passport|পাসপোর্ট|\bnid\b|এনআইডি|licen[cs]e|লাইসেন্স")


def _normalise(question: str) -> str:
    value = _nfc(question or "").casefold().replace("\u2019", "'")
    return value.translate(str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789"))


def _asks_attestation(value: str) -> bool:
    return bool(_ATTESTATION.search(value))


def _asks_correction_limit(value: str) -> bool:
    if _FEE.search(value) or _TIME_LIMIT.search(value):
        return False
    return any(pattern.search(value) for pattern in _CORRECTION_LIMIT)


def _asks_parents_registration(value: str) -> bool:
    if _FEE.search(value) or _PARENTS_OTHER.search(value) or not _REQUIRED.search(value):
        return False
    return any(pattern.search(value) for pattern in _PARENTS_RECORD)


def _asks_police_verification(value: str) -> bool:
    return bool(_POLICE_VERIFICATION.search(value) and _REQUIRED.search(value)) and not _STATUS.search(value)


def _asks_who_can_apply(value: str) -> bool:
    # "How can I register online?" asks for the steps, not for who may apply.
    return bool(_WHO_CAN_APPLY.search(value)) and not any(
        pattern.search(value) for pattern in (_FEE, _CORRECTING, _HOW_OR_WHERE)
    )


def _asks_english_copy(value: str) -> bool:
    # A spelling correction or a passport paper is a different question.
    return (
        bool(_ENGLISH_COPY.search(value))
        and not _OTHER_SERVICE.search(value)
        and not _CORRECTING.search(value)
    )


_MINIMUM_AGE = _re(
    r"\b(?:minimum age|age limit|how old|what age|age requirement)\b|\bage\b.*\b(?:need|requir)"
    r"|বয়স[\u0980-\u09ff]*\s+কত|কত\s+(?:বছর[\u0980-\u09ff]*\s+)?বয়স|(?:ন্যূনতম|সর্বনিম্ন)\s+বয়স|বয়সসীমা"
    # "Can a 15-year-old get one?" asks for the same rule.
    r"|\bcan\b.*\b\d{1,2}[\s-]*years?[\s-]*old\b|\b(?:under|below) 18\b"
    r"|\b\d{1,2}\s*বছর[\u0980-\u09ff]*\s*(?:বয়সে|বয়সী|হলে)[^।?]*(?:যায়|যাবে|পার)"
)
_VALIDITY = _re(
    r"\bvalidity\b|\bhow long\b.*\bvalid\b|\bhow many years\b.*\bvalid\b"
    r"|মেয়াদ[\u0980-\u09ff]*\s+কত|কত\s+(?:বছর[\u0980-\u09ff]*\s+)?মেয়াদ"
    # "Can my child get a 10-year passport?" asks who may choose it.
    r"|\b(?:can|who)\b.*\b(?:5|10|five|ten)[\s-]*years?\s+(?:valid\w*\s+)?(?:e-?\s?)?passport\b"
    r"|(?:5|10|পাঁচ|দশ)\s*বছর[\u0980-\u09ff]*\s*(?:মেয়াদ[\u0980-\u09ff]*\s*)?পাসপোর্ট[^।?]*(?:যায়|যাবে|পাব|পাবে|পার|কারা)"
)
_EXPIRED = _re(r"\bexpir|\bleft\b|\bremain|মেয়াদোত্তীর্ণ|মেয়াদ\s+শেষ|বাকি")


def _asks_minimum_age(value: str) -> bool:
    return bool(_MINIMUM_AGE.search(value)) and not _FEE.search(value) and not _CORRECTING.search(value)


def _asks_validity(value: str) -> bool:
    return bool(_VALIDITY.search(value)) and not _FEE.search(value) and not _EXPIRED.search(value)


_PASSPORT_DETAIL = _re(
    r"\b(?:names?|spelling|surname|(?:birth ?date|date of birth|dob)|father|mother|parents?|details?|information)\b"
    r"|নাম|বানান|জন্ম\s*তারিখ|পিতা|মাতা|বাবা|মায়ে|তথ্য"
)
# "Correct my passport" names no detail; "change my passport" may mean an MRP.
_PASSPORT_ERROR = _re(
    r"\b(?:correct\w*|mistakes?|errors?|typos?)\b.*\bpassport\b|\bpassport\b.*\b(?:correct\w*|mistakes?|errors?|typos?)\b"
    r"|পাসপোর্ট[\u0980-\u09ff]*\s*(?:তথ্য\s*)?(?:সংশোধন|ভুল)"
)
_FIXING = _re(
    r"\b(?:correct|chang|edit|amend|fix)\w*|\b(?:wrong|mistakes?|misspel\w*|typos?)\b"
    r"|সংশোধন|পরিবর্তন|বদল|ভুল|ঠিক\s*কর"
)
# These have their own rules, which the correction answer does not state.
_NOT_PASSPORT_CORRECTION = _re(
    r"\b(?:address|photo|picture|signature|office|appointment|lost|stolen|payment|challan|mrp|delivery|applied|submitted|form)\b"
    r"|ঠিকানা|ছবি|স্বাক্ষর|অফিস|অ্যাপয়েন্টমেন্ট|হারি|হারানো|চুরি|চালান|এমআরপি|ডেলিভারি|ফরম|জমা\s*দি"
)


def _asks_passport_correction(value: str) -> bool:
    return (
        bool(_PASSPORT_ERROR.search(value) or (_FIXING.search(value) and _PASSPORT_DETAIL.search(value)))
        and not any(pattern.search(value) for pattern in (_FEE, _STATUS, _NOT_PASSPORT_CORRECTION))
    )


_ABROAD = _re(
    r"\b(?:abroad|overseas|embassy|consulate|high commission|bangladesh mission|expat\w*|outside (?:of )?(?:bangladesh|the country))\b"
    r"|বিদেশ|প্রবাস|দূতাবাস|হাই\s*কমিশন|কনস্যুলেট|বাংলাদেশ মিশন|বাংলাদেশের বাইরে"
)
# "I want to travel abroad" is about the trip, not about where to apply.
_GOING_ABROAD = _re(
    r"\b(?:to (?:go|travel|study|work|move|fly)|going|travell?ing|moving|flying) (?:\w+ )?(?:abroad|overseas)\b"
    r"|বিদেশ(?:ে)?\s*(?:যে|যা|ভ্রমণ|পড়|গিয়ে কাজ)"
)


def _asks_from_abroad(value: str) -> bool:
    return bool(_ABROAD.search(value)) and not any(
        pattern.search(value) for pattern in (_GOING_ABROAD, _FEE, _STATUS)
    )


_LAND_RECORD = _re(r"\b(?:khatian|khatiyan|porcha|land records?|record of rights)\b|খতিয়ান|পর্চা|রেকর্ড")


def _asks_record_correction(value: str) -> bool:
    # The fee is asked for here too: the mutation fee would be a wrong answer.
    return bool(_LAND_RECORD.search(value) and _FIXING.search(value))


def _asks_payment(value: str) -> bool:
    return is_payment_question(value) and not asks_amount(value)


_MATCHERS: dict[str, Callable[[str], bool]] = {
    "correction_limit": _asks_correction_limit,
    "parents_registration": _asks_parents_registration,
    "attestation": _asks_attestation,
    "police_verification": _asks_police_verification,
    "apply_abroad": _asks_from_abroad,
    "who_can_apply": _asks_who_can_apply,
    "english_certificate": _asks_english_copy,
    "record_correction": _asks_record_correction,
    "minimum_age": _asks_minimum_age,
    "validity": _asks_validity,
    "correction": _asks_passport_correction,
    "payment": _asks_payment,
}


def _format(service: dict[str, Any], entry: dict[str, Any], language: str) -> dict[str, Any]:
    text = entry["answer_bn" if language == "bn" else "answer_en"]
    # An unverified entry is shown without a "verified" badge or citation date.
    verified = entry["verified"]
    return {
        "answer": text,
        "citations": [
            {
                "title": source["label_bn" if language == "bn" else "label_en"],
                "url": source["url"],
                "last_verified": entry["last_verified"],
                "quote_snippet": text[:300],
            }
            for source in entry["sources"]
        ] if verified else [],
        "grounded": verified,
        "answer_found": True,
        "retrieved_chunks": [],
        "generation_mode": "deterministic",
        "llm_provider": "none",
        "llm_model": None,
    }


def _not_published(service: dict[str, Any], language: str) -> dict[str, Any]:
    """The service's own fallback text: no official source states this."""
    return {
        "answer": service["fallback_bn" if language == "bn" else "fallback_en"],
        "citations": [],
        "grounded": False,
        "answer_found": False,
        "retrieved_chunks": [],
        "generation_mode": "not_found",
        "llm_provider": "none",
        "llm_model": None,
    }


def answer(question: str, service_id: str | None = None, language: str = "bn") -> dict[str, Any] | None:
    """Return the published direct answer the question asks for, or ``None``."""
    if is_explicitly_unsupported(question):
        return None
    named = detect_service(question)
    resolved = service_id or named
    if not resolved:
        return None
    try:
        service = loader.get_service(resolved)
    except (KeyError, RuntimeError):
        return None
    value = _normalise(question)
    entries = {entry["id"]: entry for entry in service.get("quick_answers", [])}
    for entry_id, matches in _MATCHERS.items():
        # A question naming another service must not get this service's rule.
        # An NID or birth certificate may still be a paper to attest here.
        if named and named != resolved and not (entry_id == "attestation" and named in _IDENTITY_PAPERS):
            continue
        if entry_id in entries and matches(value):
            return _format(service, entries[entry_id], "en" if language == "en" else "bn")
    # Without a published payment place, say so instead of letting retrieval
    # show an arbitrary fee entry. e-Passport channels have their own tool.
    if resolved != "epassport" and (not named or named == resolved) and _asks_payment(value):
        return _not_published(service, "en" if language == "en" else "bn")
    return None
