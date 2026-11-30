"""Read public GitHub snapshots and pull-request metadata without cloning code."""

import os
import re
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
        and parts.name.lower() not in {"package-lock.json", "composer.lock"}
        and (parts.suffix.lower() in SUFFIXES or parts.name in EXTENSIONLESS)
    )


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
        files = [
            entry for entry in tree["tree"]
            if entry["type"] == "blob" and entry["mode"] in {"100644", "100755"}
            and 0 < entry.get("size", 0) <= MAX_FILE_BYTES and eligible(entry["path"])
        ]
        files.sort(key=lambda e: (not e["path"].lower().startswith("readme"), e["path"].count("/"), e["path"]))

        def download(entry):
            path = entry["path"]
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
                return path, binary.decode("utf-8")
            except UnicodeDecodeError:
                return None

        with ThreadPoolExecutor(max_workers=4) as pool:
            documents = dict(item for item in pool.map(download, files[:MAX_FILES]) if item)
        return {
            "name": name, "description": meta.get("description") or "", "branch": branch,
            "sha": commit["sha"], "url": f"https://github.com/{name}", "files": documents,
            "truncated": tree.get("truncated", False) or len(files) > MAX_FILES,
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
