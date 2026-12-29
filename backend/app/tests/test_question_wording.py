"""Everyday Bangla wordings that used to reach the wrong tool, or none."""
import pytest
from fastapi.testclient import TestClient

from app.intake.engine import detect_service
from app.main import app
from app.rag import chat, documents_answer, fee_answer, guard, ingest, process_answer
from app.rag.extractive import supported_excerpt
from app.rag.relevance import asks_duration, is_explicitly_unsupported, looks_in_scope, topic_text
from app.schemas import ChatTurn, CopilotAskRequest, CopilotChatRequest, IntakeRequest

client = TestClient(app)


def _single_character(text):
    """The other encoding of the same letters: one character instead of two."""
    return (
        text.replace("\u09a1\u09bc", "\u09dc").replace("\u09a2\u09bc", "\u09dd").replace("\u09af\u09bc", "\u09df")
    )


@pytest.mark.parametrize("question", [
    "জাতীয় পরিচয়পত্র কীভাবে সংশোধন করব?",
    "ড্রাইভিং লাইসেন্স নবায়ন করব কীভাবে?",
    "জন্ম নিবন্ধনের জন্য কী কী প্রয়োজন?",
    "পাসপোর্ট হারিয়ে গেছে, প্রক্রিয়া কী?",
])
def test_both_bangla_encodings_get_the_same_answer(question):
    typed = _single_character(question)
    assert typed != question
    answers = [
        client.post("/api/copilot/chat", json={"question": text, "language": "bn"}).json()["answer"]
        for text in (question, typed)
    ]
    assert answers[0] == answers[1]
    assert chat._deterministic_tool(question, None, "bn")["answer"] == answers[0]


def test_every_free_text_field_is_brought_to_one_encoding():
    typed = _single_character("জাতীয় পরিচয়পত্র")
    assert CopilotAskRequest(question=typed).question == "জাতীয় পরিচয়পত্র"
    assert CopilotChatRequest(question=typed).question == "জাতীয় পরিচয়পত্র"
    assert ChatTurn(role="user", content=typed).content == "জাতীয় পরিচয়পত্র"
    assert IntakeRequest(text=typed).text == "জাতীয় পরিচয়পত্র"


def test_password_message_is_screened_in_both_encodings():
    for text in ("আমার পাসওয়ার্ড ভুলে গেছি", _single_character("আমার পাসওয়ার্ড ভুলে গেছি")):
        response = client.post("/api/copilot/chat", json={"question": text, "language": "bn"})
        assert response.json()["safety_blocked"] is True, text


@pytest.mark.parametrize("question", [
    "নামজারি করতে কত সময় লাগে?",
    "পাসপোর্ট নবায়নে পুলিশ ভেরিফিকেশন লাগে?",
    "পাসপোর্টের ফিঙ্গারপ্রিন্ট কোথায় দিতে হয়?",
])
def test_time_and_lookalike_words_are_not_fee_questions(question):
    assert fee_answer.answer(question, None, "bn") is None


@pytest.mark.parametrize("question", [
    "নামজারির ফি কত?", "নামজারিতে কত টাকা লাগে?", "নামজারির ফিস কত", "নামজারি আবেদনের ফি-র পরিমাণ কত?",
    "১০ দিনে নামজারির ফি কত?",
])
def test_real_fee_questions_still_get_the_fee(question):
    result = fee_answer.answer(question, None, "bn")
    assert result is not None and ("1170" in result["answer"] or "১১৭০" in result["answer"])


def test_topic_text_keeps_only_real_fee_words():
    assert "ফি" in topic_text("ফিসহ মোট কত") and "ফি" in topic_text("আবেদনফি কত")
    for word in ("অফিসে", "ভেরিফিকেশন", "ফিঙ্গারপ্রিন্ট", "ফিরে", "সার্টিফিকেট"):
        assert "ফি" not in topic_text(word), word
    assert asks_duration("কত দিনে ফি ফেরত পাব") is False


@pytest.mark.parametrize("question,service_id", [
    ("নতুন ভোটার হতে কী কী কাগজ লাগে?", "nid"),
    ("What papers does a new voter need?", "nid"),
    ("jonmo nibondhon songshodhon kivabe korbo", "birth_registration"),
    ("mrittu nibondhon kivabe korbo", "death_registration"),
    ("I want to register my father's death", "death_registration"),
])
def test_common_names_for_a_service_are_recognised(question, service_id):
    assert detect_service(question) == service_id
    assert looks_in_scope(question)


@pytest.mark.parametrize("question,service_id,step", [
    ("পাসপোর্ট হারিয়ে গেলে কী করব?", "epassport", "জিডি"),
    ("How do I renew my passport after losing it?", "epassport", "general diary"),
    ("এনআইডি হারিয়ে গেছে, এখন কী করব?", "nid", "রিইস্যু"),
    ("nid harie gele ki korbo", "nid", "re-issue"),
    ("ড্রাইভিং লাইসেন্স হারিয়ে গেলে কী করব?", "driving_licence", "জিডি"),
    ("My birth certificate is lost, how do I get a copy?", "birth_registration", "BR Certificate Reprint"),
    ("মৃত্যু সনদ হারিয়ে গেছে, কী করব?", "death_registration", "মৃত্যু নিবন্ধন সনদ পুনঃ মুদ্রন"),
])
def test_lost_document_questions_get_the_replacement_steps(question, service_id, step):
    language = "en" if question.isascii() else "bn"
    assert detect_service(question) == service_id
    assert step in process_answer.answer(question, None, language)["answer"]


@pytest.mark.parametrize("question", [
    "পেশাদার লাইসেন্স নবায়ন করতে কত খরচ?",
    "ডুপ্লিকেট লাইসেন্সের ফি কত?",
    "How much is a professional licence renewal?",
])
def test_licence_questions_without_the_word_driving(question):
    result = chat._deterministic_tool(question, None, "en")
    assert detect_service(question) == "driving_licence"
    assert "brta.gov.bd" in str(result["citations"])


def test_trade_licence_is_still_not_answered():
    for question in ("ট্রেড লাইসেন্সের ফি কত?", "ডুপ্লিকেট ট্রেড লাইসেন্সের ফি কত?"):
        assert chat._deterministic_tool(question, None, "bn") is None


def test_what_will_i_need_gets_the_document_list():
    result = documents_answer.answer("আমার বাচ্চার বয়স ৩ বছর, পাসপোর্ট করতে কী লাগবে?", None, "bn")
    assert "৩R" in result["answer"]


def test_guard_is_unchanged_for_ordinary_questions():
    assert guard.classify("জাতীয় পরিচয়পত্র কীভাবে সংশোধন করব?") is None


@pytest.mark.parametrize("question,total", [
    ("How much is a professional driving licence renewal two years late?", 3523),
    ("My professional driving licence expired 3 years ago, renewal fee?", 4041),
    ("অপেশাদার ড্রাইভিং লাইসেন্স নবায়ন ফি, মেয়াদ তিন বছর আগে শেষ", 5766),
    ("অপেশাদার ড্রাইভিং লাইসেন্স নবায়ন ফি, মেয়াদ শেষ হওয়ার ২ বছর পর", 5248),
    ("Professional driving licence renewal fee 10 days late", 2487),
])
def test_late_renewal_includes_the_late_fee(question, total):
    assert f" {total} BDT" in fee_answer.answer(question, None, "en")["answer"].split(".")[0]


@pytest.mark.parametrize("question", [
    "Professional driving licence renewal fee, it expired",
    "Professional driving licence renewal fee 6 months late",
    "Professional driving licence renewal fee 12 years late",
    "Professional driving licence renewal fee, my 10 year licence expired",
    "পেশাদার ড্রাইভিং লাইসেন্স নবায়ন ফি, মেয়াদ শেষ হয়ে গেছে",
])
def test_unclear_lateness_is_asked_about_not_priced(question):
    answer = fee_answer.answer(question, None, "en")["answer"]
    assert "years past expiry" in answer and "BDT 518" in answer
    assert "published total" not in answer


def test_plain_renewal_fee_states_when_it_goes_up():
    assert "BDT 518" in fee_answer.answer("Professional driving licence renewal fee", None, "en")["answer"]


@pytest.mark.parametrize("question", [
    "পাসপোর্ট ৪৮ পাতা সাধারণ ফি কত, আমার ছেলের বয়স ১০ বছর",
    "৪৮ পাতার সাধারণ পাসপোর্ট ফি কত, ৫ বছরের বাচ্চার জন্য",
    "Regular 48 page passport fee for my 10 year old son",
    "Regular 48 page passport fee, child aged 5 years",
])
def test_an_age_is_not_read_as_passport_validity(question):
    answer = fee_answer.answer(question, None, "en")["answer"]
    assert "validity (5/10 years)" in answer and "published total" not in answer


def test_validity_next_to_an_age_is_still_read():
    answer = fee_answer.answer("48 page 5 year regular passport fee for my 10 year old son", None, "en")["answer"]
    assert "48-page, 5-year, regular" in answer


@pytest.mark.parametrize("question", [
    "জন্ম নিবন্ধন ফি কত, জন্ম তারিখ ২০২০ সালে",
    "Birth registration fee, my name is not on any record",
    "Death registration fee in my father's name",
    "মৃত্যু নিবন্ধন ফি আমার পিতার জন্য",
])
def test_a_name_or_date_alone_is_not_a_correction_fee(question):
    assert "published total" not in fee_answer.answer(question, None, "en")["answer"]


@pytest.mark.parametrize("question,total", [
    ("জন্ম নিবন্ধনে জন্ম তারিখ সংশোধনের ফি কত?", 100),
    ("জন্ম নিবন্ধনে মায়ের নাম ভুল, ফি কত?", 50),
    ("মৃত্যু নিবন্ধনে নাম সংশোধন ফি", 50),
    ("ড্রাইভিং লাইসেন্স হারিয়ে গেছে, ফি কত?", 992),
])
def test_a_named_correction_or_loss_gets_its_fee(question, total):
    assert f" {total} BDT" in fee_answer.answer(question, None, "en")["answer"].split(".")[0]


@pytest.mark.parametrize("question", [
    "ড্রাইভিং লাইসেন্সের পরীক্ষা কীভাবে হয়?",
    "How do I check my driving licence?",
    "ভূমি উন্নয়ন কর কত টাকা?",
    "How much is the land development tax?",
])
def test_a_driving_test_or_land_tax_does_not_get_a_service_fee(question):
    assert fee_answer.answer(question, None, "en") is None


def test_checking_the_current_fee_still_points_to_the_official_page():
    for question in ("পাসপোর্টের ফি যাচাই করব কোথায়?", "Where can I check the passport fee?"):
        answer = fee_answer.answer(question, None, "en")["answer"]
        assert "https://www.epassport.gov.bd/instructions/passport-fees" in answer


def test_two_vehicle_categories_in_words():
    answer = fee_answer.answer("ড্রাইভিং লার্নার লাইসেন্সের ফি কত, দুই ক্যাটাগরি", None, "en")["answer"]
    assert " 748 BDT" in answer


@pytest.mark.parametrize("question,service_id,text", [
    ("নামজারি আবেদনের অবস্থা কীভাবে দেখব?", None, "আবেদন"),
    ("How do I track my mutation application?", None, "application tracking page"),
    ("How do I check my birth registration application status?", None, "BR Application Status"),
])
def test_published_tracking_steps_are_used(question, service_id, text):
    language = "en" if question.isascii() else "bn"
    assert text in chat._deterministic_tool(question, service_id, language)["answer"]


@pytest.mark.parametrize("question", [
    "জন্ম নিবন্ধন ইংরেজি করতে কী করব?",
    "How do I get my birth registration in English?",
    "How do I check my NID application status?",
])
def test_steps_for_another_task_are_not_offered(question):
    assert process_answer.answer(question, None, "en") is None


def test_asking_if_a_card_is_needed_gets_the_document_list():
    assert "EPI" in documents_answer.answer("জন্ম নিবন্ধন করতে টিকা কার্ড লাগবে?", None, "bn")["answer"]


def test_passport_delivery_times_come_from_the_fee_schedule():
    for question in ("পাসপোর্ট করতে কত দিন লাগে?", "How long does passport delivery take?"):
        answer = fee_answer.answer(question, None, "en")["answer"]
        assert "15 working days" in answer and "7 working days" in answer and "2 working days" in answer
    one = fee_answer.answer("জরুরি পাসপোর্ট কত দিনে পাব?", None, "bn")["answer"]
    assert "৭ কার্যদিবস" in one and "১৫ কার্যদিবস" not in one


@pytest.mark.parametrize("question", [
    "How long is a passport valid?",
    "How long does police verification take for a passport?",
    "পাসপোর্টের মেয়াদ কত বছর?",
])
def test_other_passport_times_do_not_get_delivery_times(question):
    assert fee_answer.answer(question, None, "en") is None


@pytest.mark.parametrize("question,total", [
    ("৪৮ পাতার ১০ বছরের জরুরি পাসপোর্টের ফি কত", 8050),
    ("৪৮ পাতার ১০ বছরের অতি জরুরি পাসপোর্টের ফি কত", 10350),
])
def test_published_bangla_tier_names_are_read(question, total):
    assert f" {total} BDT" in fee_answer.answer(question, None, "en")["answer"]


@pytest.mark.parametrize("question,service_id", [
    ("NID ছাড়া পাসপোর্ট করা যাবে?", "epassport"),
    ("Can I get a passport without an NID?", "epassport"),
    ("আমার এনআইডি নেই, জন্ম নিবন্ধন দিয়ে পাসপোর্ট হবে?", "epassport"),
    ("এনআইডি ছাড়া কী করব?", "nid"),
    ("My 5 year old child needs a passport and does not have a NID", "epassport"),
    ("I don't have a national ID, can I get a passport?", "epassport"),
    ("child has no এনআইডি, passport lagbe", "epassport"),
    ("My daughter has no NID of her own and needs a passport", "epassport"),
])
def test_a_supporting_paper_is_not_the_service_asked_for(question, service_id):
    assert detect_service(question) == service_id


def test_rejected_mutation_gets_the_review_steps():
    for question in ("নামজারির আবেদন বাতিল হলে কী করব?", "My mutation was rejected, what should I do?"):
        assert "review application" in process_answer.answer(question, None, "en")["answer"].lower()


def test_international_licence_and_land_tax_amounts_are_unsupported():
    for question in ("আন্তর্জাতিক ড্রাইভিং লাইসেন্স কীভাবে পাব?", "How do I get an international driving permit?",
                     "ভূমি উন্নয়ন কর কত?", "How much is the land development tax?"):
        assert is_explicitly_unsupported(question), question
    assert not is_explicitly_unsupported("নামজারিতে কি ভূমি উন্নয়ন কর পরিশোধের প্রমাণ লাগে?")


def _steps(service_id, label, score=0.95):
    return {
        "id": label, "score": score, "text": f"Service — {label}\n\nSteps:\n1. Correct the name on the test form.",
        "metadata": {"service_id": service_id, "section": "process", "language": "en"},
    }


def test_special_steps_are_shown_only_when_the_question_is_about_them():
    lost, renewal = _steps("epassport", "Passport lost"), _steps("epassport", "Renewal / re-issue", 0.5)
    question = "How do I correct the name in my passport?"
    assert supported_excerpt(question, [lost, renewal]) is renewal
    assert supported_excerpt(question, [lost]) is None
    assert supported_excerpt("I lost my passport, how do I correct the name?", [lost]) is lost
    papers = _steps("epassport", "Passport lost")
    papers["metadata"]["section"] = "documents"
    assert supported_excerpt("Is an NID needed for a passport name change?", [papers]) is None
    duplicate = _steps("driving_licence", "Duplicate licence")
    renewing = _steps("driving_licence", "Driving licence renewal")
    assert supported_excerpt("How does the driving test work?", [renewing]) is None
    assert supported_excerpt("Is there a test when I renew my driving licence?", [renewing]) is renewing
    assert supported_excerpt("How does the driving test work?", [duplicate]) is None


def test_how_long_needs_a_passage_with_a_length_of_time():
    def fee(text):
        return {"id": text, "score": 0.95, "text": text, "metadata": {"service_id": "nid", "section": "fees"}}
    question = "How long does an NID correction take?"
    assert supported_excerpt(question, [fee("NID correction fee 230 BDT.")]) is None
    assert supported_excerpt(question, [fee("NID correction within 45 days.")]) is None
    found = fee("NID correction takes 30 days.")
    assert supported_excerpt(question, [found]) is found


def test_passages_are_split_at_whole_words_without_losing_text():
    line = "আবেদনপত্রের সঙ্গে প্রয়োজনীয় কাগজপত্র জমা দিন এবং রসিদ সংরক্ষণ করুন।"
    text = "\n".join(f"{number}. {line}" for number in range(60)) + "\n\n" + "শব্দ " * 400 + "\n\nশেষ অনুচ্ছেদ।"
    chunks = ingest._chunks(text, max_chars=650, overlap=100)
    words = set(text.split())
    assert all(len(chunk) <= 760 for chunk in chunks)
    for chunk in chunks:
        assert set(chunk.split()) <= words
    joined = "\n".join(chunks)
    assert all(f"{number}. {line}" in joined for number in range(60))
    assert "শেষ অনুচ্ছেদ।" in chunks[-1]


def test_every_corpus_word_is_still_in_a_passage():
    passages = " ".join(doc["text"] for doc in ingest.load_corpus()).split()
    present = set(passages)
    for path in ingest.CORPUS_DIR.glob("*.md"):
        _, body = ingest._parse_markdown(path)
        assert set(body.split()) <= present, path.name


@pytest.mark.parametrize("question,label", [
    ("জন্ম নিবন্ধন করতে কত টাকা লাগে, বাচ্চার বয়স ৩ মাস", "after 45 days up to 5 years"),
    ("Birth registration fee for a 3 year old child", "after 45 days up to 5 years"),
    ("জন্ম নিবন্ধন করতে কত টাকা লাগে, বাচ্চার বয়স ৬ বছর", "after 5 years"),
    ("দাদা ১০ বছর আগে মারা গেছেন, মৃত্যু নিবন্ধনের ফি কত?", "after 5 years"),
    ("My father died 2 years ago, what is the death registration fee?", "after 45 days up to 5 years"),
])
def test_a_stated_age_selects_the_published_fee_window(question, label):
    assert f"The published total for Registration {label}" in fee_answer.answer(question, None, "en")["answer"]


@pytest.mark.parametrize("question", [
    "জন্ম নিবন্ধন ফি কত, বাচ্চার বয়স ৫ বছর",
    "Birth registration fee for a 1 month old baby",
    "My father aged 70 years died, what is the death registration fee?",
])
def test_an_age_on_the_boundary_or_of_the_deceased_is_asked_about(question):
    assert "I need Application type" in fee_answer.answer(question, None, "en")["answer"]


def test_collecting_the_document_is_in_scope_once_a_service_is_chosen():
    for question in ("And can someone else collect it?", "কে সংগ্রহ করতে পারবে?"):
        assert looks_in_scope(question, "epassport")
        assert not looks_in_scope(question)


def test_nid_reissue_and_where_to_pay():
    assert "Card delivery type (Regular/Urgent)" in fee_answer.answer("এনআইডি রিইস্যু ফি কত?", None, "en")["answer"]
    assert fee_answer.answer("নামজারি ফি কোথায় দেব?", None, "en") is None
    assert "1170" not in (chat._deterministic_tool("Where do I pay the mutation fee?", None, "en") or {"answer": ""})["answer"]


@pytest.mark.parametrize("question", [
    "ট্রেড লাইসেন্সের ফি কত?",
    "How do I get an international driving permit?",
    "ভূমি উন্নয়ন কর কত?",
])
@pytest.mark.parametrize("service_id", [None, "epassport", "driving_licence", "land_mutation"])
def test_chat_never_answers_an_unsupported_service_from_a_selected_one(monkeypatch, question, service_id):
    def _must_not_run(*args, **kwargs):  # pragma: no cover
        raise AssertionError("an unsupported service must not retrieve")

    monkeypatch.setattr(chat, "retrieve", _must_not_run)
    body = {"question": question, "language": "bn"}
    if service_id:
        body["service_id"] = service_id
    result = client.post("/api/copilot/chat", json=body).json()
    assert result["answer_found"] is False and result["citations"] == []


def test_every_part_of_a_long_service_text_keeps_its_heading():
    parts = [doc for doc in ingest.load_service_documents() if doc["metadata"]["section"] in ("process", "documents")]
    assert parts
    for doc in parts:
        assert " — " in doc["text"].split("\n", 1)[0], doc["text"][:80]


@pytest.mark.parametrize("question,text", [
    ("জন্ম সনদ সংশোধন", "Correction of birth information"),
    ("death certificate correction", "correction"),
    ("jonmo sonod harie geche", "Certificate reprint"),
    ("ড্রাইভিং লাইসেন্স নবায়ন", "renewal"),
])
def test_a_short_phrase_naming_a_task_gets_its_steps(question, text):
    assert text.lower() in process_answer.answer(question, None, "en")["answer"].split(":")[0].lower()


@pytest.mark.parametrize("question", [
    "পাসপোর্টের মেয়াদ কত?", "জন্ম নিবন্ধন হেল্পলাইন", "জন্ম নিবন্ধন", "পাসপোর্ট", "birth registration office",
    "জন্ম সনদ সংশোধন কে করে",
])
def test_a_short_phrase_without_a_task_does_not_get_steps(question):
    assert process_answer.answer(question, None, "en") is None


def test_banglish_child_and_new_voter():
    assert "Child application" in documents_answer.answer("bacchar passport korte ki ki lage", None, "en")["answer"]
    assert "New NID registration" in documents_answer.answer("notun voter hote ki ki lage", None, "en")["answer"]
