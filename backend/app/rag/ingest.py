"""Index source-tagged Markdown snapshots and verified service data into Chroma."""
import argparse
import hashlib
import json
import os
import re
import sys
import uuid
from pathlib import Path

if __name__ == "__main__" and "--low-memory" in sys.argv:
    # Read when NumPy loads. One thread per core reserves about 230 MB and is
    # far slower on a busy laptop.
    os.environ.setdefault("OPENBLAS_NUM_THREADS", "2")

from ..config import PROJECT_ROOT, settings
from .documents_answer import condition_label
from .retriever import COLLECTION_NAME, _embedder

CORPUS_DIR = PROJECT_ROOT / "corpus"
SERVICES_DIR = PROJECT_ROOT / "data" / "services"
SERVICES_INDEX = SERVICES_DIR / "index.json"
FEE_SCHEDULES = PROJECT_ROOT / "data" / "fee_schedules.json"
INDEX_VERSION = "7"
# Small batches keep the rebuild usable on a laptop with little free memory.
_EMBED_BATCH = 8


def _parse_markdown(path: Path) -> tuple[dict, str]:
    raw = path.read_text(encoding="utf-8")
    if not raw.startswith("---\n"):
        raise ValueError(f"Missing YAML-like front matter in {path.name}")
    _, front, body = raw.split("---", 2)
    metadata = {}
    for line in front.strip().splitlines():
        key, sep, value = line.partition(":")
        if sep:
            metadata[key.strip()] = value.strip().strip('"\'')
    for required in ("title", "source_url", "last_verified", "language", "section", "service_id"):
        if not metadata.get(required):
            raise ValueError(f"Missing {required} metadata in {path.name}")
    return metadata, body.strip()


_BOUNDARY_RE = re.compile(r"\n+|(?<=[।.!?;])\s+")


def _whole_start(text: str, start: int) -> int:
    """Move ``start`` forward to a line, sentence or word, never mid-word."""
    if start <= 0:
        return 0
    if text[start - 1] == "\n":
        return start
    match = _BOUNDARY_RE.search(text, start - 1)
    if match and match.end() < len(text):
        return match.end()
    space = text.find(" ", start - 1)
    return space + 1 if space != -1 else len(text)


def _whole_end(text: str, start: int, end: int) -> int:
    """Move ``end`` back to a line, sentence or word in the second half."""
    if end >= len(text):
        return len(text)
    middle = start + (end - start) // 2
    ends = [match.end() for match in _BOUNDARY_RE.finditer(text, middle, end)]
    if ends:
        return ends[-1]
    space = text.rfind(" ", middle, end)
    return space + 1 if space != -1 else end


def _chunks(text: str, max_chars: int = 1200, overlap: int = 180) -> list[str]:
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    chunks, current = [], ""
    for paragraph in paragraphs:
        if len(paragraph) > max_chars:
            if current:
                chunks.append(current)
                current = ""
            start = 0
            while start < len(paragraph):
                end = _whole_end(paragraph, start, start + max_chars)
                chunks.append(paragraph[start:end].strip())
                if end >= len(paragraph):
                    break
                # The overlap starts at a whole line or word before the cut.
                start = max(start + 1, min(_whole_start(paragraph, end - overlap), end))
            continue
        candidate = f"{current}\n\n{paragraph}" if current else paragraph
        if len(candidate) > max_chars and current:
            chunks.append(current)
            tail = current[_whole_start(current, len(current) - overlap):].strip()
            current = f"{tail}\n\n{paragraph}" if tail else paragraph
        else:
            current = candidate
    if current:
        chunks.append(current)
    return chunks


def load_corpus() -> list[dict]:
    docs = []
    for path in sorted(CORPUS_DIR.glob("*.md")):
        metadata, body = _parse_markdown(path)
        metadata["source_title"] = metadata["title"]
        for i, text in enumerate(_chunks(body, max_chars=650, overlap=100)):
            source_key = f"{metadata['source_url']}|{i}|{hashlib.sha256(text.encode()).hexdigest()}"
            docs.append({"id": str(uuid.uuid5(uuid.NAMESPACE_URL, source_key)), "text": text, "metadata": metadata})
    if not docs:
        raise RuntimeError(f"No source Markdown files found in {CORPUS_DIR}")
    return docs


def _add(
    docs: list[dict],
    *,
    service_id: str,
    section: str,
    title: str,
    text: str,
    source_url: str,
    last_verified: str,
    source_type: str,
    key: str,
    language: str = "bn+en",
) -> None:
    # A long text is cut at whole lines and every part keeps the heading, so a
    # continued list still says which service and task it belongs to.
    heading = text.strip().split("\n", 1)[0]
    for index, chunk in enumerate(_chunks(text, overlap=0)):
        if index and " — " in heading:
            chunk = f"{heading}\n{chunk}"
        source_key = f"{service_id}|{section}|{source_type}|{key}|{index}|{language}|{hashlib.sha256(chunk.encode()).hexdigest()}"
        docs.append({
            "id": str(uuid.uuid5(uuid.NAMESPACE_URL, source_key)),
            "text": chunk,
            "metadata": {
                "service_id": service_id,
                "section": section,
                "title": title,
                "source_title": title,
                "source_url": source_url,
                "last_verified": last_verified,
                "language": language,
                "source_type": source_type,
            },
        })


def _add_pair(
    docs: list[dict],
    *,
    en_text: str,
    bn_text: str,
    en_title: str,
    bn_title: str,
    **kwargs,
) -> None:
    """Index the same fact once per language.

    A bilingual chunk shown verbatim by the no-key extractive path mixes
    scripts; splitting at index time keeps every excerpt in the language of the
    request. The two chunks share the same source URL and verification date.
    """
    key = kwargs.pop("key")
    _add(docs, text=en_text, title=en_title, language="en", key=f"{key}:en", **kwargs)
    _add(docs, text=bn_text, title=bn_title, language="bn", key=f"{key}:bn", **kwargs)


def _need_text(reference: dict, task: dict, language: str) -> str:
    """When a listed document is needed, in the words citizens see."""
    is_bn = language == "bn"
    conditions = [condition_label(item, task, language) for item in reference.get("conditions", [])]
    if conditions:
        joined = (" এবং " if is_bn else " and ").join(conditions)
        return f"{joined} লাগবে।" if is_bn else f"Needed {joined}."
    if reference.get("required") is False:
        return "শুধু প্রযোজ্য হলে লাগবে।" if is_bn else "Needed only if it applies to you."
    return "প্রয়োজনীয়।" if is_bn else "Required."


def load_service_documents() -> list[dict]:
    """Turn the validated service JSON into citable retrieval chunks.

    This is the missing bridge between the deterministic guide data and the
    copilot. Every chunk keeps its service id, official URL and review date so
    the verifier can reject unsupported citations.
    """
    if not SERVICES_INDEX.exists():
        return []
    index = json.loads(SERVICES_INDEX.read_text(encoding="utf-8"))
    docs: list[dict] = []
    for entry in index.get("services", []):
        if not entry.get("enabled"):
            continue
        path = SERVICES_DIR / entry["data_file"]
        if not path.exists():
            continue
        service = json.loads(path.read_text(encoding="utf-8"))
        service_id = service["service_id"]
        name_en = service["service_name_en"]
        name_bn = service["service_name_bn"]
        source_url = service["source_url"]
        verified = service["last_verified"]

        _add_pair(
            docs,
            service_id=service_id,
            section="overview",
            en_title=f"{name_en} — overview",
            bn_title=f"{name_bn} — সারসংক্ষেপ",
            en_text=(
                f"{name_en} — {service['authority_en']}\n\n"
                f"Summary: {service['summary_en']}\n\n"
                f"Official source: {source_url}. Last verified: {verified}."
            ),
            bn_text=(
                f"{name_bn} — {service['authority_bn']}\n\n"
                f"সারসংক্ষেপ: {service['summary_bn']}\n\n"
                f"সরকারি উৎস: {source_url}. সর্বশেষ যাচাই: {verified}."
            ),
            source_url=source_url,
            last_verified=verified,
            source_type="service_data",
            key="overview",
        )

        for document in service.get("documents", []):
            _add_pair(
                docs,
                service_id=service_id,
                section="documents",
                en_title=f"{name_en} — {document['label_en']}",
                bn_title=f"{name_bn} — {document['label_bn']}",
                en_text=(
                    f"{name_en} — document: {document['label_en']}\n"
                    f"{document['notes_en']}\n\n"
                    f"Source: {document['source_url']}. Last verified: {document['last_verified']}."
                ),
                bn_text=(
                    f"{name_bn} — নথি: {document['label_bn']}\n"
                    f"{document['notes_bn']}\n\n"
                    f"উৎস: {document['source_url']}. সর্বশেষ যাচাই: {document['last_verified']}."
                ),
                source_url=document["source_url"],
                last_verified=document["last_verified"],
                source_type="service_data",
                key=f"document:{document['id']}",
            )

        catalog = {document["id"]: document for document in service.get("documents", [])}
        for task in service.get("tasks", []):
            task_title = task["label_en"]
            _add_pair(
                docs,
                service_id=service_id,
                section="process",
                en_title=f"{name_en} — {task_title} steps",
                bn_title=f"{name_bn} — {task['label_bn']} ধাপ",
                en_text=(
                    f"{name_en} — {task_title}\n\n"
                    "Steps:\n" + "\n".join(
                        f"{index + 1}. {step}" for index, step in enumerate(task.get("steps_en", []))
                    )
                ),
                bn_text=(
                    f"{name_bn} — {task['label_bn']}\n\n"
                    "ধাপ:\n" + "\n".join(
                        f"{index + 1}. {step}" for index, step in enumerate(task.get("steps_bn", []))
                    )
                ),
                source_url=(task.get("official_links") or [{}])[0].get("url", source_url),
                last_verified=verified,
                source_type="service_data",
                key=f"task:{task['id']}:steps",
            )

            if task.get("warnings_en") or task.get("warnings_bn"):
                _add_pair(
                    docs,
                    service_id=service_id,
                    section="warnings",
                    en_title=f"{name_en} — {task_title} warnings",
                    bn_title=f"{name_bn} — {task['label_bn']} সতর্কতা",
                    en_text=(
                        f"{name_en} — {task_title}\n\n"
                        "Warnings:\n- " + "\n- ".join(task.get("warnings_en", []))
                    ),
                    bn_text=(
                        f"{name_bn} — {task['label_bn']}\n\n"
                        "সতর্কতা:\n- " + "\n- ".join(task.get("warnings_bn", []))
                    ),
                    source_url=(task.get("official_links") or [{}])[0].get("url", source_url),
                    last_verified=verified,
                    source_type="service_data",
                    key=f"task:{task['id']}:warnings",
                )

            if task.get("documents"):
                en_lines = [
                    f"{name_en} — {task_title}",
                    "Required documents for this task:",
                ]
                bn_lines = [
                    f"{name_bn} — {task['label_bn']}",
                    "এই কাজের প্রয়োজনীয় নথি:",
                ]
                for reference in task["documents"]:
                    document = catalog.get(reference["id"])
                    if not document:
                        continue
                    role_en = " (parent/guardian document)" if reference["id"] == "parent_nid" else ""
                    role_bn = " (পিতা-মাতা/অভিভাবকের নথি)" if reference["id"] == "parent_nid" else ""
                    en_lines.append(
                        f"- {document['label_en']}{role_en}. "
                        f"{document['notes_en']} {_need_text(reference, task, 'en')}"
                    )
                    bn_lines.append(
                        f"- {document['label_bn']}{role_bn}। "
                        f"{document['notes_bn']} {_need_text(reference, task, 'bn')}"
                    )
                en_lines.append(
                    "Steps:\n" + "\n".join(
                        f"{index + 1}. {step}" for index, step in enumerate(task.get("steps_en", []))
                    )
                )
                bn_lines.append(
                    "ধাপ:\n" + "\n".join(
                        f"{index + 1}. {step}" for index, step in enumerate(task.get("steps_bn", []))
                    )
                )
                referenced = [
                    catalog[reference["id"]]
                    for reference in task["documents"]
                    if reference["id"] in catalog
                ]
                has_photo_document = any(
                    "photo" in (document["id"] + " " + document["label_en"]).casefold()
                    and "photocopy" not in document["label_en"].casefold()
                    for document in referenced
                )
                all_steps = task.get("steps_en", []) + task.get("steps_bn", [])
                has_biometric_step = any(
                    "biometric" in step.casefold() or "বায়োমেট্রিক" in step
                    for step in all_steps
                )
                if not has_photo_document and has_biometric_step:
                    # Make the absence explicit so the answer model does not have
                    # to infer it, and so a "paper photo?" question is not left
                    # unanswered. This describes the verified checklist; it does
                    # not add a requirement.
                    en_lines.append(
                        "Photo note: this task's document list does not include a separate "
                        "paper photograph; the process includes biometric enrolment."
                    )
                    bn_lines.append(
                        "ছবি সংক্রান্ত নোট: এই কাজের নথির তালিকায় আলাদা কাগজের ছবি নেই; "
                        "প্রক্রিয়ায় বায়োমেট্রিক নিবন্ধন রয়েছে।"
                    )
                _add_pair(
                    docs,
                    service_id=service_id,
                    section="documents",
                    en_title=f"{name_en} — {task_title} documents",
                    bn_title=f"{name_bn} — {task['label_bn']} নথি",
                    en_text="\n".join(en_lines),
                    bn_text="\n".join(bn_lines),
                    source_url=source_url,
                    last_verified=verified,
                    source_type="service_data",
                    key=f"task:{task['id']}:documents",
                )
    return docs


def _selection_text(service: dict, selection: dict, language: str = "en") -> str:
    parameters = {parameter["id"]: parameter for parameter in service.get("parameters", [])}
    label_key = "label_bn" if language == "bn" else "label_en"
    parts = []
    for key, value in selection.items():
        parameter = parameters.get(key)
        label = value
        if parameter:
            label = next(
                (option[label_key] for option in parameter.get("options", []) if option["value"] == value),
                value,
            )
        parts.append(f"{parameter[label_key]}: {label}" if parameter else str(label))
    return "; ".join(parts)


# Plain names for the units a per-unit fee is counted in.
_UNIT_LABELS = {"years_late": ("বছর", "year")}


def _variable_fee_text(rule: dict, language: str) -> str:
    """Per-unit charges added to the total, such as the fee for expired years."""
    items = rule.get("variable_components")
    if not items:
        return ""
    if language == "bn":
        return "\nসঙ্গে যোগ হবে: " + "; ".join(
            f"{item['label_bn']} প্রতি {_UNIT_LABELS[item['unit_field']][0]} {item['amount_per_unit']} টাকা"
            for item in items
        ) + "।"
    return "\nAdded to the total: " + "; ".join(
        f"{item['label_en']} {item['amount_per_unit']} BDT per {_UNIT_LABELS[item['unit_field']][1]}"
        for item in items
    ) + "."


def load_fee_documents() -> list[dict]:
    """Index every verified fee rule so fee questions can be answered with a citation."""
    if not FEE_SCHEDULES.exists():
        return []
    data = json.loads(FEE_SCHEDULES.read_text(encoding="utf-8"))
    docs: list[dict] = []
    for service in data.get("services", []):
        if not service.get("available"):
            continue
        service_id = service["service_id"]
        label_en = service["label_en"]
        label_bn = service["label_bn"]
        for rule in service.get("fee_rules", []):
            selection_en = _selection_text(service, rule.get("selection", {}), "en")
            selection_bn = _selection_text(service, rule.get("selection", {}), "bn")
            components_en = "; ".join(
                f"{item['label_en']} {item['amount']} BDT"
                for item in rule.get("components", [])
            )
            components_bn = "; ".join(
                f"{item['label_bn']} {item['amount']} টাকা"
                for item in rule.get("components", [])
            )
            variable_en = _variable_fee_text(rule, "en")
            variable_bn = _variable_fee_text(rule, "bn")
            _add_pair(
                docs,
                service_id=service_id,
                section="fees",
                en_title=f"{label_en} fee — {selection_en or rule['id']}",
                bn_title=f"{label_bn} ফি — {selection_bn or rule['id']}",
                en_text=(
                    f"{label_en} — {selection_en or rule['id']}\n"
                    f"Total: {rule['total']} BDT.\n"
                    f"Components: {components_en}.{variable_en}\n"
                    f"{rule.get('notes_en', '')}\n"
                    f"Scope: {service.get('scope_note_en', '')}\n"
                    f"Source: {service['source_url']}. Last verified: {service['last_verified']}."
                ),
                bn_text=(
                    f"{label_bn} — {selection_bn or rule['id']}\n"
                    f"মোট: {rule['total']} টাকা।\n"
                    f"ফির বিবরণ: {components_bn}।{variable_bn}\n"
                    f"{rule.get('notes_bn', '')}\n"
                    f"পরিধি: {service.get('scope_note_bn', '')}\n"
                    f"উৎস: {service['source_url']}. সর্বশেষ যাচাই: {service['last_verified']}."
                ),
                source_url=service["source_url"],
                last_verified=service["last_verified"],
                source_type="fee_schedule",
                key=f"fee:{rule['id']}",
            )
    return docs


def load_all_documents() -> list[dict]:
    docs = load_corpus() + load_service_documents() + load_fee_documents()
    if not docs:
        raise RuntimeError("No indexable source documents were found")
    return docs


def export_numpy_index(collection=None, export_dir: str | None = None) -> int:
    """Write the exact ``index.npz`` the low-memory vector store serves from.

    Runs automatically after every rebuild and also after a no-op boot of a
    missing export, so the ``.chroma`` directory is always servable through
    ``VECTOR_STORE=numpy`` without a second embedding pass.
    """
    import json as _json

    import numpy as np

    target = Path(export_dir or settings.chroma_persist_dir)
    if collection is None:
        import chromadb

        collection = chromadb.PersistentClient(path=str(target)).get_collection(COLLECTION_NAME)
    data = collection.get(include=["documents", "metadatas", "embeddings"])
    if not data.get("ids"):
        raise RuntimeError("Cannot export an empty index")
    embeddings = np.asarray(data["embeddings"], dtype=np.float32)
    np.savez_compressed(
        target / "index.npz",
        ids=np.array(data["ids"], dtype=np.str_),
        embeddings=embeddings,
    )
    chunks = [
        {"text": document, "metadata": metadata}
        for document, metadata in zip(data["documents"], data["metadatas"])
    ]
    (target / "chunks.json").write_text(
        _json.dumps(chunks, ensure_ascii=False), encoding="utf-8"
    )
    return len(data["ids"])


def _is_current(collection, docs: list[dict]) -> bool:
    """True when the stored passages are exactly the current ones.

    Ids contain a hash of the text and the metadata holds the source and review
    date, so this also catches a half-written index and an outdated one.
    """
    if (collection.metadata or {}).get("index_version") != INDEX_VERSION:
        return False
    stored = collection.get(include=["metadatas"])
    return dict(zip(stored["ids"], stored["metadatas"])) == {item["id"]: item["metadata"] for item in docs}


def build_index(rebuild: bool = False, low_memory: bool = False) -> int:
    import chromadb

    docs = load_all_documents()
    client = chromadb.PersistentClient(path=settings.chroma_persist_dir)
    collection = None
    try:
        collection = client.get_collection(COLLECTION_NAME)
    except Exception:
        collection = None

    if collection is not None and not rebuild and _is_current(collection, docs):
        export_path = Path(settings.chroma_persist_dir) / "index.npz"
        if not export_path.exists():
            export_numpy_index(collection)
        return collection.count()

    # Embedding is the slow, memory-heavy part. Finish it before touching the
    # stored index, so a crash here leaves the previous one in place.
    if low_memory:
        from .lite_embedder import LiteEmbedder

        model, step = LiteEmbedder(), len(docs)
    else:
        model, step = _embedder(), _EMBED_BATCH
    batches = []
    for offset in range(0, len(docs), step):
        batch = docs[offset:offset + step]
        batches.append((batch, model.embed_documents([item["text"] for item in batch]).tolist()))

    if collection is not None:
        try:
            client.delete_collection(COLLECTION_NAME)
        except Exception:
            pass
    collection = client.create_collection(
        COLLECTION_NAME,
        metadata={"hnsw:space": "cosine", "index_version": INDEX_VERSION},
    )
    for batch, vectors in batches:
        collection.upsert(
            ids=[item["id"] for item in batch],
            documents=[item["text"] for item in batch],
            metadatas=[item["metadata"] for item in batch],
            embeddings=vectors,
        )
    export_numpy_index(collection)
    return collection.count()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rebuild", action="store_true", help="replace the current collection")
    parser.add_argument("--low-memory", action="store_true",
                        help="same result without PyTorch, in under 500 MB (slower)")
    args = parser.parse_args()
    print(f"Indexed {build_index(rebuild=args.rebuild, low_memory=args.low_memory)} source chunks")
