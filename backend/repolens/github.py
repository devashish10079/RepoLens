"""Read public GitHub snapshots and pull-request metadata without cloning code."""

import os
import re
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from pathlib import PurePosixPath
from urllib.parse import quote

import httpx

REPO = re.compile(r"(?:https://github\.com/)?([A-Za-z0-9][A-Za-z0-9-]{0,38})/([A-Za-z0-9_.-]{1,100})/?", re.I)
SUFFIXES = {".py", ".ts", ".tsx", ".js", ".jsx", ".md", ".go", ".rs", ".java", ".rb", ".json", ".yaml", ".yml", ".toml", ".sql", ".html", ".css"}
IGNORED = {"node_modules", "vendor", "dist", "build", ".git", ".venv", "coverage"}
EXTENSIONLESS = {"README", "LICENSE", "COPYING", "Makefile", "Dockerfile"}
MAX_FILES = 40
MAX_FILE_BYTES = 48_000
MAX_PR_FILES = 100
SOURCE_SUFFIXES = {".py", ".ts", ".tsx", ".js", ".jsx", ".go", ".rs", ".java", ".rb", ".sql"}
ENTRY_FILES = {
    "app.py", "main.py", "manage.py", "server.py", "app.ts", "index.ts", "main.ts", "main.tsx",
    "app.js", "index.js", "main.js", "main.jsx", "server.js", "server.ts", "main.go", "main.rs",
}
TEST_FOLDERS = {"test", "tests", "__tests__", "spec", "specs"}


class GitHubError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status


def parse_repo(value: str) -> str:
    match = REPO.fullmatch(value.strip())
    if not match:
        raise GitHubError(422, "Enter a public GitHub URL or owner/repository.")
    owner, name = match.groups()
    name = name.removesuffix(".git")
    if name in {"", ".", ".."}:
        raise GitHubError(422, "Enter a valid GitHub repository name.")
    return f"{owner}/{name}"


def eligible(path: str) -> bool:
    parts = PurePosixPath(path)
    return (
        not any(part.lower() in IGNORED or part.lower().startswith(".env") for part in parts.parts)
        and parts.name.lower() not in {"package-lock.json", "pnpm-lock.yaml", "composer.lock"}
        and (parts.suffix.lower() in SUFFIXES or parts.name in EXTENSIONLESS)
    )


def file_group(path: str) -> str:
    parts = PurePosixPath(path.lower())
    if parts.suffix in SOURCE_SUFFIXES:
        if (TEST_FOLDERS.intersection(parts.parts[:-1]) or parts.name.startswith("test_")
                or parts.stem.endswith(("_test", ".test", ".spec"))):
            return "tests"
        if len(parts.parts) <= 3 and parts.name in ENTRY_FILES:
            return "entry"
        return "source"
    if len(parts.parts) == 1 and parts.stem == "readme":
        return "entry"
    return "other"


def record_skip(skipped, reason, path):
    bucket = skipped.setdefault(reason, {"count": 0, "examples": []})
    bucket["count"] += 1
    if len(bucket["examples"]) < 4:
        bucket["examples"].append(path)


def select_files(entries):
    groups = {name: deque() for name in ("entry", "source", "tests", "other")}
    skipped = {}
    for entry in sorted(entries, key=lambda item: item["path"]):
        path = entry["path"]
        if entry["type"] == "tree":
            continue
        if entry["type"] != "blob" or entry["mode"] not in {"100644", "100755"}:
            record_skip(skipped, "non_regular", path)
        elif not eligible(path):
            record_skip(skipped, "excluded", path)
        elif entry.get("size", 0) > MAX_FILE_BYTES:
            record_skip(skipped, "too_large", path)
        elif not entry.get("size", 0):
            record_skip(skipped, "empty", path)
        else:
            groups[file_group(path)].append(path)

    entry_points = sorted(groups["entry"], key=lambda path: (
        len(PurePosixPath(path).parts) != 1 or PurePosixPath(path).stem.lower() != "readme",
        path.count("/"),
        path,
    ))
    chosen = entry_points[:6]
    groups["entry"] = deque(entry_points[6:])
    # Keep giving tests and supporting files a turn when source files fill the tree.
    turn_order = ("source", "source", "tests", "source", "entry", "other")
    while len(chosen) < MAX_FILES and any(groups.values()):
        for group in turn_order:
            if len(chosen) == MAX_FILES:
                break
            if groups[group]:
                chosen.append(groups[group].popleft())
    for paths in groups.values():
        for path in paths:
            record_skip(skipped, "file_limit", path)
    return chosen, skipped


class GitHub:
    def __init__(self, client: httpx.Client):
        self.client = client

    @classmethod
    def session(cls):
        headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}
        if token := os.getenv("GITHUB_TOKEN"):
            headers["Authorization"] = f"Bearer {token}"
        return httpx.Client(base_url="https://api.github.com", headers=headers, timeout=15)

    def get(self, path: str, **params):
        try:
            response = self.client.get(path, params=params)
        except httpx.RequestError as exc:
            raise GitHubError(502, "GitHub could not be reached. Try again.") from exc
        if response.status_code in {403, 429} and (
            response.headers.get("x-ratelimit-remaining") == "0" or response.status_code == 429
        ):
            raise GitHubError(429, "GitHub rate limit reached. Try again later or configure GITHUB_TOKEN.")
        if response.status_code in {404, 409}:
            raise GitHubError(404, "GitHub resource is unavailable, private, or empty.")
        if response.is_error:
            raise GitHubError(502, f"GitHub returned HTTP {response.status_code}.")
        return response.json()

    def snapshot(self, repository: str):
        meta = self.get(f"/repos/{parse_repo(repository)}")
        if meta["private"]:
            raise GitHubError(404, "RepoLens indexes public repositories only.")
        name, branch = meta["full_name"], meta["default_branch"]
        commit = self.get(f"/repos/{name}/commits/{quote(branch, safe='')}")
        tree = self.get(f"/repos/{name}/git/trees/{commit['commit']['tree']['sha']}", recursive=1)
        chosen, skipped = select_files(tree["tree"])

        def download(path):
            raw_url = f"https://raw.githubusercontent.com/{name}/{commit['sha']}/{quote(path, safe='/')}"
            request = self.client.build_request("GET", raw_url)
            request.headers.pop("Authorization", None)
            request.headers.pop("X-GitHub-Api-Version", None)
            request.headers["Accept"] = "*/*"
            try:
                response = self.client.send(request, follow_redirects=False)
            except httpx.RequestError as exc:
                raise GitHubError(502, "GitHub source files could not be reached. Try again.") from exc
            if response.status_code != 200:
                raise GitHubError(502, f"GitHub could not serve an indexed file (HTTP {response.status_code}).")
            binary = response.content
            if len(binary) > MAX_FILE_BYTES or b"\x00" in binary:
                return None
            try:
                return binary.decode("utf-8")
            except UnicodeDecodeError:
                return None

        documents = {}
        with ThreadPoolExecutor(max_workers=4) as pool:
            for path, downloaded in zip(chosen, pool.map(download, chosen)):
                if downloaded is None:
                    record_skip(skipped, "unreadable", path)
                else:
                    documents[path] = downloaded
        coverage = {"limit": MAX_FILES, "tree_truncated": tree.get("truncated", False), "skipped": skipped}
        return {
            "name": name, "description": meta.get("description") or "", "branch": branch,
            "sha": commit["sha"], "url": f"https://github.com/{name}", "files": documents,
            "coverage": coverage,
            "truncated": coverage["tree_truncated"] or "file_limit" in skipped,
            "demo": False,
        }

    def pulls(self, name: str):
        pulls = self.get(f"/repos/{name}/pulls", state="open", per_page=30)
        return [{"number": pr["number"], "title": pr["title"], "author": (pr.get("user") or {}).get("login", "unknown"),
                 "url": f"https://github.com/{name}/pull/{pr['number']}"} for pr in pulls]

    def pull_files(self, name: str, number: int):
        pr = self.get(f"/repos/{name}/pulls/{number}")
        files = self.get(f"/repos/{name}/pulls/{number}/files", per_page=MAX_PR_FILES)
        current = self.get(f"/repos/{name}/pulls/{number}")
        if (current["head"]["sha"], current["base"]["sha"]) != (pr["head"]["sha"], pr["base"]["sha"]):
            raise GitHubError(409, "The pull request changed while loading. Run the review again.")
        return pr["title"], current["changed_files"], files
