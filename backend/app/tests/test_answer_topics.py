"""An answer must be about the point of the question, not only its service."""

import pytest

from app.intake.engine import correction_not_covered, detect_service, detect_task
from app.rag import documents_answer, fee_answer, process_answer, quick_answer, status_answer
from app.rag.extractive import supported_excerpt


def _chunk(service_id, section, text, score=0.99):
    return {"text": text, "score": score, "metadata": {"service_id": service_id, "section": section}}


@pytest.mark.parametrize("question", [
    "ড্রাইভিং লাইসেন্স করতে বয়স কত লাগে?", "লার্নার লাইসেন্সের মেয়াদ কত?", "পাসপোর্টের ছবির মাপ কত?",
    "পাসপোর্টের ছবি কত কপি লাগে?", "পাসপোর্ট কত পাতা হয়?",
])
def test_koto_about_something_else_is_not_a_fee_question(question):
    assert fee_answer.answer(question, None, "bn") is None


@pytest.mark.parametrize("question", [
    "পাসপোর্ট কত?", "১০ বছর মেয়াদি পাসপোর্ট কত?", "পাসপোর্ট কত টাকা?", "মেয়াদ ১০ বছর হলে পাসপোর্টের ফি কত?",
])
def test_koto_about_a_price_still_is(question):
    assert fee_answer.answer(question, None, "bn") is not None


@pytest.mark.parametrize("question,service_id,entry_text", [
    ("ড্রাইভিং লাইসেন্স করতে বয়স কত লাগে?", "driving_licence", "২১ বছর"),
    ("পাসপোর্টের মেয়াদ কত বছর?", "epassport", "১০ বছর"),
    ("এনআইডি করতে বয়স কত লাগে?", "nid", "১৬ বছর"),
])
def test_age_and_validity_have_direct_sourced_answers(question, service_id, entry_text):
    result = quick_answer.answer(question, service_id, "bn")
    assert entry_text in result["answer"] and result["citations"]


@pytest.mark.parametrize("question,service_id", [
    ("My passport expired, how long is it valid for renewal?", "epassport"),
    ("What is the fee for 10 years validity?", "epassport"),
])
def test_age_and_validity_answers_stay_in_their_lane(question, service_id):
    assert quick_answer.answer(question, service_id, "en") is None


@pytest.mark.parametrize("question,service_id", [
    ("নামজারির খতিয়ানে ভুল সংশোধন করব কীভাবে?", "land_mutation"),
    ("How do I correct my name in my passport?", "epassport"),
    ("ড্রাইভিং লাইসেন্সে নাম ভুল, কী করব?", "driving_licence"),
])
def test_a_correction_without_a_published_task_gets_no_steps_or_papers(question, service_id):
    assert correction_not_covered(question, service_id)
    assert process_answer.answer(question, service_id, "bn") is None
    assert documents_answer.answer(question + " কাগজ", service_id, "bn") is None


def test_published_corrections_and_ordinary_wording_are_unaffected():
    assert not correction_not_covered("জন্ম নিবন্ধনে নাম ভুল, কী করব?", "birth_registration")
    assert not correction_not_covered("What are the correct documents for a passport?", "epassport")
    assert process_answer.answer("জন্ম নিবন্ধনে নাম ভুল, কী করব?", "birth_registration", "bn")


@pytest.mark.parametrize("question,passage", [
    ("পাসপোর্টে নাম ভুল, কী করব?", "ধাপ: পোর্টালে আবেদন পূরণ করুন।"),
    ("Can I apply for a passport from abroad?", "Steps: apply for a passport on the portal."),
    ("Can I change my passport appointment?", "Steps: apply for a passport on the portal."),
    ("passport application tracking", "Steps: apply for a passport on the portal."),
])
def test_a_passage_missing_the_point_is_not_shown(question, passage):
    assert supported_excerpt(question, [_chunk("epassport", "process", passage)]) is None


def test_a_passage_covering_the_point_is_shown():
    passage = "Applications made at missions abroad use a passport form."
    chunk = _chunk("epassport", "process", passage)
    assert supported_excerpt("Can I apply for a passport from abroad?", [chunk]) is chunk


def test_a_fee_row_answers_only_fee_like_questions():
    row = _chunk("driving_licence", "fees", "Smart-card licence test. Total: 2832 BDT.")
    assert supported_excerpt("Which test does the smart card licence need?", [row]) is None
    assert supported_excerpt("What does the smart card licence test cost?", [row]) is row


@pytest.mark.parametrize("question", [
    "My baby was born last week, how do I register?", "আমার বাচ্চার নিবন্ধন করব কীভাবে?",
])
def test_registering_a_baby_is_birth_registration(question):
    assert detect_service(question) == "birth_registration"


def test_other_services_for_a_child_are_not_birth_registration():
    assert detect_service("Passport for my child") == "epassport"
    assert detect_service("I want to register my company") is None


def test_two_birth_registrations_mean_cancelling_one():
    assert detect_task("আমার দুইটা জন্ম নিবন্ধন, কী করব?", "birth_registration") == "cancellation"


@pytest.mark.parametrize("question,language", [
    ("How can I track my e-passport application?", "en"), ("পাসপোর্ট আবেদন ট্র্যাক করব কীভাবে?", "bn"),
])
def test_tracking_a_passport_opens_the_official_status_page(question, language):
    result = status_answer.answer(question, "epassport", language)
    assert "epassport.gov.bd/authorization/application-status" in result["answer"]
