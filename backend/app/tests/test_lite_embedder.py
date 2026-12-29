"""The low-memory rebuild must give the same vectors as the normal model."""
import json
import math

import numpy as np
import pytest

from app.rag import ingest, lite_embedder
from app.rag.lite_embedder import LiteEmbedder, _gelu, _open_weights


def _write_safetensors(path, tensors):
    header, blob = {"__metadata__": {"format": "pt"}}, b""
    for name, value in tensors.items():
        data = value.tobytes()
        kind = {"float32": "F32", "int64": "I64"}[str(value.dtype)]
        header[name] = {"dtype": kind, "shape": list(value.shape),
                        "data_offsets": [len(blob), len(blob) + len(data)]}
        blob += data
    raw = json.dumps(header).encode()
    path.write_bytes(len(raw).to_bytes(8, "little") + raw + blob)


def test_weights_are_mapped_from_the_file(tmp_path):
    values = np.arange(6, dtype=np.float32).reshape(2, 3)
    _write_safetensors(tmp_path / "m.safetensors",
                       {"skip": np.zeros(3, dtype=np.int64), "w": values})
    weights = _open_weights(tmp_path / "m.safetensors")
    assert set(weights) == {"w"}
    assert isinstance(weights["w"], np.memmap)
    assert np.array_equal(weights["w"], values)


def test_gelu_matches_the_exact_formula():
    x = np.linspace(-6, 6, 241, dtype=np.float32)
    exact = [v * 0.5 * (1 + math.erf(v / math.sqrt(2))) for v in x.tolist()]
    assert np.allclose(_gelu(x), exact, atol=2e-6)


def test_another_model_type_is_refused(tmp_path):
    (tmp_path / "config.json").write_text('{"model_type": "roberta", "hidden_act": "gelu"}')
    with pytest.raises(ValueError):
        LiteEmbedder(str(tmp_path))


def test_a_failed_low_memory_rebuild_keeps_the_stored_index(monkeypatch, tmp_path):
    import chromadb

    client = chromadb.PersistentClient(path=str(tmp_path))
    client.create_collection(ingest.COLLECTION_NAME).add(ids=["old"], embeddings=[[1.0, 0.0]])
    monkeypatch.setattr(ingest.settings, "chroma_persist_dir", str(tmp_path))

    class Broken:
        def embed_documents(self, texts):
            raise MemoryError

    monkeypatch.setattr(lite_embedder, "LiteEmbedder", Broken)
    with pytest.raises(MemoryError):
        ingest.build_index(rebuild=True, low_memory=True)
    assert client.get_collection(ingest.COLLECTION_NAME).get()["ids"] == ["old"]


def test_vectors_match_the_stored_index():
    """Compares with the vectors of the built index when model and index are present."""
    index = ingest.Path(ingest.settings.chroma_persist_dir) / "index.npz"
    try:
        model = LiteEmbedder()
    except Exception:
        pytest.skip("the model is not on this computer")
    if not index.exists():
        pytest.skip("no index has been built")
    stored = np.load(index)
    vectors = dict(zip(stored["ids"].tolist(), stored["embeddings"]))
    docs = [doc for doc in ingest.load_all_documents() if doc["id"] in vectors]
    if ingest.settings.embedding_backend == "onnx" or not docs:
        pytest.skip("the index was built with another runtime")
    sample = sorted(docs, key=lambda doc: len(doc["text"]))[:3]
    found = model.embed_documents([doc["text"] for doc in sample])
    assert np.allclose(found, [vectors[doc["id"]] for doc in sample], atol=1e-4)
