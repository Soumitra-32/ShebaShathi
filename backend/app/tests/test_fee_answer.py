"""Deterministic fee-answer tests.

The language model must never be the authority for a fee tier. These tests pin
the exact published totals and prove that the fee handler answers without
retrieval or generation.
"""
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.rag import fee_answer


def test_epassport_fee_tiers_are_exact():
    cases = [
        ("48 page 5 year regular fee koto?", "4025"),
        ("Express fee for 48-page 10-year passport?", "8050"),
        ("64 page 10 year super express fee?", "13800"),
    ]
    for question, expected in cases:
        result = fee_answer.answer(question, "epassport", "en")
        assert result is not None
        assert result["generation_mode"] == "deterministic"
        assert expected in result["answer"]
        assert result["grounded"] is True
        assert result["citations"][0]["url"].startswith("https://")


def test_bangla_fee_question_and_digits():
    result = fee_answer.answer(
        "৪৮ পৃষ্ঠা, ৫ বছর, সাধারণ ডেলিভারি ফি কত?", "epassport", "bn"
    )
    assert result is not None
    assert "৪০২৫" in result["answer"]
    assert "যাচাই" in result["answer"]


def test_driving_renewal_fee():
    result = fee_answer.answer(
        "Driving licence renewal non-professional fee?", "driving_licence", "en"
    )
    assert result is not None
    assert "4212" in result["answer"]


def test_fee_answer_does_not_treat_a_generic_licence_as_driving():
    assert fee_answer.answer("What is the fee for a trade licence?", None, "en") is None
    assert fee_answer.answer("What is the fee for a fire licence?", None, "en") is None


def test_non_amount_questions_are_not_intercepted():
    for question in (
        "Regular delivery time after biometrics?",
        "Online fee payment channels?",
        "Bank A-Challan fee payment?",
        "Adult paper photo needed?",
    ):
        assert fee_answer.answer(question, "epassport", "en") is None


def test_fee_verification_points_to_official_page():
    result = fee_answer.answer("Licence fee verify how?", "driving_licence", "bn")
    assert result is not None
    assert result["generation_mode"] == "deterministic"
    assert "bsp.brta.gov.bd" in result["answer"]
    assert "ফি" in result["answer"]
    assert result["citations"][0]["last_verified"]


def test_learner_fee_asks_only_for_the_learner_category():
    result = fee_answer.answer("What is the learner licence fee?", "driving_licence", "en")
    assert result is not None
    assert "number of vehicle categories" in result["answer"]
    assert "service type" not in result["answer"]


def test_learner_fee_reads_the_number_of_categories_in_both_word_orders():
    cases = [
        ("Learner licence fee for category 1?", "en", "518"),
        ("Learner licence fee for 2 categories?", "en", "748"),
        ("২টি ক্যাটাগরি লার্নার লাইসেন্সের ফি কত?", "bn", "৭৪৮"),
    ]
    for question, language, expected in cases:
        result = fee_answer.answer(question, "driving_licence", language)
        assert result is not None
        assert expected in result["answer"], question


def test_unpublished_category_count_is_asked_for_and_not_guessed():
    result = fee_answer.answer("Learner licence fee for 12 categories?", "driving_licence", "en")
    assert result is not None
    assert "number of vehicle categories" in result["answer"]
    assert "518" not in result["answer"] and "748" not in result["answer"]


def test_professional_renewal_mentions_the_separate_test_fee():
    result = fee_answer.answer("Driving licence renewal professional fee?", "driving_licence", "en")
    assert result is not None
    assert "2487" in result["answer"]
    assert "230" in result["answer"]


def test_missing_parameters_ask_for_them_instead_of_guessing():
    result = fee_answer.answer("Passport fee?", "epassport", "en")
    assert result is not None
    assert "pages" in result["answer"]
    assert "4025" not in result["answer"]


def test_endpoint_answers_fee_without_retrieval_or_llm(monkeypatch):
    from app.rag import generator, retriever

    def fail(*args, **kwargs):
        raise AssertionError("deterministic fee path must not call retrieval or the LLM")

    monkeypatch.setattr(generator, "generate", fail)
    monkeypatch.setattr(retriever, "retrieve", fail)
    client = TestClient(app)
    response = client.post(
        "/api/copilot/ask",
        json={
            "question": "Express fee for 48-page 10-year passport?",
            "service_id": "epassport",
            "language": "en",
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert body["generation_mode"] == "deterministic"
    assert "8050" in body["answer"]
    assert body["grounded"] is True


def test_unsupported_licence_fee_is_not_answered_as_the_selected_service():
    client = TestClient(app)
    response = client.post(
        "/api/copilot/ask",
        json={
            "question": "What is the fee for a trade licence?",
            "service_id": "epassport",
            "language": "en",
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert body["generation_mode"] == "not_found"
    assert body["grounded"] is False
    assert "pages" not in body["answer"]
    assert "epassport.gov.bd" in body["answer"]
    assert body["citations"] == []


def test_every_service_with_a_verified_schedule_answers_deterministically():
    cases = [
        ("NID correction fee, first time?", "nid", "230"),
        ("NID reissue urgent fee, first time?", "nid", "345"),
        ("Birth registration within 45 days fee?", "birth_registration", "0"),
        ("Birth registration after 5 years fee?", "birth_registration", "50"),
        ("Death registration after 45 days up to 5 years fee?", "death_registration", "25"),
        ("Land mutation fee?", "land_mutation", "1170"),
    ]
    for question, service_id, expected in cases:
        result = fee_answer.answer(question, service_id, "en")
        assert result is not None, question
        assert result["generation_mode"] == "deterministic", question
        assert expected in result["answer"], question
        assert result["citations"][0]["url"].startswith("https://")


def test_unknown_fee_parameters_are_requested_not_guessed():
    for question, service_id in (
        ("Birth registration fee?", "birth_registration"),
        ("Death registration fee?", "death_registration"),
        ("Land fee?", "land_mutation"),
    ):
        result = fee_answer.answer(question, service_id, "en")
        assert result is not None, question
        assert "application type" in result["answer"].lower(), question
        assert "1170" not in result["answer"], question


def test_ambiguous_birth_correction_does_not_choose_a_tier():
    result = fee_answer.answer("Birth certificate correction fee?", "birth_registration", "en")
    assert result is not None
    assert "application type" in result["answer"].lower()
    assert "BDT" not in result["answer"]


@pytest.mark.parametrize("question,amount", [
    ("NID reissue urgent fee, second time?", "575 BDT"),
    ("NID reissue urgent fee, third time?", "1150 BDT"),
    ("এনআইডি ২য় বার রিইস্যু জরুরি ফি কত?", "575 BDT"),
    ("NID other information correction fee, first time?", "115 BDT"),
])
def test_nid_fee_follows_how_often_it_was_asked_for(question, amount):
    assert f"is {amount}" in fee_answer.answer(question, "nid", "en")["answer"]


@pytest.mark.parametrize("question", [
    "NID reissue urgent fee?", "NID correction fee?",
    # Two earlier corrections make this the third, so nothing may be assumed.
    "I corrected it twice, what is the NID correction fee?",
])
def test_nid_fee_asks_which_time_it_is(question):
    result = fee_answer.answer(question, "nid", "en")
    assert "Which time this is" in result["answer"]
    assert "BDT" not in result["answer"]


def test_repeated_correction_of_both_kinds_gets_the_list_not_an_amount():
    result = fee_answer.answer("NID fee for both corrections, second time?", "nid", "en")
    assert "ecs.gov.bd" in result["answer"]
    assert "BDT" not in result["answer"]
