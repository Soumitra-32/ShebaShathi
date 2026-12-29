"""Short replies in the chat complete the question before them, and only that one."""

import pytest

from app.intake.engine import other_service_asked_for
from app.rag import chat, documents_answer, fee_answer

PASSPORT_EN = "What is the passport fee?"
PASSPORT_BN = "পাসপোর্টের ফি কত?"
RENEWAL_BN = "ড্রাইভিং লাইসেন্স নবায়নের ফি কত?"


@pytest.mark.parametrize("earlier,reply,service_id,language,total", [
    ([PASSPORT_BN], "৪৮ পাতা, ১০ বছর, সাধারণ", "epassport", "bn", "৫৭৫০"),
    ([PASSPORT_BN, "৪৮ পাতা", "১০ বছর"], "জরুরি", "epassport", "bn", "৮০৫০"),
    ([PASSPORT_EN], "64 pages 5 years express", "epassport", "en", "8625"),
    ([PASSPORT_EN, "48 pages, 10 years, regular"], "and for express?", "epassport", "en", "8050"),
    ([RENEWAL_BN], "পেশাদার", "driving_licence", "bn", "২৪৮৭"),
    ([RENEWAL_BN, "পেশাদার"], "২ বছর দেরি হয়েছে", "driving_licence", "bn", "৩৫২৩"),
    (["Driving licence renewal fee, it expired", "professional"], "3 years late", "driving_licence", "en", "4041"),
    (["এনআইডি রিইস্যু ফি কত?", "জরুরি"], "প্রথমবার", "nid", "bn", "৩৪৫"),
    (["NID correction fee?"], "second", "nid", "en", "345"),
])
def test_reply_completes_the_fee_question(earlier, reply, service_id, language, total):
    result = fee_answer.follow_up(reply, earlier, service_id, language)
    assert result and total in result["answer"]


def test_a_partial_reply_asks_only_for_what_is_still_missing():
    result = fee_answer.follow_up("48 pages", [PASSPORT_EN], "epassport", "en")
    assert "I need validity" in result["answer"]
    assert "BDT" not in result["answer"]


@pytest.mark.parametrize("reply", [
    "What documents do I need?", "How do I apply?", "কী কী কাগজ লাগবে?", "Where do I pay?",
    "How long does express take?", "Thanks", "ঠিক আছে", "My name is wrong",
    "I am 10 years old and want to know what happens after the interview is over",
])
def test_other_messages_are_not_read_as_fee_replies(reply):
    assert fee_answer.follow_up(reply, [PASSPORT_EN], "epassport", "en") is None


def test_an_unrelated_message_ends_the_chain():
    earlier = [PASSPORT_EN, "What documents do I need?"]
    assert fee_answer.follow_up("express", earlier, "epassport", "en") is None


def test_reply_never_crosses_services_or_starts_from_nothing():
    assert fee_answer.follow_up("express", ["What is the NID reissue fee?"], "epassport", "en") is None
    assert fee_answer.follow_up("express", [], "epassport", "en") is None
    assert fee_answer.follow_up("express", [PASSPORT_EN], None, "en") is None


@pytest.mark.parametrize("reply", ["1234567890", "NID 1990123456789", "১২৩৪৫৬৭৮৯০১২৩"])
def test_identity_numbers_are_never_used_as_a_reply(reply):
    assert fee_answer.follow_up(reply, [PASSPORT_EN], "epassport", "en") is None


def test_document_reply_names_the_application_type():
    result = documents_answer.follow_up(
        "It is a renewal", ["What documents do I need for a passport?"], "epassport", "en")
    assert "Renewal" in result["answer"]
    for reply in ("How do I renew?", "renewal fee", "Thanks"):
        assert documents_answer.follow_up(
            reply, ["What documents do I need for a passport?"], "epassport", "en") is None


@pytest.mark.parametrize("question,selected,expected", [
    ("ড্রাইভিং লাইসেন্সের ফি কত?", "epassport", "driving_licence"),
    ("What is the NID correction fee?", "epassport", "nid"),
    ("Do I need an NID?", "epassport", None),
    ("জন্ম নিবন্ধন লাগবে?", "epassport", None),
    ("What is the passport fee?", "epassport", None),
    ("What is the fee?", "epassport", None),
])
def test_a_clearly_named_service_replaces_the_selected_one(question, selected, expected):
    assert other_service_asked_for(question, selected) == expected


def test_chat_uses_the_reply_and_keeps_the_safety_screen_first():
    history = [{"role": "user", "content": PASSPORT_EN}, {"role": "assistant", "content": "I need pages"}]
    result = chat.respond("48 pages, 10 years, express", history, "en", "epassport")
    assert result["generation_mode"] == "deterministic" and "8050" in result["answer"]
    assert result["citations"]


def _users(*messages):
    return [{"role": "user", "content": message} for message in messages]


def test_a_long_exchange_keeps_its_service():
    history = _users("৪৮ পাতা", "১০ বছর", "জরুরি")
    result = chat.respond("কী কী কাগজ লাগবে?", history, "bn", None, "epassport")
    assert result["service_id"] == "epassport" and result["generation_mode"] == "deterministic"


@pytest.mark.parametrize("question,history,hint,expected", [
    ("What is the NID correction fee?", _users("ok"), "epassport", "nid"),
    ("What is the fee?", _users("How do I renew my driving licence?"), "epassport", "driving_licence"),
    ("What is the fee?", [], "epassport", None),
    ("What is the fee?", _users("ok"), "no_such_service", None),
])
def test_the_last_service_is_only_a_hint(question, history, hint, expected):
    assert chat._resolve_service(question, history, None, hint) == expected


def test_an_unsupported_service_is_refused_even_with_a_hint():
    result = chat.respond("What is the trade licence fee?", _users("ok"), "en", None, "epassport")
    assert result["grounded"] is False and not result["citations"]
