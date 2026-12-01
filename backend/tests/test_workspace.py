import httpx
import pytest
from fastapi.testclient import TestClient

from repolens.analysis import Answer, added_lines, generate
from repolens.chunking import split
from repolens.github import MAX_FILES, GitHubError, parse_repo, select_files
from repolens.main import create_app


@pytest.mark.parametrize("value", ["http://github.com/a/b", "octocat/..", "https://example.com/a/b",
                                   "https://github.com/a/b/issues", "https://github.com@other/a/b"])
def test_repository_rejects_other_hosts_and_invalid_routes(value):
    with pytest.raises(GitHubError, match="GitHub repository|GitHub URL"):
        parse_repo(value)


def test_source_chunks_record_tree_sitter_boundaries_and_large_lines():
    for filename, code in [("main.py", "def entry():\n    return 1"),
                           ("main.js", "function entry() { return 1; }"),
                           ("main.tsx", "export function Entry() { return <div />; }")]:
        chunks = split(filename, "timeout = 20\n\n" + code)
        assert [chunk.start for chunk in chunks] == [1, 3]
        assert chunks[-1].text == code
    chunk, = split("notes.md", "z" * 6000)
    assert (chunk.start, chunk.end, len(chunk.text)) == (1, 1, 4000)


def test_added_lines_follow_the_new_file_across_hunks():
    patch = "@@ -4,3 +4,3 @@\n context\n-removed\n+added\n tail\n@@ -15,0 +16 @@\n+last"
    assert list(added_lines(patch)) == [(5, "added"), (16, "last")]


def test_demo_end_to_end(tmp_path, monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    with TestClient(create_app(data_dir=tmp_path, mongo_url="")) as client:
        assert client.get("/api/health").json() == {"status": "ok"}
        sample = client.post("/api/demo").json()
        assert sample["demo"] and len(sample["files"]) == 7 and sample["chunks"] > 7
        assert client.post("/api/demo").json() == sample
        root = f"/api/repositories/{sample['id']}"
        file = client.get(f"{root}/file", params={"path": "app/services/projects.py"}).json()
        assert "class ProjectService" in file["text"]
        assert client.get(f"{root}/file", params={"path": "../README.md"}).status_code == 404

        response = client.post(f"{root}/chat", json={"question": "Where are project records stored?"}).json()
        assert response["mode"] == "local"
        assert any(source["path"] == "app/storage.py" for source in response["sources"])
        assert all(source["start"] <= source["end"] for source in response["sources"])
        assert client.post(f"{root}/chat", json={"question": " "}).status_code == 422
        unmatched = client.post(f"{root}/chat", json={"question": "zzyzx quux qzbab"}).json()
        assert unmatched["sources"] == []
        assert client.post(f"{root}/documentation").json()["sources"]
        graph = client.get(f"{root}/architecture").json()
        assert "app/routes" in graph["groups"] and graph["connections"] >= 3

        assert client.get(f"{root}/pulls").json()[0]["number"] == 12
        review = client.post(f"{root}/pulls/12/review").json()
        assert [(f["rule"], f["line"]) for f in review["findings"]] == [("E722", 28)]
        assert client.post(f"{root}/pulls/13/review").status_code == 404
        scan = client.post(f"{root}/scan").json()
        assert scan["mode"] == "Ruff + Bandit" and scan["reviewed_files"] == 6

    with TestClient(create_app(data_dir=tmp_path, mongo_url="")) as client:
        assert client.get(root).json() == sample


def test_public_github_snapshot_and_pull_requests(tmp_path, monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    repo = "/repos/acme/lens"
    sha = "f" * 40
    paths = {
        repo: {"private": False, "full_name": "acme/lens", "default_branch": "main"},
        f"{repo}/commits/main": {"sha": sha, "commit": {"tree": {"sha": "tree"}}},
        f"{repo}/git/trees/tree": {"tree": [
            {"path": "src/hello world.py", "size": 50, "type": "blob", "mode": "100644", "sha": "code"},
            {"path": ".env.json", "size": 40, "type": "blob", "mode": "100644", "sha": "ignored"},
            {"path": "link.py", "size": 10, "type": "blob", "mode": "120000", "sha": "ignored"},
        ]},
        f"{repo}/pulls": [{"number": 3, "title": "Greeting update", "user": {"login": "developer"}}],
        f"{repo}/pulls/3": {"title": "Greeting update", "head": {"sha": "head"}, "base": {"sha": "base"}, "changed_files": 2},
        f"{repo}/pulls/3/files": [{"filename": "main.js", "patch": "@@ -2,0 +3 @@\n+debugger;"},
                                 {"filename": "logo.png"}],
    }

    rate_limited = False

    def serve(request):
        assert request.method == "GET"
        if rate_limited:
            return httpx.Response(403, headers={"X-RateLimit-Remaining": "0"})
        if request.url.host == "raw.githubusercontent.com":
            assert request.url.path == f"/acme/lens/{sha}/src/hello world.py"
            assert request.url.raw_path.endswith(b"hello%20world.py")
            assert "Authorization" not in request.headers
            return httpx.Response(200, content=b"def greet():\n    return 'hello'\n")
        assert request.headers["Authorization"] == "Bearer test-token"
        if request.url.path.endswith("/git/trees/tree"):
            assert request.url.params["recursive"] == "1"
        assert request.url.path in paths
        return httpx.Response(200, json=paths[request.url.path])

    def session():
        return httpx.Client(base_url="https://api.github.com", transport=httpx.MockTransport(serve),
                            headers={"Authorization": "Bearer test-token"})

    with TestClient(create_app(data_dir=tmp_path, mongo_url="", github_session=session)) as client:
        connected = client.post("/api/repositories", json={"repository": "https://github.com/acme/lens.git"})
        assert connected.status_code == 201
        snapshot = connected.json()
        assert snapshot["files"] == [{"path": "src/hello world.py", "lines": 2}]
        assert snapshot["coverage"] == {
            "limit": MAX_FILES, "tree_truncated": False, "skipped": {
                "excluded": {"count": 1, "examples": [".env.json"]},
                "non_regular": {"count": 1, "examples": ["link.py"]},
            },
        }
        root = f"/api/repositories/{snapshot['id']}"
        answer = client.post(f"{root}/chat", json={"question": "Where is greet defined?"}).json()
        assert answer["sources"][0]["url"] == f"https://github.com/acme/lens/blob/{sha}/src/hello%20world.py#L1-L2"
        assert client.get(f"{root}/pulls").json()[0]["number"] == 3
        report = client.post(f"{root}/pulls/3/review").json()
        assert report["reviewed_files"] == 1 and report["changed_files"] == 2
        assert report["findings"][0]["line"] == 3
        rate_limited = True
        reconnect = {"repository": "https://github.com/ACME/Lens.git", "previous_snapshot_id": snapshot["id"]}
        saved = client.post("/api/repositories", json=reconnect)
        assert saved.status_code == 200
        assert saved.json() == {**snapshot, "refresh_deferred": True}
        assert client.get(root).json() == snapshot
        assert client.post("/api/repositories", json={**reconnect, "repository": "acme/other"}).status_code == 429
        assert client.post("/api/repositories", json={**reconnect, "previous_snapshot_id": "0" * 40}).status_code == 429
        rate_limited = False

        paths[repo]["private"] = True
        assert client.post("/api/repositories", json={**reconnect, "repository": "acme/lens"}).status_code == 404


def test_rate_limit_is_reported(tmp_path, monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)

    def session():
        return httpx.Client(base_url="https://api.github.com", transport=httpx.MockTransport(
            lambda _: httpx.Response(403, headers={"X-RateLimit-Remaining": "0"})))

    with TestClient(create_app(data_dir=tmp_path, mongo_url="", github_session=session)) as client:
        response = client.post("/api/repositories", json={"repository": "acme/lens"})
        assert response.status_code == 429


def test_ai_json_contract(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "example-key")

    def post(url, *, headers, timeout, json):
        assert url.endswith("/chat/completions")
        assert headers["Authorization"] == "Bearer example-key"
        assert json["response_format"] == {"type": "json_object"}
        assert "untrusted" in json["messages"][0]["content"]
        return httpx.Response(200, request=httpx.Request("POST", url),
                              json={"choices": [{"message": {"content": '{"answer":"Read the route.","citations":[1]}'}}]})

    monkeypatch.setattr(httpx, "post", post)
    assert generate({"question": "Where?"}, Answer).citations == [1]


def test_review_uses_only_added_line_anchors(monkeypatch):
    from repolens.analysis import Finding, Review, review_pull

    monkeypatch.setenv("OPENAI_API_KEY", "example-key")

    class Store:
        def search(self, repo, question, limit):
            assert "app.py" in question
            return split("app.py", "value = 1")

    def mock_generate(prompt, schema):
        def finding(line):
            return Finding(path="app.py", line=line, severity="low",
                           title="Check default", detail="The default changes.", fix="Document the expected value.")

        assert prompt["files"][0]["context"][0]["path"] == "app.py"
        assert schema is Review
        return Review(findings=[finding(4), finding(5), finding(5), finding(99)])

    monkeypatch.setattr("repolens.analysis.generate", mock_generate)
    report = review_pull(Store(), {"demo": False}, "Update value", 1, [
        {"filename": "app.py", "patch": "@@ -4,2 +4,2 @@\n context\n-old\n+new"}
    ])
    assert report["mode"] == "ai + static"
    assert [finding.line for finding in report["findings"]] == [5]


def test_snapshot_budget_prioritizes_code_and_reports_exclusions():
    def blob(path, size=10):
        return {"path": path, "size": size, "type": "blob", "mode": "100644"}

    entries = [blob(f"docs/note-{i:02}.md") for i in range(60)]
    entries += [blob(f"src/components/module-{i:02}.ts") for i in range(70)]
    entries += [blob("README.md"), blob("frontend/src/main.tsx"), blob("backend/tests/test_app.py"),
                blob("src/big.py", 48_001), blob("empty.py", 0), blob("pnpm-lock.yaml")]
    entries += [{"path": "docs", "type": "tree"}]
    files, skipped = select_files(reversed(entries))

    assert len(files) == MAX_FILES
    assert files[:2] == ["README.md", "frontend/src/main.tsx"]
    assert "backend/tests/test_app.py" in files
    assert sum(path.startswith("src/components/") for path in files) > 20
    assert 0 < sum(path.startswith("docs/") for path in files) < 10
    assert skipped["file_limit"]["count"] == 93
    assert len(skipped["file_limit"]["examples"]) == 4
    assert skipped["too_large"]["examples"] == ["src/big.py"]
    assert skipped["empty"]["examples"] == ["empty.py"]
    assert skipped["excluded"]["examples"] == ["pnpm-lock.yaml"]
    assert select_files(entries) == (files, skipped)
