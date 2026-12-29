"""The API must stay responsive while one question waits on a slow provider."""
import asyncio
import threading

import httpx
from fastapi.testclient import TestClient

from app import main

QUESTION = {"question": "What is the passport fee?", "language": "en"}


def _respond_when_released(started: threading.Event, release: threading.Event, threads: list[str]):
    def respond(question, history, language, service_id, last_service_id=None):
        threads.append(threading.current_thread().name)
        started.set()
        assert release.wait(timeout=20), "the test never released the slow answer"
        return {
            "answer": "slow answer", "citations": [], "grounded": False,
            "answer_found": False, "retrieved_chunks": [], "generation_mode": "not_found",
            "llm_provider": "none", "llm_model": None,
        }
    return respond


def test_health_and_guides_answer_while_a_chat_question_is_in_progress(monkeypatch):
    started, release, threads = threading.Event(), threading.Event(), []
    monkeypatch.setattr(main.rag_chat, "respond", _respond_when_released(started, release, threads))
    monkeypatch.setattr(main, "_index_count", 7)

    async def scenario():
        transport = httpx.ASGITransport(app=main.app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            chat = asyncio.create_task(client.post("/api/copilot/chat", json=QUESTION))
            try:
                assert await asyncio.to_thread(started.wait, 10)
                health = await asyncio.wait_for(client.get("/health"), timeout=5)
                services = await asyncio.wait_for(client.get("/api/services"), timeout=5)
                assert not chat.done()
            finally:
                release.set()
            return health, services, await chat

    health, services, chat = asyncio.run(scenario())
    assert health.status_code == 200
    assert health.json()["index_count"] == 7
    assert services.status_code == 200
    assert chat.status_code == 200
    assert chat.json()["answer"] == "slow answer"


def test_every_question_runs_on_the_same_retrieval_thread(monkeypatch):
    """The cached embedder and Chroma client must not be shared across threads."""
    started, release, threads = threading.Event(), threading.Event(), []
    release.set()
    monkeypatch.setattr(main.rag_chat, "respond", _respond_when_released(started, release, threads))
    client = TestClient(main.app)
    for _ in range(3):
        assert client.post("/api/copilot/chat", json=QUESTION).status_code == 200
    assert len(set(threads)) == 1
    assert threads[0].startswith("retrieval")
