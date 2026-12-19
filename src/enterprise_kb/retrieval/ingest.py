import argparse
import hashlib
import json
import re
import uuid
from pathlib import Path

import yaml

from .service import RetrievalService


def load_document(path):
    content = path.read_text(encoding="utf-8-sig").replace("\r\n", "\n")
    if not content.startswith("---\n") or "\n---\n" not in content[4:]:
        raise ValueError(f"Missing YAML front matter: {path}")
    metadata_text, body = content[4:].split("\n---\n", 1)
    metadata = yaml.safe_load(metadata_text)
    if not isinstance(metadata, dict) or any(not metadata.get(key) for key in ("title", "source", "version", "license")):
        raise ValueError(f"Document needs title, source, version and license: {path}")
    return {key: str(metadata[key]) for key in ("title", "source", "version", "license")}, body.strip()


def chunk_markdown(text, max_words=400, overlap_words=50):
    blocks = []
    current = []
    in_code = False
    for line in text.splitlines():
        fence = re.match(r"^\s*(`{3,}|~{3,})", line)
        if fence:
            if not in_code and current:
                blocks.append("\n".join(current).strip())
                current = []
            in_code = not in_code
            current.append(line)
            if not in_code:
                blocks.append("\n".join(current).strip())
                current = []
        elif not in_code and (not line.strip() or re.match(r"^#{1,6}\s", line)):
            if current:
                blocks.append("\n".join(current).strip())
                current = []
            if line.strip():
                current.append(line)
        else:
            current.append(line)
    if current:
        blocks.append("\n".join(current).strip())
    chunks, buffer = [], []
    for block in filter(None, blocks):
        if buffer and sum(len(part.split()) for part in buffer) + len(block.split()) > max_words:
            chunks.append("\n\n".join(buffer))
            last = buffer[-1]
            buffer = [" ".join(last.split()[-overlap_words:])] if not last.lstrip().startswith(("```", "~~~")) else []
        buffer.append(block)
    if buffer:
        chunks.append("\n\n".join(buffer))
    return chunks


class Ingestor:
    def __init__(self, service=None, manifest=Path("data/manifest.json")):
        self.service = service or RetrievalService()
        self.manifest = Path(manifest)

    def sync(self, directory, allow_empty=False):
        directory = Path(directory).resolve(strict=True)
        if not directory.is_dir():
            raise ValueError("Corpus must be a directory")
        files = sorted(directory.rglob("*.md"))
        if not files and not allow_empty:
            raise ValueError("Corpus is empty; use --allow-empty to delete indexed documents")
        scope = {"collection": self.service.endpoint, "directory": str(directory)}
        existing = self.service.client.get(self.service.endpoint)
        if existing.status_code == 404:
            dimension = self.service.embedder.get_sentence_embedding_dimension()
            self.service.request("PUT", "", {"vectors": {"dense": {"size": dimension, "distance": "Cosine"}}})
            state = {}
        else:
            existing.raise_for_status()
            if self.manifest.exists():
                saved = json.loads(self.manifest.read_text(encoding="utf-8"))
                if saved.get("scope") != scope or not isinstance(saved.get("documents"), dict):
                    raise ValueError("Manifest belongs to another corpus or collection")
                state = saved["documents"]
            elif existing.json()["result"].get("points_count", 0):
                raise ValueError("Collection is not empty and its manifest is missing")
            else:
                state = {}
        self.service.request("PUT", "/index?wait=true", {"field_name": "text", "field_schema": {"type": "text", "scoring": True}})
        documents = {}
        for path in files:
            document_id = path.relative_to(directory).as_posix()
            metadata, body = load_document(path)
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            documents[document_id] = (digest, metadata, body)
        counts = {"added": 0, "updated": 0, "deleted": 0, "unchanged": 0}
        for document_id, (digest, metadata, body) in documents.items():
            previous = state.get(document_id)
            if previous and previous["hash"] == digest:
                counts["unchanged"] += 1
                continue
            texts = chunk_markdown(body)
            if not texts:
                raise ValueError(f"Document is empty: {document_id}")
            vectors = self.service.embedder.encode(texts)
            points = []
            for text, vector in zip(texts, vectors, strict=True):
                chunk_hash = hashlib.sha256(text.encode("utf-8")).hexdigest()
                chunk_id = str(uuid.uuid5(uuid.NAMESPACE_URL, f"{document_id}:{chunk_hash}"))
                points.append({"id": chunk_id, "vector": {"dense": vector.tolist()}, "payload": {**metadata, "text": text, "document_id": document_id}})
            self.service.request("PUT", "/points?wait=true", {"points": points})
            ids = [point["id"] for point in points]
            stale = set(previous["ids"]) - set(ids) if previous else set()
            if stale:
                self.service.request("POST", "/points/delete?wait=true", {"points": sorted(stale)})
            state[document_id] = {"hash": digest, "ids": ids}
            self._save(state, scope)
            counts["updated" if previous else "added"] += 1
        for document_id in sorted(set(state) - set(documents)):
            self.service.request("POST", "/points/delete?wait=true", {"points": state[document_id]["ids"]})
            del state[document_id]
            self._save(state, scope)
            counts["deleted"] += 1
        return counts

    def _save(self, state, scope):
        self.manifest.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.manifest.with_suffix(self.manifest.suffix + ".tmp")
        temporary.write_text(json.dumps({"scope": scope, "documents": state}, ensure_ascii=False, indent=2), encoding="utf-8")
        temporary.replace(self.manifest)


def main():
    parser = argparse.ArgumentParser(description="Synchronize a Markdown corpus with Qdrant")
    parser.add_argument("--directory", type=Path, default=Path("data/documents"))
    parser.add_argument("--manifest", type=Path, default=Path("data/manifest.json"))
    parser.add_argument("--allow-empty", action="store_true")
    args = parser.parse_args()
    print(json.dumps(Ingestor(manifest=args.manifest).sync(args.directory, args.allow_empty)))


if __name__ == "__main__":
    main()
