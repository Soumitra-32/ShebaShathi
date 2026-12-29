import copy

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services import loader

client = TestClient(app)


def test_catalog_lists_enabled_services_with_review_dates():
    response = client.get("/api/services")
    assert response.status_code == 200
    body = response.json()
    assert body["disclaimer_bn"]
    assert body["disclaimer_en"]
    ids = {service["service_id"] for service in body["services"]}
    assert {"epassport", "birth_registration", "nid", "driving_licence", "death_registration", "land_mutation"} <= ids
    for service in body["services"]:
        assert service["enabled"] is True
        assert service["source_url"].startswith("https://")
        assert service["last_verified"]
        assert service["tasks"]
        assert service["source_check_status"]


def test_land_mutation_task_documents_and_source_check_endpoint():
    response = client.get("/api/services/land_mutation")
    assert response.status_code == 200
    body = response.json()
    tasks = {task["id"]: task for task in body["tasks"]}
    assert {"new_mutation", "review", "track_status"} <= set(tasks)
    document_ids = {doc["id"] for doc in tasks["new_mutation"]["documents"]}
    assert {"khatian_copy", "deed_copy", "land_tax_proof"} <= document_ids

    purchase = client.post("/api/services/land_mutation/checklist", json={
        "task": "new_mutation",
        "answers": {"source_type": "purchase", "has_representative": False},
        "language": "en",
    })
    assert purchase.status_code == 200
    ids = {doc["id"] for doc in purchase.json()["documents"]}
    assert {"khatian_copy", "deed_copy", "land_tax_proof"} <= ids
    assert "warish_certificate" not in ids

    inheritance = client.post("/api/services/land_mutation/checklist", json={
        "task": "new_mutation",
        "answers": {"source_type": "inheritance", "has_representative": True},
        "language": "bn",
    })
    assert inheritance.status_code == 200
    ids = {doc["id"] for doc in inheritance.json()["documents"]}
    assert "warish_certificate" in ids and "representative_document" in ids
    assert "deed_copy" not in ids

    status = client.get("/api/services/refresh-status")
    assert status.status_code == 200
    assert "services" in status.json()


def test_source_check_flags_a_changed_official_page():
    from app.services import refresh

    service = loader.get_service("epassport")
    first = refresh.check_service(service, previous=None, fetcher=lambda url: b"old page", robots_allowed=lambda url: True)
    assert first["status"] == "unchanged"
    assert first["pending_review"] is False
    assert first["hashes"]

    second = refresh.check_service(service, previous=first, fetcher=lambda url: b"new page", robots_allowed=lambda url: True)
    assert second["status"] == "changed"
    assert second["pending_review"] is True
    assert second["changed_urls"]
    assert second["last_checked"]


def test_service_overview_and_unknown_service():
    response = client.get("/api/services/nid")
    assert response.status_code == 200
    body = response.json()
    assert body["service_id"] == "nid"
    assert body["fallback_bn"]
    task_ids = {task["id"] for task in body["tasks"]}
    assert "new_registration" in task_ids and "correction" in task_ids

    missing = client.get("/api/services/does_not_exist")
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "SERVICE_NOT_FOUND"


def test_birth_registration_conditional_branch_by_age():
    under_five = client.post("/api/services/birth_registration/checklist", json={
        "task": "new_registration", "answers": {"age": 3}, "language": "bn",
    })
    assert under_five.status_code == 200
    ids = {doc["id"] for doc in under_five.json()["documents"]}
    assert "birth_proof_under5" in ids
    assert "age_proof_over5" not in ids
    assert under_five.json()["steps"]

    over_five = client.post("/api/services/birth_registration/checklist", json={
        "task": "new_registration", "answers": {"age": 10}, "language": "en",
    })
    assert over_five.status_code == 200
    ids = {doc["id"] for doc in over_five.json()["documents"]}
    assert "age_proof_over5" in ids
    assert "birth_proof_under5" not in ids


def test_epassport_minor_parent_nid_branch_is_preserved():
    without_nid = client.post("/api/services/epassport/checklist", json={
        "task": "minor", "answers": {"age": 5, "has_own_nid": False},
    })
    assert without_nid.status_code == 200
    ids = {doc["id"] for doc in without_nid.json()["documents"]}
    assert "parent_nid" in ids and "child_photo" in ids

    with_nid = client.post("/api/services/epassport/checklist", json={
        "task": "minor", "answers": {"age": 10, "has_own_nid": True},
    })
    ids = {doc["id"] for doc in with_nid.json()["documents"]}
    assert "parent_nid" not in ids
    assert "child_photo" not in ids


def test_service_checklist_rejects_unknown_task_and_fields():
    unknown_task = client.post("/api/services/nid/checklist", json={"task": "nope", "answers": {}})
    assert unknown_task.status_code == 422

    unknown_field = client.post("/api/services/nid/checklist", json={
        "task": "new_registration", "answers": {"nid_number": "1234567890"},
    })
    assert unknown_field.status_code == 422

    extra_top_level = client.post("/api/services/nid/checklist", json={
        "task": "new_registration", "answers": {"age": 25}, "nid_number": "1234567890",
    })
    assert extra_top_level.status_code == 422

    unknown_service = client.post("/api/services/does_not_exist/checklist", json={"task": "x", "answers": {}})
    assert unknown_service.status_code == 404


def test_service_documents_carry_source_and_review_date():
    response = client.post("/api/services/driving_licence/checklist", json={
        "task": "smart_card", "answers": {"professional": True},
    })
    assert response.status_code == 200
    documents = response.json()["documents"]
    assert documents
    for document in documents:
        assert document["source_url"].startswith("https://")
        assert document["last_verified"]
    ids = {document["id"] for document in documents}
    assert "dope_test_report" in ids
    # BRTA (30 June 2026): a police verification report does not currently apply.
    assert "police_report" not in ids


def test_dope_test_is_only_for_professional_licences():
    response = client.post("/api/services/driving_licence/checklist", json={
        "task": "smart_card", "answers": {"professional": False},
    })
    assert response.status_code == 200
    assert "dope_test_report" not in {document["id"] for document in response.json()["documents"]}


def test_guides_do_not_link_to_pages_that_refuse_direct_visits():
    """BDRIS answers 403 to deep links, and the city-corporation copy is gone."""
    from app.rag import ingest

    for service_id in ("birth_registration", "death_registration"):
        service = loader.get_service(service_id)
        links = service["official_links"] + [
            link for task in service["tasks"] for link in task["official_links"]
        ]
        urls = {link["url"] for link in links} | {service["source_url"]}
        urls |= {document["source_url"] for document in service["documents"]}
        for url in urls:
            assert "dscc.gov.bd" not in url
            if url.startswith("https://bdris.gov.bd"):
                assert url == "https://bdris.gov.bd/"
    text = "\n".join(item["text"] for item in ingest.load_all_documents())
    assert "dscc.gov.bd" not in text
    assert "bdris.gov.bd/br/" not in text and "bdris.gov.bd/dr/" not in text


def test_rules_without_a_working_source_say_so_in_both_languages():
    unverified = {
        "birth_registration": {"birth_proof_under5", "correction_supporting_document"},
        "death_registration": {"death_proof", "guardian_proof"},
    }
    for service_id, expected in unverified.items():
        documents = {item["id"]: item for item in loader.get_service(service_id)["documents"]}
        for document_id in expected:
            document = documents[document_id]
            assert "manual verification required" in document["label_en"]
            assert "যাচাই প্রয়োজন" in document["label_bn"]
            # The review date must not move: nothing was re-verified.
            assert document["last_verified"] == "2026-10-17"


def test_optional_passport_papers_are_not_presented_as_required():
    response = client.post("/api/services/epassport/checklist", json={
        "task": "renewal", "answers": {},
    })
    assert response.status_code == 200
    documents = {item["id"]: item for item in response.json()["documents"]}
    assert documents["service_certificate"]["required"] is False
    assert documents["marital_record"]["required"] is False


def test_loader_rejects_invalid_contract():
    with pytest.raises(loader.ServiceContractError):
        loader._validate_service({"service_id": "x"}, "epassport")

    non_https = {
        "service_id": "demo", "service_name_bn": "ক", "service_name_en": "Demo",
        "authority_bn": "ক", "authority_en": "Authority", "summary_bn": "স", "summary_en": "s",
        "fallback_bn": "ফ", "fallback_en": "f", "source_url": "http://insecure.example",
        "last_verified": "2026-10-17", "official_links": [], "documents": [],
        "tasks": [{"id": "t", "label_bn": "ল", "label_en": "t", "questions": [],
                   "documents": [], "steps_bn": [], "steps_en": [], "warnings_bn": [], "warnings_en": []}],
    }
    with pytest.raises(loader.ServiceContractError):
        loader._validate_service(non_https, "demo")


def test_copilot_scopes_to_service_and_uses_service_fallback(monkeypatch):
    from app.rag import retriever

    monkeypatch.setattr(retriever, "retrieve", lambda *args, **kwargs: [])
    response = client.post("/api/copilot/ask", json={
        "question": "When is the NID correction possible?", "service_id": "nid", "language": "en",
    })
    assert response.status_code == 200
    body = response.json()
    assert body["grounded"] is False
    assert "services.nidw.gov.bd" in body["answer"]


def test_copilot_rejects_unknown_service_id():
    response = client.post("/api/copilot/ask", json={
        "question": "Hello there", "service_id": "does_not_exist",
    })
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "SERVICE_NOT_FOUND"

def test_source_check_never_claims_unchanged_without_reading_a_page():
    from app.services import refresh

    def unreachable(url):
        raise OSError("offline")

    service = loader.get_service("epassport")
    first = refresh.check_service(service, previous=None, fetcher=lambda url: b"page", robots_allowed=lambda url: True)

    offline = refresh.check_service(service, previous=first, fetcher=unreachable, robots_allowed=lambda url: True)
    assert offline["status"] == "unreachable"
    # The last known hash survives, so a later change is still detected.
    assert offline["hashes"] == first["hashes"]

    blocked = refresh.check_service(service, previous=None, fetcher=unreachable, robots_allowed=lambda url: False)
    assert blocked["status"] == "not_checked"
    assert blocked["last_checked"] is None


def test_source_check_reports_partial_when_only_some_pages_are_read():
    from app.services import refresh

    service = loader.get_service("epassport")
    broken = refresh.service_urls(service)[0]

    def fetch(url):
        if url == broken:
            raise OSError("offline")
        return b"page"

    result = refresh.check_service(service, previous=None, fetcher=fetch, robots_allowed=lambda url: True)
    assert result["status"] == "partial"
    assert result["unreachable_urls"] == [broken]


def test_pending_review_survives_a_later_unchanged_check():
    from app.services import refresh

    service = loader.get_service("epassport")
    allow = lambda url: True  # noqa: E731
    first = refresh.check_service(service, previous=None, fetcher=lambda url: b"old", robots_allowed=allow)
    changed = refresh.check_service(service, previous=first, fetcher=lambda url: b"new", robots_allowed=allow)
    later = refresh.check_service(service, previous=changed, fetcher=lambda url: b"new", robots_allowed=allow)
    assert later["status"] == "unchanged"
    assert later["pending_review"] is True


def test_offline_catalog_copy_matches_the_live_guides():
    """The site falls back to this file when the API is down."""
    import json
    from pathlib import Path

    path = Path(__file__).resolve().parents[3] / "frontend" / "public" / "services" / "catalog.json"
    offline = {item["service_id"]: item for item in json.loads(path.read_text(encoding="utf-8"))["services"]}
    live = {item["service_id"]: item for item in client.get("/api/services").json()["services"]}
    assert set(offline) == set(live)
    for service_id, service in live.items():
        for field in ("summary_bn", "summary_en", "source_url", "last_verified", "official_links", "tasks"):
            assert offline[service_id][field] == service[field], (service_id, field)


@pytest.mark.parametrize("service_id,event_bn,event_en", [
    ("birth_registration", "জন্ম", "birth"),
    ("death_registration", "মৃত্যু", "death"),
])
@pytest.mark.parametrize("task_id", ["correction", "reprint"])
def test_corrections_and_reprints_go_to_the_registering_office(service_id, event_bn, event_en, task_id):
    """Registrar General's FAQ: no other office can correct or reprint."""
    tasks = client.get(f"/api/services/{service_id}").json()["tasks"]
    task = next(item for item in tasks if item["id"] == task_id)
    assert f"office where the {event_en} was registered" in " ".join(task["steps_en"])
    assert f"যে অফিসে {event_bn} নিবন্ধন হয়েছিল" in " ".join(task["steps_bn"])
    assert any("orgbdr.gov.bd" in link["url"] for link in task["official_links"])


def test_nid_registration_starts_at_sixteen_and_says_why():
    """Election Commission circular of 22 February 2026."""
    url = "/api/services/nid/checklist"
    body = {"task": "new_registration", "language": "en"}
    assert client.post(url, json={**body, "answers": {"age": 16}}).status_code == 200
    assert client.post(url, json={**body, "answers": {"age": 15}}).status_code in (400, 422)
    task = client.get("/api/services/nid").json()["tasks"][0]
    question = next(item for item in task["questions"] if item["field"] == "age")
    assert "16" in question["min_note_en"] and "১৬" in question["min_note_bn"]
    asked = client.post("/api/intake", json={"text": "new NID registration", "language": "en"}).json()
    assert asked["questions"][0]["min_note_en"] == question["min_note_en"]


def test_loader_rejects_a_minimum_note_in_one_language_only():
    service = copy.deepcopy(loader.get_service("nid"))
    del service["tasks"][0]["questions"][0]["min_note_bn"]
    with pytest.raises(loader.ServiceContractError):
        loader._validate_service(service, "nid")
