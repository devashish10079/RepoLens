# RepoLens

Explore public GitHub repositories, ask questions grounded in source code, and review pull requests from one read-only workspace.

**[Try the live Atlas API demo](https://repolens-beta-two.vercel.app/?demo=1)** · [Open the sample PR review](https://repolens-beta-two.vercel.app/?demo=1&view=review)

![RepoLens overview with an indexed sample repository and its architecture diagram](docs/screenshots/overview.jpg)

## What you can do

| Workspace | Capabilities |
| --- | --- |
| Repository overview | Index the default branch at a specific commit. Inspect file and chunk counts and a Mermaid map of source groups and Python imports. |
| Code explorer | Filter indexed paths and inspect files in a read-only Monaco editor. Open a source citation at the corresponding line. |
| Ask RepoLens | Retrieve relevant source and see file-and-line citations. With OpenAI configured, generate answers using the retrieved context. |
| Pull request review | Inspect changed lines, review findings by severity, and see suggested fixes and patch coverage. Run Ruff and Bandit on indexed Python files. |
| Documentation | Generate an onboarding guide from repository evidence and download it as Markdown. |

RepoLens includes the bundled **Atlas API** sample. Click **Try sample repository** to explore all five workflows without credentials.

## Quick start

With Docker Engine and Docker Compose v2 installed:

```bash
cp .env.example .env
docker compose up --build
```

Open [http://localhost:8080](http://localhost:8080). Compose runs the frontend, FastAPI, and MongoDB. Named volumes retain MongoDB snapshots and the Chroma index across restarts. Stop the services with `docker compose down`.

### Configuration

| Variable | Purpose |
| --- | --- |
| `GITHUB_TOKEN` | Optional server-side GitHub token for a higher read quota. Public repositories also work without a token, subject to GitHub’s rate limits. |
| `OPENAI_API_KEY` | Optional server-side key for OpenAI embeddings, generated answers and docs, and contextual PR analysis. Without it, RepoLens uses local embeddings, source excerpts, and static findings. |
| `OPENAI_CHAT_MODEL` | Chat Completions model with JSON mode. Defaults to `gpt-4o-mini`. |
| `OPENAI_EMBEDDING_MODEL` | Defaults to `text-embedding-3-small`. Reindex after changing embedding providers or models. |
| `MONGO_URL` | Optional outside Compose. When unset, a local snapshot file is stored next to the Chroma data. |
| `DATA_DIR` | Backend storage directory. Defaults to `./data` locally and `/data` in Docker. |
| `VITE_API_BASE_URL` | Browser-visible backend origin for split deployments. Leave unset with the Vite proxy or Docker Nginx. |
| `CORS_ORIGINS` | Comma-separated allowed frontend origins when hosting the services separately. |

Keep API keys on the backend. When you enable OpenAI, RepoLens sends eligible indexed public source for embedding and sends retrieved snippets or selected PR diffs when generating a response. The sample always uses local retrieval.

### Local development

Use Python 3.12 and Node.js 22.12 or newer. Start the services in separate terminals from the project root.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r backend/requirements-dev.txt
cd backend
python -m uvicorn repolens.main:app --reload
```

```bash
cd frontend
npm ci
npm run dev
```

Open [http://localhost:5173](http://localhost:5173) for the workspace or [http://localhost:8000/docs](http://localhost:8000/docs) for the API reference. Export backend variables before starting Uvicorn, or use Uvicorn’s `--env-file ../.env` option from `backend/`.

For a split deployment, use `frontend/` as the Vercel project root and set `VITE_API_BASE_URL` to the Render API origin before building. Deploy `backend/` from its Dockerfile on Render, set `CORS_ORIGINS` to the frontend origin, and use a writable persistent disk for `DATA_DIR`. Set `MONGO_URL` for external snapshot storage. The backend uses one worker with a local Chroma index. Put any shared deployment behind access controls and request limits.

## Architecture

```mermaid
flowchart LR
    UI["React workspace"] --> API["FastAPI"]
    API --> GH["GitHub REST API"]
    API --> Store["MongoDB snapshots"]
    API --> Pipeline["Tree-sitter and LangChain"]
    Pipeline --> Index["Chroma vector index"]
    API --> Review["Ruff and Bandit"]
    Pipeline --> Model["Optional OpenAI"]
```

1. The backend reads the default branch commit and Git tree through GitHub REST. It downloads eligible UTF-8 files from GitHub’s raw content host at that commit, conserving the REST API quota.
2. Tree-sitter splits Python, JavaScript, and TypeScript at top-level definitions where possible. Bounded line windows cover other files. Chroma stores embeddings with the commit, path, and line range.
3. Chat and documentation retrieve matching chunks. The backend maps citations to the indexed commit and links the UI to the cited file.
4. PR review runs against available patches. When AI is enabled, the backend includes retrieved repository context and accepts model findings only on added diff lines. PR reports stay in the workspace.

| Layer | Stack |
| --- | --- |
| Frontend | React, TypeScript, Tailwind CSS, shadcn-style Radix button, Monaco, Mermaid |
| Backend | Python, FastAPI, GitHub REST API |
| Index and storage | Tree-sitter, LangChain, ChromaDB, MongoDB |
| Review | Ruff, Bandit, optional OpenAI context review |
| Verification | Pytest, Vitest, Chromium browser smoke test, GitHub Actions |
| Packaging | Docker Compose, Nginx |

### MVP limits

- Public repositories and a single workspace deployment. Repository contents are read as data and never executed.
- Up to 40 eligible text files per snapshot and up to 48 KB per file. Selection prioritizes entry points, source, and tests. The overview reports exclusions, example paths, and any incomplete GitHub tree. Reconnect to refresh the selection or index a newer default-branch commit. If GitHub rate-limits a refresh, the browser can keep using its saved snapshot for the same repository and shows the commit it is displaying.
- The PR list shows the first 30 open pull requests. Enter a PR number directly to review another PR. Static rules cover available patches in the first 100 changed files and contextual AI review covers up to eight patches. PRs can include binary or large files without patches.
- Repository-wide Ruff and Bandit scans cover indexed Python files. Architecture edges represent observed Python imports. Findings and generated documentation need a maintainer’s judgment.

## Verification

```bash
(cd backend && ../.venv/bin/python -m ruff check repolens tests)
(cd backend && ../.venv/bin/python -m pytest -q)
(cd frontend && npm test && npm run build)
```

To repeat the browser flow against a running instance:

```bash
pip install playwright
python -m playwright install chromium
python scripts/browser_smoke.py --url http://localhost:8080
```

Pass `--screenshots docs/screenshots` to recapture the images. The smoke test exercises sample ingestion, the architecture diagram, citation navigation, PR review, static analysis, documentation export, reload persistence, and mobile overflow.

## Screenshots

The screenshots show the running application and the bundled Atlas API sample.

| Source-grounded chat | Pull request review |
| --- | --- |
| ![RepoLens answer and source citations](docs/screenshots/chat.jpg) | ![RepoLens report with an added-line finding and suggested fix](docs/screenshots/review.jpg) |

[Connection screen](docs/screenshots/connect.jpg) · [Code explorer](docs/screenshots/explorer.jpg) · [Documentation](docs/screenshots/documentation.jpg)
