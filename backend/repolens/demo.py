"""Bundled sample snapshot and pull request used by the offline workspace."""

import hashlib
import json

FILES = {
    "README.md": """# Atlas API

Atlas API is a small FastAPI service for listing and creating projects.
Requests enter through app/main.py and are dispatched to app/routes/projects.py.
ProjectService validates incoming names. ProjectRepository stores project records
in memory. Run the service with uvicorn app.main:app, or run tests with pytest.
The store resets when the service restarts.
""",
    "app/main.py": """from fastapi import FastAPI

from app.routes.projects import router

app = FastAPI(title="Atlas API")
app.include_router(router, prefix="/api")


@app.get("/health")
def health():
    return {"status": "ok"}
""",
    "app/routes/projects.py": """from fastapi import APIRouter, HTTPException

from app.schemas import ProjectInput
from app.services.projects import ProjectService

router = APIRouter(prefix="/projects")
service = ProjectService()


@router.get("/")
def list_projects():
    return service.list_projects()


@router.post("/", status_code=201)
def create_project(payload: ProjectInput):
    try:
        return service.create_project(payload.name)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
""",
    "app/schemas.py": """from pydantic import BaseModel


class ProjectInput(BaseModel):
    name: str
""",
    "app/services/projects.py": """from app.storage import ProjectRepository


class ProjectService:
    def __init__(self):
        self.repository = ProjectRepository()

    def list_projects(self):
        return self.repository.all()

    def create_project(self, name):
        name = name.strip()
        if not name:
            raise ValueError("Project name is required")
        return self.repository.add(name)
""",
    "app/storage.py": """from itertools import count


class ProjectRepository:
    def __init__(self):
        self.records = []
        self.ids = count(1)

    def all(self):
        return list(self.records)

    def add(self, name):
        record = {"id": next(self.ids), "name": name}
        self.records.append(record)
        return record
""",
    "tests/test_projects.py": """import pytest

from app.services.projects import ProjectService


def test_create_project_trims_the_name():
    service = ProjectService()
    assert service.create_project("  Atlas  ")["name"] == "Atlas"


def test_create_project_requires_name():
    with pytest.raises(ValueError):
        ProjectService().create_project("   ")
""",
}
DEMO = {
    "name": "northstar/atlas-api", "description": "A small FastAPI service for managing projects.",
    "branch": "main", "sha": hashlib.sha1(json.dumps(FILES, sort_keys=True).encode()).hexdigest(),
    "url": None, "files": FILES, "truncated": False, "demo": True,
}
PULLS = [{"number": 12, "title": "Add project import endpoint", "author": "atlas-maintainer", "url": None}]
PATCHES = [{
    "filename": "app/routes/projects.py",
    "patch": """@@ -18,3 +18,13 @@ def create_project(payload: ProjectInput):
         return service.create_project(payload.name)
     except ValueError as exc:
         raise HTTPException(status_code=422, detail=str(exc)) from exc
+
+
+@router.post("/import")
+def import_projects(items: list[ProjectInput]):
+    try:
+        for item in items:
+            service.create_project(item.name)
+    except:
+        pass
+    return {"status": "imported"}""",
}]
