"""FastAPI entry point for the RepoLens workspace."""

import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from .analysis import answer, architecture, review_pull, static_review
from .chunking import Chunk
from .demo import DEMO, PATCHES, PULLS
from .github import GitHub, GitHubError, parse_repo
from .store import Store

logger = logging.getLogger("repolens")


class Connect(BaseModel):
    repository: str = Field(min_length=1, max_length=220)
    previous_snapshot_id: str | None = Field(default=None, pattern=r"^[0-9a-f]{40}$")


class Question(BaseModel):
    question: str = Field(min_length=1, max_length=1000, pattern=r"\S")


def metadata(repo):
    return {
        **{key: value for key, value in repo.items() if key != "files"},
        "files": [{"path": path, "lines": len(text.splitlines())} for path, text in sorted(repo["files"].items())],
        "generation": "ai" if not repo["demo"] and os.getenv("OPENAI_API_KEY") else "local",
    }


def create_app(*, data_dir=None, mongo_url=None, github_session=None):
    @asynccontextmanager
    async def lifespan(app):
        app.state.store = Store(Path(data_dir or os.getenv("DATA_DIR", "./data")),
                                os.getenv("MONGO_URL", "") if mongo_url is None else mongo_url)
        try:
            yield
        finally:
            if app.state.store.mongo is not None:
                app.state.store.mongo.close()

    app = FastAPI(title="RepoLens API", version="0.1.0", lifespan=lifespan)
    app.add_middleware(CORSMiddleware,
        allow_origins=os.getenv("CORS_ORIGINS", "http://localhost:5173").split(","),
        allow_methods=["GET", "POST"], allow_headers=["Content-Type"])

    @app.exception_handler(GitHubError)
    async def github_error(_request: Request, exc: GitHubError):
        return JSONResponse(status_code=exc.status, content={"detail": str(exc)})

    @app.exception_handler(Exception)
    async def internal_error(_request: Request, exc: Exception):
        logger.error("Workspace request failed", exc_info=exc)
        return JSONResponse(status_code=502, content={"detail": "The workspace operation failed. Check service settings and retry."})

    def snapshot(request, identifier):
        repo = request.app.state.store.get(identifier)
        if repo is None:
            raise HTTPException(404, "Snapshot not found. Reconnect the repository.")
        return repo

    @app.get("/api/health")
    def health():
        return {"status": "ok"}

    @app.post("/api/demo")
    def demo(request: Request):
        return metadata(request.app.state.store.save(DEMO))

    @app.post("/api/repositories", status_code=201)
    def connect(body: Connect, request: Request):
        store = request.app.state.store
        try:
            with (github_session or GitHub.session)() as client:
                repo = GitHub(client).snapshot(body.repository)
        except GitHubError as exc:
            if exc.status != 429 or body.previous_snapshot_id is None:
                raise
            name = parse_repo(body.repository)
            previous = store.get(body.previous_snapshot_id)
            if (previous is None or previous["demo"] or previous["name"].lower() != name.lower()
                    or store.embedder(previous)[0] != previous["embedding_provider"]):
                raise
            return JSONResponse(status_code=200, content={**metadata(previous), "refresh_deferred": True})
        return metadata(store.save(repo))

    @app.get("/api/repositories/{identifier}")
    def get_repo(identifier: str, request: Request):
        return metadata(snapshot(request, identifier))

    @app.get("/api/repositories/{identifier}/file")
    def file(identifier: str, request: Request, path: str = Query(max_length=1024)):
        repo = snapshot(request, identifier)
        if path not in repo["files"]:
            raise HTTPException(404, "File is outside this indexed snapshot.")
        text = repo["files"][path]
        return {"path": path, "text": text,
                "url": Chunk(path, 1, max(1, len(text.splitlines())), "").source(repo)["url"]}

    @app.post("/api/repositories/{identifier}/chat")
    def chat(identifier: str, body: Question, request: Request):
        return answer(request.app.state.store, snapshot(request, identifier), body.question)

    @app.post("/api/repositories/{identifier}/documentation")
    def documentation(identifier: str, request: Request):
        return answer(request.app.state.store, snapshot(request, identifier),
                      "README setup installation run tests entry point project routes service storage architecture",
                      documentation=True)

    @app.get("/api/repositories/{identifier}/architecture")
    def get_architecture(identifier: str, request: Request):
        return architecture(snapshot(request, identifier))

    @app.get("/api/repositories/{identifier}/pulls")
    def pulls(identifier: str, request: Request):
        repo = snapshot(request, identifier)
        if repo["demo"]:
            return PULLS
        with (github_session or GitHub.session)() as client:
            return GitHub(client).pulls(repo["name"])

    @app.post("/api/repositories/{identifier}/pulls/{number}/review")
    def pull_review(identifier: str, request: Request, number: int):
        if number < 1:
            raise HTTPException(422, "Enter a positive pull request number.")
        repo = snapshot(request, identifier)
        if repo["demo"]:
            if number != PULLS[0]["number"]:
                raise HTTPException(404, "Sample pull request not found.")
            title, count, files = PULLS[0]["title"], len(PATCHES), PATCHES
        else:
            with (github_session or GitHub.session)() as client:
                title, count, files = GitHub(client).pull_files(repo["name"], number)
        return review_pull(request.app.state.store, repo, title, count, files)

    @app.post("/api/repositories/{identifier}/scan")
    def scan(identifier: str, request: Request):
        return static_review(snapshot(request, identifier))

    return app


app = create_app()
