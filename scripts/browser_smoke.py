"""Exercise the built UI and capture real Chromium screenshots."""

import argparse
import os
import re
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit

from playwright.sync_api import expect, sync_playwright


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://localhost:8080")
    parser.add_argument("--screenshots", type=Path)
    parser.add_argument("--live-repository", help="Also verify the public GitHub index and explorer.")
    args = parser.parse_args()

    def capture(page, name):
        if args.screenshots:
            args.screenshots.mkdir(parents=True, exist_ok=True)
            page.screenshot(path=args.screenshots / f"{name}.jpg", type="jpeg", quality=88, full_page=True)

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=os.getenv("CHROMIUM_EXECUTABLE"))
        context = browser.new_context(viewport={"width": 1440, "height": 930}, accept_downloads=True)
        page = context.new_page()
        page_errors = []
        page.on("pageerror", lambda error: page_errors.append(str(error)))
        page.goto(args.url)
        expect(page.get_by_role("heading", name="Connect a GitHub repository")).to_be_visible()
        capture(page, "connect")
        page.get_by_role("button", name="Try sample repository").click()
        expect(page.get_by_role("heading", name="northstar/atlas-api")).to_be_visible(timeout=30_000)
        expect(page.locator(".diagram svg")).to_be_visible(timeout=30_000)
        capture(page, "overview")

        workspace = page.get_by_role("navigation", name="Workspace")
        workspace.get_by_role("button", name="Ask RepoLens").click()
        page.get_by_role("button", name="How are project records stored?").click()
        expect(page.get_by_role("heading", name="Sources")).to_be_visible()
        citation = page.get_by_role("button", name="app/storage.py").first
        expect(citation).to_be_visible()
        capture(page, "chat")
        citation.click()
        expect(page.get_by_role("heading", name="app/storage.py")).to_be_visible()
        expect(page.locator(".monaco-editor .view-lines")).to_contain_text("class ProjectRepository", timeout=20_000)
        capture(page, "explorer")

        workspace.get_by_role("button", name="Pull requests").click()
        page.get_by_role("button", name="Run review").click()
        expect(page.get_by_role("heading", name="Bare exception handler")).to_be_visible()
        expect(page.get_by_text("app/routes/projects.py:28")).to_be_visible()
        capture(page, "review")
        page.get_by_role("button", name="Scan repository").click()
        expect(page.get_by_text("Ruff + Bandit")).to_be_visible(timeout=35_000)
        expect(page.get_by_text("6 Python files scanned")).to_be_visible()

        workspace.get_by_role("button", name="Documentation").click()
        page.get_by_role("button", name="Generate guide").click()
        expect(page.get_by_role("heading", name="Sources")).to_be_visible()
        with page.expect_download() as pending:
            page.get_by_role("button", name="Download Markdown").click()
        download = pending.value
        assert download.suggested_filename == "atlas-api-onboarding.md"
        assert "## Sources" in download.path().read_text(encoding="utf-8")
        capture(page, "documentation")

        page.reload()
        expect(page.get_by_role("heading", name="northstar/atlas-api")).to_be_visible()
        page.set_viewport_size({"width": 390, "height": 844})
        assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
        workspace.get_by_role("button", name="Code explorer").click()
        expect(page.get_by_role("heading", name="Code explorer")).to_be_visible()
        assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")

        if args.live_repository:
            page.set_viewport_size({"width": 1440, "height": 930})
            page.get_by_role("button", name="Connect repo", exact=True).click()
            page.get_by_role("textbox", name="GitHub repository URL").fill(args.live_repository)
            page.get_by_role("button", name="Index repository").click()
            expect(page.get_by_role("heading", name=args.live_repository, exact=True)).to_be_visible(timeout=45_000)
            page.get_by_role("button", name="Browse code").click()
            expect(page.locator(".monaco-editor .view-lines")).to_be_visible(timeout=20_000)
            workspace.get_by_role("button", name="Pull requests").click()
            expect(page.get_by_role("heading", name="Open pull requests")).to_be_visible()
            expect(page.get_by_text("Loading pull requests…")).not_to_be_visible(timeout=30_000)
            expect(page.locator("main .notice:visible")).to_have_count(0)
            runs = page.get_by_role("button", name="Run review")
            if runs.count():
                runs.first.click()
                expect(page.get_by_text(re.compile(r"[0-9]+ of [0-9]+ changed files"))).to_be_visible(timeout=45_000)

        url = urlsplit(args.url)
        params = dict(parse_qsl(url.query))
        params.update(demo="1", view="review")
        demo_url = url._replace(query=urlencode(params)).geturl()
        saved_id = page.evaluate("localStorage.getItem('repolens.snapshot')")
        page.goto(demo_url)
        expect(page.get_by_role("heading", name="Pull request review")).to_be_visible(timeout=30_000)
        expect(page.get_by_role("button", name="Run review")).to_be_visible()
        assert page.evaluate("localStorage.getItem('repolens.snapshot')") == saved_id

        fresh = browser.new_page()
        fresh.goto(demo_url)
        expect(fresh.get_by_role("heading", name="Pull request review")).to_be_visible(timeout=30_000)
        assert fresh.evaluate("localStorage.getItem('repolens.snapshot')") is None

        assert not page_errors, page_errors
        print("Chromium smoke checks passed")
        browser.close()


if __name__ == "__main__":
    main()
