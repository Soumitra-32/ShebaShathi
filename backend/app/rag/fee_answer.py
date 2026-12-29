"""Deterministic answers for verified fee questions.

The copilot must never let a language model choose between a regular, express
and super-express fee tier: those strings are nearly identical in embedding
space and a wrong tier is a wrong amount. When the question names the published
parameters, this module calculates the answer from
``data/fee_schedules.json`` and returns a citation. Otherwise it either returns
``None`` (so normal retrieval can handle a non-amount question) or a
parameter-request clarification.
"""
from __future__ import annotations

import re
import unicodedata
from typing import Any

from ..engine import fee_schedules
from ..intake.engine import detect_service
from ..privacy import contains_sensitive_data
from .payment_answer import asks_where_to_pay
from .relevance import asks_duration, is_explicitly_unsupported, topic_text

_BN_DIGITS = str.maketrans("0123456789", "০১২৩৪৫৬৭৮৯")
_DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")

_AMOUNT_WORDS = (
    "fee", "fees", "cost", "price", "charge", "taka", "tk", "how much",
    "ফি", "টাকা", "মূল্য", "খরচ", "কত",
)
_NON_AMOUNT_PHRASES = (
    "payment channel", "pay the fee", "how to pay", "how do i pay", "how can i pay",
    "delivery time", "processing time", "verify", "check the fee", "check fee",
    "payment", "challan", "shurjopay",
    "পেমেন্ট", "পরিশোধ", "চ্যানেল", "সময়", "যাচাই", "চালান",
)


# "কত" also asks for an age, a size, a validity or a count, not only a price.
_MONEY_RE = re.compile(r"ফি|টাকা|মূল্য|খরচ|\b(?:fees?|cost|price|charge|taka|tk)\b")
_OTHER_QUANTITY_RE = re.compile(unicodedata.normalize(
    "NFC",
    r"(?:বয়স|মেয়াদ|মাপ|সাইজ|আকার|নম্বর|নাম্বার|স্কোর|ঠিকানা)[\u0980-\u09ff]*\s+কত"
    r"|কত\s*(?:বয়স|বড়|ছোট|কপি|বার(?![\u0980-\u09ff])|জন|টি(?![\u0980-\u09ff])|পাতা|পৃষ্ঠা|সাইজ|নম্বর|নাম্বার|মেয়াদ)",
))


def _asks_other_quantity(value: str) -> bool:
    value = unicodedata.normalize("NFC", value)
    return bool(_OTHER_QUANTITY_RE.search(value)) and not _MONEY_RE.search(value)


def _normalise(text: str) -> str:
    return text.translate(_DIGITS).casefold()


def _is_amount_question(question: str) -> bool:
    if asks_duration(question):
        return False
    value = topic_text(question)
    if not any(word in value for word in _AMOUNT_WORDS) or _asks_other_quantity(value):
        return False
    return not any(phrase in value for phrase in _NON_AMOUNT_PHRASES)


def _detect_service(question: str) -> str | None:
    """Resolve the service for an unscoped fee question.

    Reuses the intake router so every service with a verified fee schedule is
    covered. Unsupported licences and permits are rejected first: a task word
    such as "fee" must not make the selected service answer for them.
    """
    if is_explicitly_unsupported(question):
        return None
    return detect_service(question)


def _bn(value: int | str, language: str) -> str:
    text = str(value)
    return text.translate(_BN_DIGITS) if language == "bn" else text


def _citation(result: dict[str, Any], quote: str) -> dict[str, str]:
    return {
        "title": f"{result['service_label_en']} — verified fee schedule",
        "url": result["source_url"],
        "last_verified": result["last_verified"],
        "quote_snippet": quote[:300],
    }


def _published_parameter_label(service: dict[str, Any], parameter_id: str, is_bn: bool) -> str:
    """Label a missing option from the verified schedule, with its choices."""
    for parameter in service.get("parameters", []):
        if parameter["id"] != parameter_id:
            continue
        label = parameter.get("label_bn" if is_bn else "label_en") or parameter_id
        options = [
            option.get("label_bn" if is_bn else "label_en", "")
            for option in parameter.get("options", [])
        ]
        options = [option for option in options if option]
        return f"{label} ({'/'.join(options)})" if options else label
    return parameter_id


def _late_fee_hint(is_bn: bool) -> str:
    """The published late-renewal rule, from the fee schedule."""
    for parameter in fee_schedules.SERVICES["driving_licence"].get("parameters", []):
        if parameter["id"] == "years_late":
            return parameter.get("hint_bn" if is_bn else "hint_en", "")
    return ""


def _clarification(service_id: str, missing: list[str], language: str) -> dict[str, Any]:
    service = fee_schedules.SERVICES[service_id]
    is_bn = language == "bn"
    labels_bn = {
        "pages": "পৃষ্ঠা (৪৮/৬৪)",
        "validity_years": "মেয়াদ (৫/১০ বছর)",
        "delivery": "ডেলিভারি (সাধারণ/জরুরি/অতি জরুরি)",
        "service_type": "সেবার ধরন (লার্নার/স্মার্ট কার্ড/নবায়ন/ডুপ্লিকেট)",
        "learner_category": "কয়টি যানের ক্যাটাগরি (১/২)",
        "professional": "পেশাদার/অপেশাদার",
        "years_late": "মেয়াদ শেষ হওয়ার কত বছর পরে নবায়ন (যেমন ২ বছর দেরি)",
    }
    labels_en = {
        "pages": "pages (48/64)",
        "validity_years": "validity (5/10 years)",
        "delivery": "delivery (regular/express/super express)",
        "service_type": "service type (learner/smart card/renewal/duplicate)",
        "learner_category": "number of vehicle categories (1 or 2)",
        "professional": "professional/non-professional",
        "years_late": "how many years past expiry it is (for example, 2 years late)",
    }
    labels = labels_bn if is_bn else labels_en
    if service_id in ("epassport", "driving_licence"):
        resolved = [labels.get(item, item) for item in missing]
    else:
        resolved = [_published_parameter_label(service, item, is_bn) for item in missing]
    needed = ", ".join(resolved) or (
        "the missing fee option" if not is_bn else "প্রয়োজনীয় ফি অপশন"
    )
    answer = (
        f"সঠিক ফি বলতে {needed} জানতে হবে। প্রকাশিত ফি তালিকা: {service['source_url']} "
        f"(যাচাই: {service['last_verified']})।"
        if is_bn else
        f"To state the exact fee I need {needed}. Published fee schedule: {service['source_url']} "
        f"(verified {service['last_verified']})."
    )
    if "years_late" in missing:
        answer += " " + _late_fee_hint(is_bn)
    return {
        "answer": answer,
        "citations": [_citation({
            "service_label_en": service["label_en"],
            "source_url": service["source_url"],
            "last_verified": service["last_verified"],
        }, f"Missing parameters: {', '.join(missing)}. The official schedule lists the selectable values.")],
        "grounded": True,
        "answer_found": True,
        "retrieved_chunks": [],
        "generation_mode": "deterministic",
        "llm_provider": "none",
        "llm_model": None,
    }


_PERSON = r"(?:বাচ্চা|শিশু|সন্তান|ছেলে|মেয়ে|child|son|daughter|kid|baby|boy|girl)"
_AGE_RE = re.compile(
    r"\b\d{1,3}\s*[- ]?\s*(?:years?|yrs?)\s*[- ]?\s*old\b"
    r"|\b(?:aged?|age is|age of)\s*:?\s*\d{1,3}(?:\s*(?:years?|yrs?))?"
    r"|বয়স\s*(?:এখন\s*|মাত্র\s*)?[:-]?\s*\d{1,3}\s*(?:বছর|বৎসর)?"
    r"|\b\d{1,3}\s*(?:বছর|বৎসর)\s*(?:বয়স|বয়সী|বয়সের)"
    rf"|\b\d{{1,3}}\s*(?:বছরের|বৎসরের)\s*{_PERSON}"
    rf"|\b{_PERSON}\s*(?:is|হলো|হল)\s*\d{{1,3}}\s*(?:years?|yrs?|বছর)?"
)


def _epassport_selection(question: str) -> tuple[dict[str, str], list[str]]:
    value = _normalise(question)
    selection: dict[str, str] = {}
    missing: list[str] = []

    pages = re.search(r"\b(48|64)\b", value)
    if pages:
        selection["pages"] = pages.group(1)
    else:
        missing.append("pages")

    # "My 10-year-old son" or "বয়স ১০ বছর" is an age, not the validity.
    validity = re.search(
        r"\b(5|10)\s*[- ]?\s*(?:years?|yrs?|বছর|বৎসর)", _AGE_RE.sub(" ", value)
    )
    if validity:
        selection["validity_years"] = validity.group(1)
    else:
        missing.append("validity_years")

    # "জরুরি" and "অতি জরুরি" are the published Bangla names of the tiers.
    if any(term in value for term in ("super express", "super-express", "সুপার এক্সপ্রেস", "অতি জরুরি")):
        selection["delivery"] = "super_express"
    elif any(term in value for term in ("express", "এক্সপ্রেস", "জরুরি")):
        selection["delivery"] = "express"
    elif any(term in value for term in ("regular", "normal", "standard", "সাধারণ")):
        selection["delivery"] = "regular"
    else:
        missing.append("delivery")
    return selection, missing


_NUMBER_WORDS = {
    word: str(number)
    for number, words in enumerate((
        ("one", "এক"), ("two", "দুই"), ("three", "তিন"), ("four", "চার"), ("five", "পাঁচ"),
        ("six", "ছয়"), ("seven", "সাত"), ("eight", "আট"), ("nine", "নয়"), ("ten", "দশ"),
    ), start=1)
    for word in words
}
_NUMBER_WORD_RE = re.compile(rf"(?<!\S)({'|'.join(_NUMBER_WORDS)})(?=\s*(?:years?|বছর))")
_LATE_RE = re.compile(
    r"\b(?:late|overdue|expired?|expiry|lapsed)\b|দেরি|বিলম্ব|মেয়াদোত্তীর্ণ|মেয়াদ[^।?]{0,25}(?:শেষ|পার|পেরিয়ে|উত্তীর্ণ)"
)
_EXPIRED = r"(?:শেষ|মেয়াদ|পার|উত্তীর্ণ)"
_YEARS_LATE_RES = tuple(re.compile(pattern) for pattern in (
    r"(\d+)\s*years?\s*(?:late|overdue|(?:past|after|since)\s+(?:the\s+|its\s+)?expir\w+)",
    r"(?:late|overdue|lapsed|expired)\s*(?:by|for|about)?\s*(\d+)\s*years?\b(?!\s*(?:valid|licen))",
    r"(\d+)\s*বছর(?:ের)?\s*(?:দেরি|বিলম্ব)",
    rf"(\d+)\s*বছর\s*আগে(?:ই)?\s*{_EXPIRED}",
    r"মেয়াদ\s*শেষ\s*(?:হওয়ার|হবার|হয়েছে|হয়ে গেছে)\s*(\d+)\s*বছর",
))
_DAYS_LATE_RE = re.compile(r"(\d+)\s*(?:days?|দিন)")


def _years_late(value: str) -> tuple[str | None, bool]:
    """Return ``(years, unclear)`` for a renewal question.

    The late fee is charged per year, so a question that says the licence has
    expired without a usable number of years must be asked about, never priced
    as an on-time renewal.
    """
    if not _LATE_RE.search(value):
        return None, False
    value = _NUMBER_WORD_RE.sub(lambda match: _NUMBER_WORDS[match.group(1)], value)
    for pattern in _YEARS_LATE_RES:
        match = pattern.search(value)
        if match:
            return (match.group(1), False) if int(match.group(1)) <= 10 else (None, True)
    days = _DAYS_LATE_RE.search(value)
    if days and int(days.group(1)) <= 15:
        # Published rule: no extra fee within 15 days of expiry.
        return "0", False
    return None, True


def _driving_selection(question: str) -> tuple[dict[str, str], list[str]]:
    value = _normalise(question)
    selection: dict[str, str] = {}
    missing: list[str] = []

    if any(term in value for term in ("duplicate", "lost", "ডুপ্লিকেট", "হারানো", "হারিয়ে")):
        selection["service_type"] = "duplicate"
    elif any(term in value for term in ("renew", "renewal", "নবায়ন")):
        selection["service_type"] = "renewal"
    elif any(term in value for term in ("learner", "লার্নার", "শিক্ষানবিশ")):
        selection["service_type"] = "learner"
    elif any(term in value for term in ("smart card", "smart-card", "স্মার্ট কার্ড")):
        selection["service_type"] = "smart_card"
    else:
        missing.append("service_type")

    if selection.get("service_type") == "learner":
        # BRTA charges by how many vehicle categories are applied for.
        category = re.search(
            r"(?:category|ক্যাটাগরি)\s*([12])(?!\d)|(?<!\d)([12])\s*(?:টি|টা)?\s*(?:(?:vehicle )?categor|ক্যাটাগরি)",
            re.sub(r"(?:\btwo\b|দুই)(?=\s*(?:টি|টা)?\s*(?:vehicle )?(?:categor|ক্যাটাগরি))", "2",
                   re.sub(r"(?:\bone\b|এক)(?=\s*(?:টি|টা)?\s*(?:vehicle )?(?:categor|ক্যাটাগরি))", "1", value)),
        )
        if category:
            selection["learner_category"] = category.group(1) or category.group(2)
        else:
            missing.append("learner_category")
    elif selection.get("service_type") in ("smart_card", "renewal"):
        if any(term in value for term in ("non-professional", "non professional", "অপেশাদার")):
            selection["professional"] = "no"
        elif any(term in value for term in ("professional", "পেশাদার")):
            selection["professional"] = "yes"
        else:
            missing.append("professional")

    if selection.get("service_type") == "renewal":
        years, unclear = _years_late(value)
        if years is not None:
            selection["years_late"] = years
        elif unclear:
            missing.append("years_late")
    return selection, missing


def _time_window(value: str) -> str | None:
    """Map a registration-timing phrase to the published option value."""
    if re.search(r"within\s*45\s*days?", value) or "45 দিনের মধ্যে" in value or "45 দিনের ভিতরে" in value:
        return "within_45_days"
    if (
        re.search(r"(?:after|more than|over)\s*(?:5|five)\s*years?", value)
        or "5 বছরের পর" in value
        or "5 বছর পরে" in value
        or "5 বছরের বেশি" in value
    ):
        return "after_5_years"
    if (
        re.search(r"after\s*45", value)
        or re.search(r"45\s*days?\s*(?:later|after)", value)
        or re.search(r"up to\s*5\s*years?", value)
        or "45 দিনের পর" in value
        or "5 বছর পর্যন্ত" in value
    ):
        return "after_45_days_to_5_years"
    return None


_DIED_YEARS_AGO_RE = re.compile(
    r"(?:died|passed away|death was)\D{0,12}(\d{1,3})\s*years?\s*ago|(\d{1,3})\s*বছর\s*আগে\s*(?:মারা|মৃত্যু)"
)
_AGE_YEARS_RE = re.compile(
    r"\b(\d{1,3})\s*[- ]?\s*years?\s*[- ]?\s*old\b|\b(?:aged?|age is|age of)\s*:?\s*(\d{1,3})\s*years?"
    r"|বয়স\s*(?:এখন\s*)?[:-]?\s*(\d{1,3})\s*বছর|\b(\d{1,3})\s*বছর\s*(?:বয়স|বয়সী)"
)
_AGE_MONTHS_RE = re.compile(
    r"\b(\d{1,2})\s*[- ]?\s*months?\s*[- ]?\s*old\b|\b(?:aged?|age is|age of)\s*:?\s*(\d{1,2})\s*months?"
    r"|বয়স\s*(?:এখন\s*)?[:-]?\s*(\d{1,2})\s*মাস|\b(\d{1,2})\s*মাস\s*(?:বয়স|বয়সী)"
)


def _first_number(pattern: re.Pattern[str], value: str) -> int | None:
    match = pattern.search(value)
    return int(next(group for group in match.groups() if group)) if match else None


def _window_from_elapsed(years: int | None, months: int | None = None) -> str | None:
    """Map time since the birth or death to the published fee window.

    Five years and one month sit on a boundary, so they are asked about.
    """
    if years is not None:
        if years > 5:
            return "after_5_years"
        return "after_45_days_to_5_years" if 1 <= years < 5 else None
    if months is not None and 2 <= months < 60:
        return "after_45_days_to_5_years"
    return None


# The Election Commission charges more for a second and any later request.
_OCCASION_RES = tuple((occasion, re.compile(unicodedata.normalize("NFC", pattern))) for occasion, pattern in (
    ("first", r"\b(?:first|1st|never)\b|প্রথম|(?<!\d)1\s*ম"),
    ("second", r"\b(?:second|2nd)\b|দ্বিতীয়|(?<!\d)2\s*য়"),
    ("later", r"\b(?:third|3rd|fourth|4th|fifth|5th|later)\b|তৃতীয়|চতুর্থ|(?<!\d)3\s*য়|(?<!\d)4\s*র্থ"),
))


def _occasion(value: str) -> str | None:
    """Which request this is; ``None`` when unsaid or when several are named."""
    value = unicodedata.normalize("NFC", value)
    named = [occasion for occasion, pattern in _OCCASION_RES if pattern.search(value)]
    return named[0] if len(named) == 1 else None


def _nid_selection(question: str) -> dict[str, str]:
    value = _normalise(question)
    selection: dict[str, str] = {}
    if any(term in value for term in ("reissue", "re-issue", "duplicate", "lost", "damaged",
                                      "রিইস্যু", "রি-ইস্যু", "হারানো", "হারিয়ে", "ডুপ্লিকেট", "নষ্ট", "ভাঙা")):
        selection["request_type"] = "reissue"
        if any(term in value for term in ("urgent", "জরুরি")):
            selection["delivery"] = "urgent"
        elif any(term in value for term in ("regular", "normal", "সাধারণ")):
            selection["delivery"] = "regular"
    elif any(term in value for term in ("both", "উভয়")):
        selection["request_type"] = "both_correction"
    elif any(term in value for term in ("other information", "other info", "অন্যান্য")):
        selection["request_type"] = "other_correction"
    elif any(term in value for term in ("nid information", "nid info", "nid correction",
                                        "nid সংশোধন", "এনআইডি সংশোধন", "তথ্য সংশোধন")):
        selection["request_type"] = "nid_correction"
    occasion = _occasion(value)
    if occasion:
        selection["occasion"] = occasion
    return selection


# "Name" or "father" alone also appears in a new registration, so a correction
# fee is quoted only when the question says something is to be corrected.
_CORRECTION_RE = re.compile(r"correct|chang|wrong|mistake|\bfix|সংশোধন|ভুল|পরিবর্তন|বদল|ঠিক")


def _birth_selection(question: str) -> dict[str, str]:
    value = _normalise(question)
    selection: dict[str, str] = {}
    if any(term in value for term in ("duplicate", "another copy", "extra copy", "reprint",
                                      "নকল", "আরেক কপি", "নতুন কপি")):
        request = "duplicate_copy"
    elif _CORRECTION_RE.search(value) and any(
        term in value for term in ("birth date", "date of birth", "dob", "জন্ম তারিখ", "জন্মতারিখ")
    ):
        request = "birth_date_correction"
    else:
        request = _time_window(value)
        if request is None and _CORRECTION_RE.search(value) and any(
            term in value
            for term in ("name", "address", "parent", "father", "mother",
                         "পিতা", "মাতা", "বাবা", "মায়ের", "নাম", "ঠিকানা", "other information", "অন্যান্য")
        ):
            request = "other_info_correction"
        elif request is None and not _CORRECTION_RE.search(value):
            request = _window_from_elapsed(
                _first_number(_AGE_YEARS_RE, value), _first_number(_AGE_MONTHS_RE, value)
            )
    if request:
        selection["request_type"] = request
    return selection


def _death_selection(question: str) -> dict[str, str]:
    value = _normalise(question)
    selection: dict[str, str] = {}
    if any(term in value for term in ("duplicate", "another copy", "extra copy", "reprint",
                                      "নকল", "আরেক কপি", "নতুন কপি")):
        request = "duplicate_copy"
    else:
        request = _time_window(value)
        if request is None and _CORRECTION_RE.search(value):
            request = "other_info_correction"
        elif request is None:
            request = _window_from_elapsed(_first_number(_DIED_YEARS_AGO_RE, value))
    if request:
        selection["request_type"] = request
    return selection


def _land_selection(question: str) -> dict[str, str]:
    value = _normalise(question)
    if any(term in value for term in ("review", "appeal", "রিভিউ", "আপিল", "পুনর্বিচার")):
        return {"request_type": "review"}
    if any(term in value for term in ("mutation", "namjari", "নামজারি", "মিউটেশন",
                                      "new", "নতুন")):
        return {"request_type": "mutation"}
    return {}


_GENERIC_SELECTORS = {
    "nid": _nid_selection,
    "birth_registration": _birth_selection,
    "death_registration": _death_selection,
    "land_mutation": _land_selection,
}


def _applicable_parameters(service: dict[str, Any], selection: dict[str, str]) -> list[dict[str, Any]]:
    """Parameters that apply to the current selection, in declared order."""
    result: list[dict[str, Any]] = []
    seen: set[str] = set()
    for parameter in service.get("parameters", []):
        conditions = parameter.get("applies_when") or {}
        if any(str(selection.get(key, "")) != str(value) for key, value in conditions.items()):
            continue
        parameter_id = parameter["id"]
        if parameter_id in seen:
            continue
        seen.add(parameter_id)
        result.append(parameter)
    return result


def _missing_parameters(service: dict[str, Any], selection: dict[str, str]) -> list[str]:
    """Select options the published schedule needs but the question omitted."""
    missing: list[str] = []
    for parameter in _applicable_parameters(service, selection):
        parameter_id = parameter["id"]
        value = selection.get(parameter_id)
        if value not in (None, ""):
            continue
        if parameter.get("default") is not None:
            continue
        if parameter.get("type") == "select":
            missing.append(parameter_id)
    return missing


def _generic_selection(service_id: str, question: str) -> dict[str, str]:
    selector = _GENERIC_SELECTORS.get(service_id)
    if selector is None:
        return {}
    return selector(question)


def _delivery_label(value: str, language: str) -> str:
    labels = {
        "regular": ("সাধারণ", "regular"),
        "express": ("জরুরি", "express"),
        "super_express": ("অতি জরুরি", "super express"),
    }
    return labels[value][0 if language == "bn" else 1]


def _generic_description(service_id: str, selection: dict[str, str], language: str) -> str:
    """Describe a selection with the published option labels, in data order."""
    service = fee_schedules.SERVICES.get(service_id, {})
    is_bn = language == "bn"
    labels: dict[tuple[str, str], str] = {}
    for parameter in service.get("parameters", []):
        for option in parameter.get("options", []):
            labels[(parameter["id"], str(option["value"]))] = option["label_bn" if is_bn else "label_en"]
    parts = []
    for parameter_id, value in selection.items():
        parts.append(labels.get((parameter_id, str(value)), f"{parameter_id}: {value}"))
    return ", ".join(parts) or service.get("label_bn" if is_bn else "label_en", service_id)


def _format(service_id: str, selection: dict[str, str], result: dict[str, Any], language: str) -> dict[str, Any]:
    is_bn = language == "bn"
    if service_id == "epassport":
        description = (
            f"{_bn(selection['pages'], language)} পৃষ্ঠা, {_bn(selection['validity_years'], language)} বছর মেয়াদ, "
            f"{_delivery_label(selection['delivery'], language)} ডেলিভারি"
            if is_bn else
            f"{selection['pages']}-page, {selection['validity_years']}-year, "
            f"{_delivery_label(selection['delivery'], language)} delivery"
        )
    elif service_id == "driving_licence":
        type_labels = {
            "learner": ("লার্নার", "learner"),
            "smart_card": ("স্মার্ট কার্ড", "smart card"),
            "renewal": ("নবায়ন", "renewal"),
            "duplicate": ("ডুপ্লিকেট", "duplicate"),
        }
        service_type = selection["service_type"]
        type_label = type_labels[service_type][0 if is_bn else 1]
        description = type_label
        if selection.get("professional"):
            if is_bn:
                description += " (" + ("পেশাদার" if selection["professional"] == "yes" else "অপেশাদার") + ")"
            else:
                description += " (" + ("professional" if selection["professional"] == "yes" else "non-professional") + ")"
        if selection.get("learner_category"):
            count = selection["learner_category"]
            description += (
                f" ({_bn(count, language)}টি ক্যাটাগরি)" if is_bn
                else f" ({count} vehicle categor{'y' if count == '1' else 'ies'})"
            )
    else:
        description = _generic_description(service_id, selection, language)

    components = "; ".join(
        f"{part['label_bn']} {_bn(part['amount'], language)} টাকা"
        if is_bn else
        f"{part['label_en']} {part['amount']} BDT"
        for part in result["components"]
    )
    scope = result.get("scope_note_bn" if is_bn else "scope_note_en", "")
    if selection.get("service_type") == "renewal" and "years_late" not in selection:
        # Nothing was said about expiry, so state when the total goes up.
        scope = f"{_late_fee_hint(is_bn)} {scope}"
    answer = (
        f"{description}-এর প্রকাশিত মোট ফি {_bn(result['total'], language)} টাকা। "
        f"{components}। {scope} সূত্র: {result['source_url']} (যাচাই: {result['last_verified']})।"
        if is_bn else
        f"The published total for {description} is {result['total']} BDT. "
        f"{components}. {scope} Source: {result['source_url']} (verified {result['last_verified']})."
    )
    quote = (
        f"Rule {result['rule_id']}: total {result['total']} BDT. "
        f"Components: " + "; ".join(f"{part['label_en']} {part['amount']} BDT" for part in result["components"])
    )
    return {
        "answer": answer,
        "citations": [_citation(result, quote)],
        "grounded": True,
        "answer_found": True,
        "retrieved_chunks": [],
        "generation_mode": "deterministic",
        "llm_provider": "none",
        "llm_model": None,
    }


# The land tax (khajna) is a different payment from the mutation fee.
_LAND_TAX_RE = re.compile(r"\b(?:tax|khajna)\b|খাজনা|উন্নয়ন\s*কর|ভূমি\s*কর")


# "How long is it valid?" and police or office times are other questions.
_NOT_DELIVERY_RE = re.compile(r"valid|expir|police|clearance|office|queue|মেয়াদ|পুলিশ|ভেরিফিকেশন|ক্লিয়ারেন্স|অফিস|বছর")


def _delivery_times(question: str, language: str) -> dict[str, Any] | None:
    """The published delivery time of each tier, from the fee schedule."""
    if _NOT_DELIVERY_RE.search(question.casefold()):
        return None
    is_bn = language == "bn"
    service = fee_schedules.SERVICES["epassport"]
    notes = {
        rule["selection"]["delivery"]: rule["notes_bn" if is_bn else "notes_en"]
        for rule in service["fee_rules"]
    }
    asked = _epassport_selection(question)[0].get("delivery")
    lines = [
        notes[tier] for tier in ("regular", "express", "super_express")
        if tier in notes and asked in (None, tier)
    ]
    if not lines:
        return None
    text = " ".join(lines)
    source = (
        f"সূত্র: {service['source_url']} (যাচাই: {service['last_verified']})।" if is_bn else
        f"Source: {service['source_url']} (verified {service['last_verified']})."
    )
    return {
        "answer": f"{'প্রকাশিত ডেলিভারির সময়' if is_bn else 'Published delivery times'}: {text} {source}",
        "citations": [_citation({
            "service_label_en": service["label_en"],
            "source_url": service["source_url"],
            "last_verified": service["last_verified"],
        }, text)],
        "grounded": True,
        "answer_found": True,
        "retrieved_chunks": [],
        "generation_mode": "deterministic",
        "llm_provider": "none",
        "llm_model": None,
    }


def _is_verification_question(question: str) -> bool:
    # topic_text keeps "ফি" only as a fee word; "পরীক্ষা" alone is a driving test.
    value = topic_text(question)
    if not any(term in value for term in ("verify", "check", "confirm", "যাচাই", "পরীক্ষা")):
        return False
    return any(
        term in value
        for term in ("fee", "cost", "price", "taka", "ফি", "টাকা", "খরচ")
    )


def _verification(service_id: str, language: str) -> dict[str, Any]:
    service = fee_schedules.SERVICES[service_id]
    is_bn = language == "bn"
    scope = service.get("scope_note_bn" if is_bn else "scope_note_en", "")
    citation = _citation(
        {
            "service_label_en": service["label_en"],
            "source_url": service["source_url"],
            "last_verified": service["last_verified"],
        },
        f"Verify the current fee at {service['source_url']}. Last verified {service['last_verified']}. {scope}",
    )
    answer = (
        f"বর্তমান ফি অফিসিয়াল পেজে যাচাই করুন: {service['source_url']} "
        f"(যাচাই: {service['last_verified']})। {scope}"
        if is_bn else
        f"Verify the current fee on the official page: {service['source_url']} "
        f"(verified {service['last_verified']}). {scope}"
    )
    return {
        "answer": answer,
        "citations": [citation],
        "grounded": True,
        "answer_found": True,
        "retrieved_chunks": [],
        "generation_mode": "deterministic",
        "llm_provider": "none",
        "llm_model": None,
    }


def answer(question: str, service_id: str | None = None, language: str = "bn") -> dict[str, Any] | None:
    """Return a deterministic fee answer, clarification, or ``None``.

    ``None`` means the question is not an amount question or has no verified
    schedule; the caller should continue with normal retrieval.
    """
    if contains_sensitive_data(question):
        # A message shaped like identity data goes to the screening path, which
        # answers locally with a privacy note. Never build a fee answer keyed
        # off an identifier-looking question.
        return None
    service_id = service_id or _detect_service(question)
    if is_explicitly_unsupported(question):
        return None
    if service_id not in fee_schedules.SERVICES:
        return None
    if service_id == "land_mutation" and _LAND_TAX_RE.search(question.casefold()):
        return None
    if _is_verification_question(question):
        return _verification(service_id, language)
    if service_id == "epassport" and asks_duration(question):
        return _delivery_times(question, language)
    if not _is_amount_question(question):
        return None
    if asks_where_to_pay(question):
        return None
    selection, missing = _select(service_id, question)
    return _answer_selection(service_id, selection, missing, language)


def _select(service_id: str, question: str) -> tuple[dict[str, str], list[str]]:
    """Read the fee options a question states, and list the ones it omits."""
    if service_id == "epassport":
        return _epassport_selection(question)
    if service_id == "driving_licence":
        return _driving_selection(question)
    selection = _generic_selection(service_id, question)
    return selection, _missing_parameters(fee_schedules.SERVICES[service_id], selection)


# A reply such as "express" or "professional" is read in the light of the type
# chosen earlier in the conversation.
_TYPE_KEYS = ("service_type", "request_type")
_TYPE_WORDS = {
    "renewal": "renewal", "learner": "learner", "smart_card": "smart card",
    "duplicate": "duplicate", "reissue": "reissue",
}
# These words turn a short message into a question of its own.
_OTHER_QUESTION_RE = re.compile(
    r"\bhow (?!much)|\b(?:documents?|papers?|steps?|where|why|when|who|photos?|status)\b"
    r"|কীভাবে|কিভাবে|কাগজ|নথি|ধাপ|কোথায়|কেন|কখন|ছবি|অবস্থা|কী কী|কি কি|কী করব|কি করব"
)
_MAX_REPLY_WORDS = 10


def _bare_reply(reply: str, missing: list[str]) -> dict[str, str]:
    """Read "10 years" or "2" as the answer to the option just asked for."""
    value = _normalise(reply)
    for word, number in _NUMBER_WORDS.items():
        value = re.sub(rf"(?<!\S){word}(?=\s|টি|টা|$)", number, value)
    match = re.fullmatch(r"\D{0,12}(\d{1,2})\D{0,15}", value)
    if not match:
        return {}
    number = match.group(1)
    if "years_late" in missing and re.search(r"year|বছর", value) and int(number) <= 10:
        return {"years_late": number}
    if "validity_years" in missing and number in ("5", "10"):
        return {"validity_years": number}
    if "learner_category" in missing and number in ("1", "2"):
        return {"learner_category": number}
    return {}


def _merge_reply(
    service_id: str, selection: dict[str, str], missing: list[str], reply: str
) -> tuple[dict[str, str], list[str]] | None:
    """Add a reply to earlier options; ``None`` when it states no option."""
    stated, stated_missing = _select(service_id, reply)
    type_key = next((key for key in _TYPE_KEYS if key in selection), None)
    if type_key and type_key not in stated:
        prefix = _TYPE_WORDS.get(selection[type_key])
        if prefix:
            stated, stated_missing = _select(service_id, f"{prefix} {reply}")
            stated.pop(type_key, None)
    if not stated:
        stated = _bare_reply(reply, missing)
    unclear_late = "years_late" in stated_missing
    if not stated and not unclear_late:
        return None
    if type_key and stated.get(type_key, selection[type_key]) != selection[type_key]:
        # Another kind of application: its options are not carried over.
        merged = dict(stated)
    else:
        merged = {**selection, **stated}
    needed = _still_missing(service_id, merged)
    if "years_late" not in merged and ("years_late" in missing or unclear_late):
        needed.append("years_late")
    return merged, needed


def _still_missing(service_id: str, selection: dict[str, str]) -> list[str]:
    return _missing_parameters(fee_schedules.SERVICES[service_id], selection)


def follow_up(
    question: str, earlier: list[str], service_id: str | None, language: str = "bn"
) -> dict[str, Any] | None:
    """Answer a reply that completes or changes an earlier fee question.

    ``earlier`` holds the user's previous messages, oldest first. Only messages
    that state a published fee option are combined; anything else ends the
    chain, so an old question is never revived by an unrelated message.
    """
    if service_id not in fee_schedules.SERVICES or not earlier:
        return None
    if len(question.split()) > _MAX_REPLY_WORDS or _OTHER_QUESTION_RE.search(topic_text(question)):
        return None
    replies = [question]
    base = None
    for message in reversed(earlier):
        if contains_sensitive_data(message) or is_explicitly_unsupported(message):
            return None
        if detect_service(message) not in (None, service_id):
            return None
        if _is_amount_question(message) and not asks_where_to_pay(message):
            base = message
            break
        replies.append(message)
    if base is None or any(
        contains_sensitive_data(reply) or is_explicitly_unsupported(reply) or asks_duration(reply)
        or asks_where_to_pay(reply)
        for reply in replies
    ):
        return None
    selection, missing = _select(service_id, base)
    for reply in reversed(replies):
        merged = _merge_reply(service_id, selection, missing, reply)
        if merged is None:
            return None
        selection, missing = merged
    return _answer_selection(service_id, selection, missing, language)


def _answer_selection(
    service_id: str, selection: dict[str, str], missing: list[str], language: str
) -> dict[str, Any] | None:
    if missing:
        return _clarification(service_id, missing, language)
    try:
        result = fee_schedules.calculate(service_id, selection)
    except ValueError:
        # The Commission lists no combined price for repeated corrections of
        # both kinds, so point to the list instead of quoting an amount.
        return _verification(service_id, language) if service_id == "nid" else None
    return _format(service_id, selection, result, language)
