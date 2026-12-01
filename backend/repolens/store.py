"""Persist repository snapshots and build a commit-scoped Chroma index."""

import hashlib
import json
import math
import os
import re
import tempfile
from collections import Counter
from pathlib import Path
from threading import Lock

import chromadb
from langchain_core.embeddings import Embeddings
from langchain_openai import OpenAIEmbeddings
from pymongo import MongoClient

from .chunking import Chunk, split


class LocalEmbeddings(Embeddings):
    """Deterministic feature hashing for offline use."""

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self.embed_query(text) for text in texts]

    def embed_query(self, text: str) -> list[float]:
        expanded = re.sub(r"([a-z])([A-Z])", r"\1 \2", text)
        vector = [0.0] * 768
        for term, count in Counter(re.findall(r"[^\W_]+", expanded.lower())).items():
            if len(term) < 2:
                continue
            digest = hashlib.blake2b(term.encode(), digest_size=8).digest()
            slot = int.from_bytes(digest, "big") % len(vector)
            vector[slot] += math.log1p(count) * (1 if digest[0] & 1 else -1)
        norm = math.sqrt(sum(value * value for value in vector)) or 1
        return [value / norm for value in vector]


class Store:
    def __init__(self, root: Path, mongo_url: str = ""):
        self.root = root
        root.mkdir(parents=True, exist_ok=True)
        self.vectors = chromadb.PersistentClient(path=str(root / "vectors"))
        self.mongo = MongoClient(mongo_url, serverSelectionTimeoutMS=4000) if mongo_url else None
        self.collection = self.mongo.repolens.snapshots if self.mongo is not None else None
        model = os.getenv("OPENAI_EMBEDDING_MODEL", "text-embedding-3-small")
        self.local = LocalEmbeddings()
        api_key = os.getenv("OPENAI_API_KEY")
        self.remote = OpenAIEmbeddings(model=model, api_key=api_key, request_timeout=30, max_retries=1) if api_key else None
        self.model = model
        self.lock = Lock()

    def embedder(self, repo):
        if self.remote is not None and not repo["demo"]:
            return f"openai:{self.model}", self.remote
        return "local:1", self.local

    def save(self, repo):
        with self.lock:
            provider, embedder = self.embedder(repo)
            version = "v2" if "coverage" in repo else "v1"
            key = hashlib.sha256(f"{version}:{repo['name'].lower()}:{repo['sha']}:{provider}".encode()).hexdigest()[:40]
            if existing := self.get(key):
                return existing
            chunks = [chunk for path, text in repo["files"].items() for chunk in split(path, text)]
            self.vectors.get_or_create_collection(key, embedding_function=None)
            collection = self.vectors.get_collection(key, embedding_function=None)
            for offset in range(0, len(chunks), 64):
                batch = chunks[offset:offset + 64]
                docs = [chunk.text for chunk in batch]
                collection.upsert(
                    ids=[str(i) for i in range(offset, offset + len(batch))],
                    documents=docs,
                    embeddings=embedder.embed_documents([f"{chunk.path}\n{chunk.text}" for chunk in batch]),
                    metadatas=[{"path": chunk.path, "start": chunk.start, "end": chunk.end,
                                "commit": repo["sha"]} for chunk in batch],
                )
            snapshot = {**repo, "id": key, "chunks": len(chunks), "embedding_provider": provider}
            if self.collection is not None:
                record = {**snapshot, "files": [{"path": path, "text": text} for path, text in repo["files"].items()]}
                self.collection.replace_one({"_id": key}, {"_id": key, "snapshot": record}, upsert=True)
            else:
                with tempfile.NamedTemporaryFile(dir=self.root, mode="w", delete=False, encoding="utf-8") as file:
                    temp_path = Path(file.name)
                    try:
                        json.dump(snapshot, file, ensure_ascii=False)
                        file.close()
                        temp_path.replace(self.root / f"{key}.json")
                    finally:
                        temp_path.unlink(missing_ok=True)
            return snapshot

    def get(self, key):
        if not re.fullmatch(r"[0-9a-f]{40}", key):
            return None
        if self.collection is not None:
            result = self.collection.find_one({"_id": key})
            if result is None:
                return None
            record = result["snapshot"]
            return {**record, "files": {file["path"]: file["text"] for file in record["files"]}}
        path = self.root / f"{key}.json"
        return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None

    def search(self, repo, query, limit=5):
        if not repo["chunks"]:
            return []
        provider, embedder = self.embedder(repo)
        if provider != repo["embedding_provider"]:
            raise ValueError("Embedding settings changed. Reconnect the repository.")
        collection = self.vectors.get_collection(repo["id"], embedding_function=None)
        result = collection.query(query_embeddings=[embedder.embed_query(query)], n_results=min(limit, repo["chunks"]))
        return [Chunk(meta["path"], meta["start"], meta["end"], text)
                for meta, text in zip(result["metadatas"][0], result["documents"][0])]
