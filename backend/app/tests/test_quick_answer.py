"""Direct answers for short rule questions, and the questions they must not take."""
import copy

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.rag import fee_answer, process_answer, quick_answer, retriever
from app.services import loader

client = TestClient(app)


def _entry(service_id, entry_id):
    return next(item for item in loader.get_service(service_id)["quick_answers"] if item["id"] == entry_id)


MATCHES = [
    ("Can I pay the driving licence fee at a bank counter?", "driving_licence", "payment"),
    ("Where do I pay the licence fee?", "driving_licence", "payment"),
    ("Is there an online payment option?", "driving_licence", "payment"),
    ("লাইসেন্সের ফি ব্যাংকে দেওয়া যাবে?", "driving_licence", "payment"),
    ("লার্নার লাইসেন্সের ফি কি বিকাশে দেয়া যায়?", "driving_licence", "payment"),
    ("Can I pay the land mutation fee at a bank?", "land_mutation", "payment"),
    ("Do passport documents need attestation?", "epassport", "attestation"),
    ("Do I have to attest my papers?", "epassport", "attestation"),
    ("পাসপোর্টের কাগজ সত্যায়িত করতে হবে?", "epassport", "attestation"),
    ("Do I need police verification to renew my passport?", "epassport", "police_verification"),
    ("পাসপোর্ট নবায়নে পুলিশ ভেরিফিকেশন লাগে?", "epassport", "police_verification"),
    ("মৃত্যু নিবন্ধন কে করতে পারে?", "death_registration", "who_can_apply"),
    ("Who can apply for death registration?", "death_registration", "who_can_apply"),
    ("Can my cousin register a death?", "death_registration", "who_can_apply"),
    ("জন্ম নিবন্ধন ইংরেজি করতে কী করব?", "birth_registration", "english_certificate"),
    ("How do I get my birth certificate in English?", "birth_registration", "english_certificate"),
    ("Can I get a death certificate in English?", "death_registration", "english_certificate"),
    ("Is an attested NID copy needed for licence renewal?", "driving_licence", "attestation"),
    ("Do I need my parents' birth registration for a new birth registration?", "birth_registration", "parents_registration"),
    ("Is my father's birth certificate required?", "birth_registration", "parents_registration"),
    ("My parents don't have birth registration, can I register my baby?", "birth_registration", "parents_registration"),
    ("বাবা-মায়ের জন্ম নিবন্ধন লাগবে?", "birth_registration", "parents_registration"),
    ("পিতা ও মাতার জন্ম নিবন্ধন ছাড়া আবেদন করা যাবে?", "birth_registration", "parents_registration"),
    ("How many times can I correct a birth certificate?", "birth_registration", "correction_limit"),
    ("Is there a limit on corrections?", "birth_registration", "correction_limit"),
    ("Can I change my birth registration twice?", "birth_registration", "correction_limit"),
    ("কতবার জন্ম নিবন্ধন সংশোধন করা যায়?", "birth_registration", "correction_limit"),
    ("জন্ম নিবন্ধন সর্বোচ্চ কত বার সংশোধন করা যায়?", "birth_registration", "correction_limit"),
    ("My name is wrong in my passport, how do I fix it?", "epassport", "correction"),
    ("পাসপোর্টের জন্ম তারিখ সংশোধন করব কীভাবে?", "epassport", "correction"),
    ("How do I correct my passport?", "epassport", "correction"),
    ("Do I need police verification to change my name in my passport?", "epassport", "police_verification"),
    ("Can I apply for a passport from abroad?", "epassport", "apply_abroad"),
    ("I work abroad. How do I renew my passport at the embassy?", "epassport", "apply_abroad"),
    ("আমি প্রবাসী, পাসপোর্ট নবায়ন করব কীভাবে?", "epassport", "apply_abroad"),
    ("Can my child get a 10-year passport?", "epassport", "validity"),
    ("বাচ্চার জন্য ১০ বছরের পাসপোর্ট করা যাবে?", "epassport", "validity"),
    ("How do I correct a khatian?", "land_mutation", "record_correction"),
    ("খতিয়ানে নাম ভুল আছে, কী করব?", "land_mutation", "record_correction"),
    # The mutation fee must not be shown as the price of a record correction.
    ("What is the fee to correct a land record?", "land_mutation", "record_correction"),
    ("What is the minimum age for an NID?", "nid", "minimum_age"),
    ("Can a 15 year old get an NID?", "nid", "minimum_age"),
    ("১৬ বছর বয়সে এনআইডি করা যাবে?", "nid", "minimum_age"),
]


@pytest.mark.parametrize("question,service_id,entry_id", MATCHES)
def test_question_gets_its_published_answer_in_both_languages(question, service_id, entry_id):
    entry = _entry(service_id, entry_id)
    for language, key in (("bn", "answer_bn"), ("en", "answer_en")):
        result = quick_answer.answer(question, service_id, language)
        assert result is not None, question
        assert result["answer"] == entry[key]


@pytest.mark.parametrize("question,service_id", [
    # Amounts, documents and steps stay with their own tools.
    ("How much is the learner licence fee at the bank?", "driving_licence"),
    ("ব্যাংকে লাইসেন্স নবায়নের ফি কত টাকা দিতে হবে?", "driving_licence"),
    ("What is the fee to pay online for a learner licence?", "driving_licence"),
    ("Which papers are required for payment?", "driving_licence"),
    ("How do I renew a driving licence?", "driving_licence"),
    # Registering a parent, or correcting a name, is a different question.
    ("What do I need for my mother's birth registration?", "birth_registration"),
    ("মায়ের জন্ম নিবন্ধনের জন্য কী লাগে?", "birth_registration"),
    ("How do I correct my father's name in my birth registration?", "birth_registration"),
    ("What is needed for birth registration?", "birth_registration"),
    # A deadline, a fee or a duplicate record is not a correction limit.
    ("Is there a time limit for correcting a birth certificate?", "birth_registration"),
    ("What is the fee for correcting it twice?", "birth_registration"),
    ("I was registered twice, how do I correct my birth certificate?", "birth_registration"),
    ("২ বার জন্ম নিবন্ধন হয়েছে, সংশোধন করব কীভাবে?", "birth_registration"),
    ("How do I correct a name?", "birth_registration"),
    # A status line, or the separate clearance certificate.
    ("My status says pending SB police clearance, what is needed?", "epassport"),
    ("What is needed for a police clearance certificate?", "epassport"),
    # Steps, fees and corrections have their own answers.
    ("How can I register a death?", "death_registration"),
    ("Can I apply for death registration online?", "death_registration"),
    ("Who can correct a death record?", "death_registration"),
    ("জন্ম নিবন্ধনে ইংরেজি নামের বানান ভুল, কী করব?", "birth_registration"),
    ("Does the passport need an English birth certificate?", "birth_registration"),
    # Another service, or an unsupported one, must not borrow this rule.
    ("How many times can I correct my NID?", "nid"),
    ("How many times can I correct my NID?", "birth_registration"),
    ("Does my child's passport need the parents' birth certificate?", "epassport"),
    ("Do passport documents need attestation?", "driving_licence"),
    ("Can I pay the trade licence fee at a bank?", "driving_licence"),
    ("Do papers need attestation?", None),
    # A trip, another detail or a different change is not covered by the answer.
    ("I want to travel abroad, how do I get a passport?", "epassport"),
    ("বিদেশে যেতে চাই, পাসপোর্ট করব কীভাবে?", "epassport"),
    ("What is the passport fee abroad?", "epassport"),
    ("How do I change the address in my passport?", "epassport"),
    ("I lost my passport, how do I correct the name?", "epassport"),
    ("How do I change my MRP to an e-passport?", "epassport"),
    ("I submitted the passport application with a wrong name", "epassport"),
    ("What is the passport correction fee?", "epassport"),
    ("Can I renew my passport after 5 years?", "epassport"),
    ("Can my 10 year old son get a passport?", "epassport"),
    ("How do I get a copy of my khatian?", "land_mutation"),
    ("Can my 20 year old brother correct his NID?", "nid"),
])
def test_other_questions_are_left_to_the_other_tools(question, service_id):
    assert quick_answer.answer(question, service_id, "en") is None


@pytest.mark.parametrize("path", ["ask", "chat"])
def test_both_endpoints_answer_directly_without_retrieval(monkeypatch, path):
    def should_not_run(*args, **kwargs):
        raise AssertionError("a direct answer must not retrieve")

    monkeypatch.setattr(retriever, "retrieve", should_not_run)
    for question, service_id, entry_id in MATCHES[::4]:
        payload = {"question": question, "service_id": service_id, "language": "en"}
        response = client.post(f"/api/copilot/{path}", json=payload)
        assert response.status_code == 200, response.text
        assert response.json()["answer"] == _entry(service_id, entry_id)["answer_en"]


def test_unverified_limit_is_never_shown_as_verified():
    result = quick_answer.answer("How many times can I correct a birth certificate?", "birth_registration", "en")
    assert result["grounded"] is False
    assert result["citations"] == []
    assert "Manual verification required" in result["answer"]


def test_verified_answers_cite_every_source_with_a_date():
    result = quick_answer.answer("Is my father's birth certificate required?", "birth_registration", "en")
    assert result["grounded"] is True
    assert len(result["citations"]) == 2
    assert all(item["url"].startswith("https://") and item["last_verified"] for item in result["citations"])


def test_passport_payment_place_is_not_mistaken_for_a_fee_amount():
    response = client.post("/api/copilot/ask", json={
        "question": "Can I pay the passport fee at a bank counter?", "service_id": "epassport", "language": "en",
    })
    assert "A-Challan at a government or private bank" in response.json()["answer"]


@pytest.mark.parametrize("service_id", ["nid", "birth_registration", "death_registration"])
def test_unpublished_payment_place_gets_the_fallback_not_an_arbitrary_amount(service_id):
    service = loader.get_service(service_id)
    for question in ("Can I pay the fee at a bank counter?", "ব্যাংকে ফি দেওয়া যাবে?"):
        result = quick_answer.answer(question, service_id, "en")
        assert result["answer"] == service["fallback_en"]
        assert result["answer_found"] is False
        assert result["grounded"] is False


def test_bangla_office_question_is_not_read_as_a_fee_question():
    """"অফিস" (office) contains "ফি" (fee)."""
    question = "জন্ম নিবন্ধন সংশোধন কোন অফিসে করতে হয়?"
    assert fee_answer.answer(question, None, "bn") is None
    assert retriever.infer_section(question) != "fees"
    # Real fee questions are unaffected, also when they mention an office.
    assert fee_answer.answer("জন্ম নিবন্ধন সংশোধনের ফি কত?", None, "bn") is not None
    assert fee_answer.answer("অফিসে জন্ম নিবন্ধন সংশোধনের ফি কত?", None, "bn") is not None


def test_bangla_office_question_can_still_get_the_steps():
    result = process_answer.answer("নিবন্ধন অফিসে জন্ম নিবন্ধন সংশোধন করব কীভাবে?", None, "bn")
    assert result is not None
    assert "যে অফিসে জন্ম নিবন্ধন হয়েছিল" in result["answer"]


@pytest.mark.parametrize("change", [
    {"sources": []},
    {"last_verified": None},
    {"answer_bn": ""},
    {"verified": False},
    {"sources": [{"label_bn": "ক", "label_en": "a", "url": "http://insecure.example"}]},
])
def test_loader_rejects_unsourced_or_silently_unverified_answers(change):
    service = copy.deepcopy(loader.get_service("epassport"))
    service["quick_answers"][0].update(change)
    with pytest.raises(loader.ServiceContractError):
        loader._validate_service(service, "epassport")


def test_police_answer_shows_both_official_positions():
    entry = _entry("epassport", "police_verification")
    assert "Official sources differ" in entry["answer_en"]
    assert {"ssd.gov.bd", "specialbranch.gov.bd"} == {item["url"].split("/")[2] for item in entry["sources"]}
