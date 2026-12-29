"""Service-data and fee-schedule ingestion for grounded retrieval."""
import json
import re

import chromadb
import numpy as np
import pytest

from app.rag import ingest
from app.rag.documents_answer import condition_label
from app.services import loader


def test_service_data_chunks_are_citable_and_cover_all_enabled_services():
    docs = ingest.load_service_documents()
    assert docs
    service_ids = {item["metadata"]["service_id"] for item in docs}
    assert service_ids == {
        "epassport", "birth_registration", "nid", "driving_licence", "death_registration", "land_mutation",
    }
    for item in docs:
        metadata = item["metadata"]
        assert metadata["source_url"].startswith("https://")
        assert metadata["last_verified"]
        assert metadata["section"] in {"overview", "documents", "process", "warnings"}
        assert item["text"].strip()


def test_child_passport_documents_are_retrievable_from_service_data():
    docs = ingest.load_service_documents()
    minor = [
        item["text"] for item in docs
        if item["metadata"]["service_id"] == "epassport"
        and "child" in item["metadata"]["title"].lower()
        and item["metadata"]["section"] == "documents"
    ]
    text = "\n".join(minor)
    assert "Birth Registration Certificate" in text
    assert "NID" in text


def test_verified_fee_rules_become_fee_chunks_with_exact_totals():
    docs = ingest.load_fee_documents()
    assert docs
    text = "\n".join(item["text"] for item in docs)
    assert "4025 BDT" in text
    assert "8050 BDT" in text
    assert "4212 BDT" in text
    for item in docs:
        assert item["metadata"]["section"] == "fees"
        assert item["metadata"]["source_url"].startswith("https://")


def test_all_documents_include_every_retrieval_section():
    docs = ingest.load_all_documents()
    sections = {item["metadata"]["section"] for item in docs}
    assert {"overview", "documents", "process", "warnings", "fees"} <= sections


def test_payment_channels_get_their_own_focused_corpus_chunk():
    docs = ingest.load_corpus()
    matches = [item for item in docs if "a-challan" in item["text"].casefold()]
    assert matches
    text = "\n".join(item["text"] for item in matches)
    assert "DGePay" in text
    assert "ShurjoPay" in text
    # The payment paragraph must not drag the whole fee table into one chunk.
    assert "4025" not in text


def test_adult_photo_absence_is_explicit_and_child_photo_is_retained():
    docs = ingest.load_service_documents()
    adult = "\n".join(
        item["text"] for item in docs
        if item["metadata"]["service_id"] == "epassport"
        and "first application (adult) documents" in item["metadata"]["title"].lower()
    )
    assert "does not include a separate paper photograph" in adult
    assert "biometric" in adult

    child = "\n".join(
        item["text"] for item in docs
        if item["metadata"]["service_id"] == "epassport"
        and "child application documents" in item["metadata"]["title"].lower()
    )
    assert "does not include a separate paper photograph" not in child
    assert "3R-size photograph" in child


def test_passages_do_not_expose_internal_task_ids():
    """Passages are shown to citizens word for word."""
    docs = ingest.load_all_documents()
    assert docs
    assert not [item["metadata"]["title"] for item in docs if "task id" in item["text"].casefold()]


def test_passages_use_plain_wording_instead_of_field_names():
    raw = re.compile(r"\b[a-z]+_[a-z_]+\b|\b(?:eq|lt|gte) \S|\b\w+=|(?:Condition|শর্ত): ")
    for item in ingest.load_service_documents() + ingest.load_fee_documents():
        shown = re.sub(r"https?://\S+", "", item["metadata"]["title"] + "\n" + item["text"])
        assert raw.search(shown) is None, (item["metadata"]["title"], raw.search(shown).group())


def test_every_checklist_condition_has_plain_wording_in_both_languages():
    """The fallback label cannot say which way a condition goes."""
    for summary in loader.list_services():
        service = loader.get_service(summary["service_id"])
        for task in service["tasks"]:
            for reference in task["documents"]:
                for condition in reference.get("conditions", []):
                    for language in ("bn", "en"):
                        # Without the task's questions the fallback is the field name.
                        assert condition_label(condition, {}, language) != condition["field"], condition


def test_optional_and_conditional_papers_are_not_indexed_as_always_needed():
    # Long lists are split into several passages.
    minor = "\n".join(
        item["text"] for item in ingest.load_service_documents()
        if item["metadata"]["title"] == "e-Passport — Child application documents"
    )
    assert "Needed only if it applies to you." in minor
    assert "Needed if the child does not have their own NID." in minor
    assert "always" not in minor.casefold()


def test_guardian_proof_wording_covers_relatives_who_are_not_close():
    """A sibling is related to the deceased but still needs the proof."""
    task = next(item for item in loader.get_service("death_registration")["tasks"] if item["id"] == "new_registration")
    reference = next(item for item in task["documents"] if item["id"] == "guardian_proof")
    text = condition_label(reference["conditions"][0], task, "en")
    assert text == "if the applicant is not a parent, spouse, child or grandparent of the deceased"


def test_fee_passages_keep_the_published_amounts():
    data = json.loads(ingest.FEE_SCHEDULES.read_text(encoding="utf-8"))
    texts = [item["text"] for item in ingest.load_fee_documents()]
    rules = [rule for service in data["services"] if service.get("available") for rule in service["fee_rules"]]
    assert len(texts) == 2 * len(rules)
    for index, rule in enumerate(rules):
        english, bangla = texts[2 * index], texts[2 * index + 1]
        assert f"Total: {rule['total']} BDT." in english
        assert f"মোট: {rule['total']} টাকা।" in bangla
        for part in rule["components"]:
            assert f"{part['label_en']} {part['amount']} BDT" in english
            assert f"{part['label_bn']} {part['amount']} টাকা" in bangla
        for part in rule.get("variable_components", []):
            assert f"{part['amount_per_unit']} BDT per year" in english
            assert f"প্রতি বছর {part['amount_per_unit']} টাকা" in bangla


class _FakeEmbedder:
    def __init__(self, fail_at=None):
        self.calls, self.fail_at = 0, fail_at

    def embed_documents(self, texts):
        self.calls += 1
        if self.calls == self.fail_at:
            raise MemoryError("simulated crash")
        return np.ones((len(texts), 4), dtype=np.float32)


@pytest.fixture
def small_index(monkeypatch, tmp_path):
    """A 40-passage index in a temporary folder, built without the real model."""
    docs = [
        {"id": f"doc-{number}", "text": f"text {number}", "metadata": {"service_id": "nid"}}
        for number in range(40)
    ]
    monkeypatch.setattr(ingest.settings, "chroma_persist_dir", str(tmp_path))
    monkeypatch.setattr(ingest, "load_all_documents", lambda: list(docs))
    monkeypatch.setattr(ingest, "_embedder", lambda: _FakeEmbedder())
    assert ingest.build_index() == 40
    return docs


def _stored(tmp_path):
    return chromadb.PersistentClient(path=str(tmp_path)).get_collection(ingest.COLLECTION_NAME)


def test_a_crash_while_embedding_keeps_the_previous_index(monkeypatch, small_index, tmp_path):
    monkeypatch.setattr(ingest, "_embedder", lambda: _FakeEmbedder(fail_at=2))
    with pytest.raises(MemoryError):
        ingest.build_index(rebuild=True)
    assert _stored(tmp_path).count() == 40


def test_a_half_written_index_is_rebuilt(small_index, tmp_path):
    _stored(tmp_path).delete(ids=[item["id"] for item in small_index[10:]])
    assert ingest.build_index() == 40


def test_changed_passages_are_rebuilt_and_current_ones_reused(monkeypatch, small_index, tmp_path):
    model = _FakeEmbedder()
    monkeypatch.setattr(ingest, "_embedder", lambda: model)
    assert ingest.build_index() == 40
    assert model.calls == 0
    small_index[0].update(id="doc-0-edited", text="edited")
    assert ingest.build_index() == 40
    one_build = -(-40 // ingest._EMBED_BATCH)
    assert model.calls == one_build
    small_index[1]["metadata"] = {"service_id": "nid", "last_verified": "2026-12-24"}
    assert ingest.build_index() == 40
    assert model.calls == 2 * one_build
    assert _stored(tmp_path).get(ids=["doc-0-edited"])["documents"] == ["edited"]
