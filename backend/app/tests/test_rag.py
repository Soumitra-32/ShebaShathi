from app.rag import retriever, verifier


def _chunk(chunk_id="chunk-1", text="Express fee is 6325 taka."):
    return {"id": chunk_id, "text": text, "score": 0.9, "metadata": {
        "section": "fees", "source_url": "https://www.epassport.gov.bd/instructions/passport-fees",
        "last_verified": "2026-10-15", "title": "Official fee schedule",
    }}


class FakeCollection:
    def __init__(self):
        self.calls: list[dict | None] = []

    def count(self):
        return 2

    def query(self, **kwargs):
        self.calls.append(kwargs.get("where"))
        return {"ids": [["chunk-1", "chunk-2"]],
                "documents": [["Express fee is 6325 taka.", "Regular fee is 4025 taka."]],
                "metadatas": [[_chunk()["metadata"], _chunk("chunk-2")["metadata"]]],
                "distances": [[0.1, 0.7]]}


def test_retrieval_returns_chunk_ids_scores_and_applies_min_similarity(monkeypatch):
    collection = FakeCollection()
    monkeypatch.setattr(retriever, "_collection", lambda: collection)
    monkeypatch.setattr(retriever, "embed_query", lambda query: [0.1, 0.2])
    docs = retriever.retrieve("What is the express fee?", min_score=0.5)
    assert len(docs) == 1
    assert docs[0]["id"] == "chunk-1"
    assert docs[0]["score"] == 0.9
    assert docs[0]["metadata"]["source_url"].startswith("https://")
    # The section hint is a boost, not a gate: both the focused and the
    # unfiltered query run and their results are merged.
    assert {"section": "fees"} in collection.calls
    assert None in collection.calls


def test_retrieval_queries_a_real_persistent_chroma_collection(tmp_path, monkeypatch):
    import chromadb

    client = chromadb.PersistentClient(path=str(tmp_path / "chroma"))
    collection = client.create_collection("rag_test", metadata={"hnsw:space": "cosine"})
    collection.add(
        ids=["close-fee", "unrelated-fee"],
        documents=["Express delivery costs 6325 taka.", "Regular delivery takes 15 working days."],
        metadatas=[_chunk()["metadata"], _chunk("other")["metadata"]],
        embeddings=[[1.0, 0.0], [0.0, 1.0]],
    )
    monkeypatch.setattr(retriever, "_collection", lambda: collection)
    monkeypatch.setattr(retriever, "embed_query", lambda query: [1.0, 0.0])

    docs = retriever.retrieve("What is the fee?", top_k=2, min_score=0.5)

    assert [doc["id"] for doc in docs] == ["close-fee"]
    assert docs[0]["score"] == 1.0


def _where_language(where):
    if not where:
        return None
    if isinstance(where, dict) and "language" in where:
        return where["language"]
    if isinstance(where, dict) and "$and" in where:
        for item in where["$and"]:
            if isinstance(item, dict) and "language" in item:
                return item["language"]
    return None


def test_retrieval_prefers_the_requested_language(monkeypatch):
    calls = []

    class LanguageCollection:
        def count(self):
            return 3

        def query(self, **kwargs):
            calls.append(kwargs.get("where"))
            language = _where_language(kwargs.get("where"))
            if language == "en":
                return {
                    "ids": [["en-chunk"]],
                    "documents": [["The previous passport is required."]],
                    "metadatas": [[{"section": "documents", "language": "en"}]],
                    "distances": [[0.1]],
                }
            return {
                "ids": [["bn-chunk"]],
                "documents": [["পূর্ববর্তী পাসপোর্ট প্রয়োজন।"]],
                "metadatas": [[{"section": "documents", "language": "bn"}]],
                "distances": [[0.1]],
            }

    monkeypatch.setattr(retriever, "_collection", lambda: LanguageCollection())
    monkeypatch.setattr(retriever, "embed_query", lambda query: [1.0, 0.0])
    docs = retriever.retrieve("What documents for renewal?", language="en")
    assert [doc["id"] for doc in docs] == ["en-chunk"]
    assert _where_language(calls[0]) == "en"


def test_retrieval_falls_back_when_the_requested_language_has_no_chunk(monkeypatch):
    calls = []

    class MissingEnglishCollection:
        def count(self):
            return 1

        def query(self, **kwargs):
            calls.append(kwargs.get("where"))
            if _where_language(kwargs.get("where")) == "en":
                return {"ids": [[]], "documents": [[]], "metadatas": [[]], "distances": [[]]}
            return {
                "ids": [["bn-chunk"]],
                "documents": [["পূর্ববর্তী পাসপোর্ট প্রয়োজন।"]],
                "metadatas": [[{"section": "documents", "language": "bn"}]],
                "distances": [[0.1]],
            }

    monkeypatch.setattr(retriever, "_collection", lambda: MissingEnglishCollection())
    monkeypatch.setattr(retriever, "embed_query", lambda query: [1.0, 0.0])
    docs = retriever.retrieve("What documents for renewal?", language="en")
    assert [doc["id"] for doc in docs] == ["bn-chunk"]
    assert len(calls) >= 2


def test_verifier_accepts_only_known_chunks_with_supported_numbers():
    answer = {"answer": "Express fee is 6325 taka.", "used_chunk_ids": ["chunk-1"], "retrieved_chunks": [_chunk()]}
    assert verifier.verify(answer)["grounded"] is True
    answer["answer"] = "Express fee is 9000 taka."
    result = verifier.verify(answer)
    assert result["grounded"] is False
    assert result["used_chunk_ids"] == []


def test_verifier_rejects_unknown_chunk_id_and_missing_metadata():
    answer = {"answer": "Fee is 6325 taka.", "used_chunk_ids": ["not-retrieved"], "retrieved_chunks": [_chunk()]}
    assert "unknown chunk id" in verifier.verify(answer)["issues"]
    chunk = _chunk()
    chunk["metadata"].pop("source_url")
    answer.update(used_chunk_ids=["chunk-1"], retrieved_chunks=[chunk])
    assert "missing verified source metadata" in verifier.verify(answer)["issues"]


def test_generation_without_documents_does_not_claim_grounding(monkeypatch):
    from app.rag import generator
    monkeypatch.setattr(generator.llm, "is_configured", lambda: False)
    answer = generator.generate("Unknown question", docs=[])
    assert answer["answer"] == ""
    assert answer["used_chunk_ids"] == []
    assert answer["generation_mode"] == "unavailable"


def test_verifier_rejects_url_not_present_in_cited_source():
    answer = {"answer": "Use https://fake.example/claim for details.", "used_chunk_ids": ["chunk-1"], "retrieved_chunks": [_chunk()]}
    result = verifier.verify(answer)
    assert result["grounded"] is False
    assert "unsupported URL" in result["issues"]


def test_verifier_rejects_unsafe_advice_in_the_generated_answer():
    answer = {
        "answer": "Use an agent to get this faster.",
        "used_chunk_ids": ["chunk-1"],
        "retrieved_chunks": [_chunk(text="Applications are submitted on the official portal.")],
    }
    result = verifier.verify(answer)
    assert result["grounded"] is False
    assert "unsafe advice" in result["issues"]


def test_list_markers_are_formatting_not_numeric_claims():
    chunk = _chunk(text="NID and BRC are accepted.")
    answer = {
        "answer": "১. NID\n২. BRC",
        "used_chunk_ids": ["chunk-1"],
        "retrieved_chunks": [chunk],
    }
    result = verifier.verify(answer)
    assert result["grounded"] is True
    assert "unsupported numeric claims" not in result["issues"]


def test_unsupported_number_is_still_rejected_after_list_marker_cleanup():
    chunk = _chunk(text="NID and BRC are accepted.")
    answer = {
        "answer": "1. NID\n2. BRC\n3. 9999 taka",
        "used_chunk_ids": ["chunk-1"],
        "retrieved_chunks": [chunk],
    }
    result = verifier.verify(answer)
    assert result["grounded"] is False
    assert "unsupported numeric claims" in result["issues"]


def test_inline_bangla_list_markers_are_formatting():
    chunk = _chunk(text="NID and BRC are accepted.")
    answer = {
        "answer": "প্রয়োজনীয় কাগজ: ১. NID; ২. BRC।",
        "used_chunk_ids": ["chunk-1"],
        "retrieved_chunks": [chunk],
    }
    result = verifier.verify(answer)
    assert result["grounded"] is True
    assert "unsupported numeric claims" not in result["issues"]
