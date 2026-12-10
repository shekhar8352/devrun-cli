# Phase 0–1: Foundations & One-Loop Spike — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Get to a monorepo with green CI and a working release pipeline (Phase 0). Then prove or disprove the one-loop REPL design with a throwaway spike, recording the go/no-go in ADR-0002 (Phase 1).

**Architecture:**
- **Phase 0:** a uv workspace with two empty packages: the core (`devrun`) and the FastAPI adapter (`devrun-fastapi`). Around them: nox sessions, GitHub Actions with Postgres and Redis services, release-please, and Trusted Publishing to TestPyPI.
- **Phase 1:** a standalone uv project in `spikes/one_loop/`, outside the workspace. It holds:
  - a `ShellLoop` (an event loop running on a daemon thread)
  - a FastAPI app whose lifespan owns async SQLAlchemy, Redis and a background task
  - probes for IPython's `loop_runner`, lazy namespaces, `Depends(scope="lifespan")` and the stdlib async console

  Its tests are the evidence for ADR-0002.

**Tech Stack:** Python ≥3.10, uv workspaces, hatchling, pytest + pytest-timeout, ruff, pyright, nox, GitHub Actions, release-please, pypa/gh-action-pypi-publish, MkDocs Material. The spike adds IPython 9.19.1, FastAPI 0.166.0, SQLAlchemy 2 (asyncio) + asyncpg, redis-py (`redis.asyncio`), httpx and pexpect.

**Spec:**
- [`docs/ROADMAP.md`](../../ROADMAP.md), Phases 0 and 1
- [`docs/design/devshell-v1-design.md`](../../design/devshell-v1-design.md)
- [`docs/adr/0001-project-name.md`](../../adr/0001-project-name.md)

---

## Global Constraints

- **Name:** `devrun` (ADR-0001, Accepted 2026-12-10).
- **Scope (2026-12-10):** solo, unpublished project. **Task 6 (release pipeline) and Task 8 (publishing/governance) are deferred** until the maintainer decides to publish. Phase 0 exits when every nox session passes locally. There is no GitHub org, so `CODEOWNERS` is omitted from Task 2.
- **Package names:** `devrun` (core, import `devrun`) and `devrun-fastapi` (adapter, import `devrun_fastapi`). Both use the src layout under `packages/<dist-name>/src/<import-name>/`.
- **Python:** `requires-python = ">=3.10"`. Tests run on 3.10, 3.11, 3.12, 3.13 and 3.14. On 3.10, read TOML with `tomli` (`tomllib` only exists from 3.11).
- **Versions:** single-sourced in `[project].version`. `__version__ = importlib.metadata.version("<dist-name>")`. Start at `0.0.0`.
- **Build backend:** hatchling. License `Apache-2.0` (SPDX in `[project].license`).
- **Commits:** Conventional Commits (`feat:`, `fix:`, `chore:`, `docs:`, `test:`, `ci:`, `build:`).
- **Env vars:**
  - prefix `DEVRUN_`
  - acceptance-test gate `DEVRUN_ACC=1`
  - `DEVRUN_TEST_PG_DSN`, default `postgresql://devrun:devrun@localhost:5432/devrun`
  - `DEVRUN_TEST_REDIS_URL`, default `redis://localhost:6379/0`
- **Services:** `postgres:16` and `redis:7`. Postgres user, password and database are all `devrun`.
- **Supply chain:** no long-lived PyPI tokens anywhere; publishing uses Trusted Publishing (OIDC) only. Pin every third-party GitHub Action to a full commit SHA, with a `# vX.Y.Z` comment.
- **Timeouts:** pytest-timeout with a global `timeout = 30`. Every test that can block must finish or fail, never hang. Network connects in tests use a timeout of ≤5 s.
- **Spike isolation:** spike code lives only in `spikes/one_loop/`, is its own uv project (not a workspace member), and is never imported by `packages/`.

## Facts already confirmed during planning (2026-12-10, CPython 3.12)

These come from probes run while writing this plan. Phase 1 tests turn them into permanent evidence.

1. IPython **9.19.1**: `InteractiveShell.loop_runner` is an `Any` trait whose validator accepts a callable. `banner1` exists on `TerminalInteractiveShell`, and `extensions` exists on `InteractiveShellApp`.
2. IPython `_run_cell` uses `self.loop_runner(coro)` only for cells that `should_run_async`. Other cells go through `_pseudo_sync_runner`. Measured result: **cells containing `await` run entirely on the loop thread, and cells without `await` run on the main thread.**
3. Fact 2 means a synchronous `run(coro)` helper called inside an `await` cell would block the loop thread waiting on itself: a deadlock. `ShellLoop.run` must detect this and raise.
4. FastAPI **0.166.0**: `Depends(dependency, *, use_cache, scope: Literal["function","request","lifespan"] | None, max_concurrency)`. Its docstring says lifespan-scoped dependencies are called "once at startup".

## Review Focus

1. **`run(coro)` called from inside an `await` cell** (so it runs on the loop thread). Expected: an immediate `RuntimeError` telling the user to use `await`, not a deadlock. Tested in Task 10 (`test_run_from_loop_thread_raises`) and Task 12 (`test_sync_run_helper_inside_await_cell_raises_clearly`).
2. **Ctrl-C while a cell is awaiting.** Expected: the in-flight coroutine is cancelled, the loop and pools keep working, and the next cell runs. Tested in Tasks 10, 11, 12 and 16.
3. **The app's lifespan raises during startup.** Expected: the original exception reaches the user, cleanup still runs, and the loop thread exits. Tested in Task 11 (`test_failing_lifespan_raises_and_cleans_up`).
4. **Exit while tasks are still pending on the loop**, for example a background task the app never cancels. Expected: `close()` cancels them and returns within its join timeout. Tested in Task 10 (`test_close_with_pending_task_does_not_hang`).
5. **`DEVRUN_ACC=1` set but Postgres or Redis is down.** Expected: the acceptance tests fail within about 5 s with a connection error, not after a 30 s pytest timeout. Tested in Task 3 (`test_postgres_unreachable_fails_fast`).

---

# Phase 0 — Foundations

### Task 1: Workspace and package skeletons

**Files:**
- Create: `pyproject.toml` (workspace root), `.gitignore`, `.editorconfig`, `.pre-commit-config.yaml`, `.python-version` (`3.12`)
- Create: `packages/devrun/pyproject.toml`, `packages/devrun/src/devrun/__init__.py`, `packages/devrun/src/devrun/py.typed`
- Create: `packages/devrun-fastapi/pyproject.toml`, `packages/devrun-fastapi/src/devrun_fastapi/__init__.py`, `packages/devrun-fastapi/src/devrun_fastapi/py.typed`
- Test: `tests/test_smoke.py`

**Interfaces:**
- Produces: importable `devrun.__version__: str` and `devrun_fastapi.__version__: str`. A root dev dependency group that every later task adds to.

**Root `pyproject.toml` decisions:**
- `[project] name = "devrun-workspace"`, `version = "0"`, `requires-python = ">=3.10"`, `dependencies = ["devrun", "devrun-fastapi"]`
- `[tool.uv] package = false`
- `[tool.uv.workspace] members = ["packages/*"]`
- `[tool.uv.sources] devrun = { workspace = true }`, `devrun-fastapi = { workspace = true }`
- `[dependency-groups] dev = ["pytest>=8", "pytest-timeout>=2.3", "ruff", "pyright", "nox", "pre-commit", "tomli; python_version < '3.11'"]`
- `[tool.ruff]`: `target-version = "py310"`, `line-length = 100`, `lint.select = ["E","F","I","UP","B","ASYNC"]`, `extend-exclude = ["spikes"]`
- `[tool.pyright]`: `pythonVersion = "3.10"`, `include = ["packages", "tests"]`
- `[tool.pytest.ini_options]`: `testpaths = ["tests", "packages"]`, `timeout = 30`, `addopts = "-ra"`

`devrun-fastapi` depends on `devrun` and nothing else for now. FastAPI is added in Phase 2.

- [ ] **Step 1: Initialise git and write the failing test**

```bash
git init -b main
```

```python
# tests/test_smoke.py
from importlib.metadata import version

def test_core_version_matches_metadata():
    import devrun
    assert devrun.__version__ == version("devrun") == "0.0.0"

def test_adapter_package_imports_alongside_core():
    import devrun_fastapi
    assert devrun_fastapi.__version__ == version("devrun-fastapi") == "0.0.0"
```

- [ ] **Step 2: Run it and confirm it fails.** Run `uv run pytest tests/test_smoke.py -v`. Expected: an error, because the packages and project files don't exist yet.
- [ ] **Step 3: Create the files listed above** using the decisions above. `.gitignore` covers `.venv/`, `dist/`, `.nox/`, `__pycache__/`, `site/`, `*.egg-info/`. `.pre-commit-config.yaml` runs `ruff` (with `--fix`), `ruff-format`, `end-of-file-fixer` and `trailing-whitespace`.
- [ ] **Step 4: Run the checks and confirm they pass.** Run `uv sync && uv run pytest tests/test_smoke.py -v && uv run ruff check . && uv run pyright`. Expected: 2 passed, and both ruff and pyright report no errors.
- [ ] **Step 5: Commit.**

```bash
git add -A && git commit -m "build: initialise uv workspace with core and fastapi adapter packages"
git switch -c phase-0-foundations
```

---

### Task 2: Repository hygiene files

**Files:**
- Create: `LICENSE` (the verbatim Apache-2.0 text from `https://www.apache.org/licenses/LICENSE-2.0.txt`), `CONTRIBUTING.md`, `CODE_OF_CONDUCT.md`, `SECURITY.md`
- Create: `.github/CODEOWNERS`, `.github/pull_request_template.md`, and `.github/ISSUE_TEMPLATE/` with `bug.yml`, `adapter-request.yml`, `new-adapter.yml` and `config.yml`
- Modify: `pyproject.toml` (add `pyyaml` to the `dev` group)
- Test: `tests/test_repo_hygiene.py`

**Content decisions:**
- **`CONTRIBUTING.md`** has three headings:
  - `## Commit messages`: requires Conventional Commits.
  - `## AI-assisted contributions`: you must disclose AI use, run the tests, and be able to explain every line. Maintainers may close low-effort AI PRs without review.
  - `## Adapters`: community adapters live in their own `devrun-<framework>` repos.
- **`SECURITY.md`** has two headings. `## Reporting a vulnerability` says to use GitHub private vulnerability reporting, never public issues, and that we acknowledge reports within 7 days. `## Supported versions` says the latest 0.x minor is supported.
- **`CODE_OF_CONDUCT.md`** is Contributor Covenant 2.1.
- **`CODEOWNERS`:** `*` → `@devrun/maintainers`; `/packages/devrun-fastapi/` → `@devrun/maintainers @devrun/fastapi-adapter`. The teams are created in Task 8.
- **Issue forms** are GitHub issue-form YAML (`name`, `description`, `body`). `config.yml` sets `blank_issues_enabled: false` and adds a `contact_links` entry that points security reports at `SECURITY.md`.

- [ ] **Step 1: Write the failing test**

```python
# tests/test_repo_hygiene.py
from pathlib import Path
import pytest, yaml

ROOT = Path(__file__).resolve().parents[1]

@pytest.mark.parametrize("path, needles", [
    ("LICENSE", ["Apache License", "Version 2.0, January 2004"]),
    ("CONTRIBUTING.md", ["## Commit messages", "Conventional Commits", "## AI-assisted contributions"]),
    ("CODE_OF_CONDUCT.md", ["Contributor Covenant"]),
    ("SECURITY.md", ["## Reporting a vulnerability", "7 days"]),
    (".github/pull_request_template.md", ["Conventional Commits"]),
])
def test_required_file_contains(path, needles):
    text = (ROOT / path).read_text()
    for n in needles:
        assert n in text, f"{path} missing {n!r}"

@pytest.mark.parametrize("form", ["bug.yml", "adapter-request.yml", "new-adapter.yml"])
def test_issue_forms_are_valid(form):
    data = yaml.safe_load((ROOT / ".github/ISSUE_TEMPLATE" / form).read_text())
    assert {"name", "description", "body"} <= data.keys()

def test_blank_issues_disabled():
    cfg = yaml.safe_load((ROOT / ".github/ISSUE_TEMPLATE/config.yml").read_text())
    assert cfg["blank_issues_enabled"] is False
```

- [ ] **Step 2: Run it and confirm it fails.** Run `uv run pytest tests/test_repo_hygiene.py -v`. Expected: FAIL with `FileNotFoundError`.
- [ ] **Step 3: Create the files** using the content decisions above. Fetch LICENSE with `curl -fsSL https://www.apache.org/licenses/LICENSE-2.0.txt -o LICENSE`.
- [ ] **Step 4: Run it and confirm it passes.** Run `uv run pytest tests/test_repo_hygiene.py -v`. Expected: all tests pass.
- [ ] **Step 5: Commit.** `git add -A && git commit -m "docs: add license, contributing, security policy and issue forms"`

---

### Task 3: Local services and the acceptance-test gate

**Files:**
- Create: `docker-compose.yml`, `tests/conftest.py`, `tests/acc/__init__.py`, `tests/acc/test_services.py`, `tests/test_acc_gate.py`
- Modify: `pyproject.toml`: add `asyncpg` and `redis>=5` to `dev`. Register the markers `acc` (needs services and `DEVRUN_ACC=1`) and `pty` (spawns a pseudo-terminal; POSIX only).

**Interfaces:**
- Produces:
  - pytest markers `acc` and `pty`
  - fixtures `pg_dsn() -> str` and `redis_url() -> str`, defined in `tests/conftest.py`
  - the rule: `acc` tests are skipped unless `os.environ.get("DEVRUN_ACC") == "1"`, and `pty` tests are skipped on `sys.platform == "win32"`

**Compose decisions:** service `postgres` uses `postgres:16` with env `POSTGRES_USER/PASSWORD/DB=devrun`, port `5432:5432`, healthcheck `pg_isready -U devrun`. Service `redis` uses `redis:7`, port `6379:6379`, healthcheck `redis-cli ping`.

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_acc_gate.py
from pathlib import Path

pytest_plugins = ["pytester"]

CONFTEST = (Path(__file__).parent / "conftest.py").read_text()   # pytester chdirs, so resolve now
SRC = "import pytest\n@pytest.mark.acc\ndef test_x():\n    assert True\n"

def test_acc_skipped_without_env(pytester, monkeypatch):
    monkeypatch.delenv("DEVRUN_ACC", raising=False)
    pytester.makeconftest(CONFTEST)
    pytester.makepyfile(SRC)
    pytester.runpytest().assert_outcomes(skipped=1)

def test_acc_runs_with_env(pytester, monkeypatch):
    monkeypatch.setenv("DEVRUN_ACC", "1")
    pytester.makeconftest(CONFTEST)
    pytester.makepyfile(SRC)
    pytester.runpytest().assert_outcomes(passed=1)
```

```python
# tests/acc/test_services.py
import asyncio, time, asyncpg, pytest, redis.asyncio as aioredis

pytestmark = pytest.mark.acc

def test_postgres_reachable(pg_dsn):
    async def go():
        conn = await asyncpg.connect(pg_dsn, timeout=5)
        try:
            return await conn.fetchval("SELECT 1")
        finally:
            await conn.close()
    assert asyncio.run(go()) == 1

def test_redis_reachable(redis_url):
    async def go():
        r = aioredis.from_url(redis_url, socket_connect_timeout=5)
        try:
            return await r.ping()
        finally:
            await r.aclose()
    assert asyncio.run(go()) is True

def test_postgres_unreachable_fails_fast():
    t0 = time.monotonic()
    with pytest.raises((OSError, asyncio.TimeoutError)):
        asyncio.run(asyncpg.connect("postgresql://x:x@127.0.0.1:1/x", timeout=5))
    assert time.monotonic() - t0 < 6
```

- [ ] **Step 2: Run them and confirm they fail.** Run `uv run pytest tests/test_acc_gate.py -v`. Expected: FAIL, because `tests/conftest.py` doesn't exist yet.
- [ ] **Step 3: Write `tests/conftest.py`.** It needs `pytest_configure` (registers markers when they aren't already in ini), `pytest_collection_modifyitems` (applies the skip rules), and the `pg_dsn` and `redis_url` fixtures (read the env vars, falling back to the defaults in Global Constraints). Also write `docker-compose.yml`.
- [ ] **Step 4: Run the tests and confirm they pass.**

```bash
uv run pytest tests/test_acc_gate.py -v                      # 2 passed
uv run pytest tests/acc -v                                    # 3 skipped
docker compose up -d --wait && DEVRUN_ACC=1 uv run pytest tests/acc -v   # 3 passed
```

- [ ] **Step 5: Commit.** `git add -A && git commit -m "test: add postgres/redis compose services and DEVRUN_ACC gate"`

---

### Task 4: nox sessions

**Files:**
- Create: `noxfile.py`
- Modify: `pyproject.toml` (add a `docs` dependency group, `["mkdocs-material"]`, which Task 7 uses)

**Interfaces:**
- Produces these session names, which CI (Task 5) calls:
  - `lint`, `typecheck`
  - `tests-3.10`, `tests-3.11`, `tests-3.12`, `tests-3.13`, `tests-3.14`
  - `fastapi-min`, `fastapi-latest`
  - `acc`, `docs`

**Decisions:**
- `nox.options.default_venv_backend = "none"`. Every session shells out to `uv run`. Each session sets `UV_PROJECT_ENVIRONMENT=.nox/<session-name>` so that sessions using different interpreters don't keep rebuilding `.venv`.
- `tests` is parametrised with `python=["3.10","3.11","3.12","3.13","3.14"]` and runs `uv run --python {py} --group dev pytest -m "not acc"`.
- `fastapi-min` and `fastapi-latest` run `pytest packages/devrun-fastapi -m "not acc"`, with `--with fastapi==0.115.0` and `--with fastapi` (latest) respectively. The constant `FASTAPI_MIN = "0.115.0"` is **provisional** and gets revisited in Phase 5.
- `acc` sets `DEVRUN_ACC=1` and runs `pytest -m acc`.
- `docs` runs `uv run --group docs mkdocs build --strict`.
- Until a package has its own tests, pytest exits with code 5 ("no tests collected"). Treat that as success with `success_codes=[0, 5]` in `fastapi-*` only.

- [ ] **Step 1: Write the noxfile** using the decisions above.
- [ ] **Step 2: Check the session list.** Run `uvx nox -l`. Expected: exactly the session names listed under Interfaces.
- [ ] **Step 3: Run the core sessions.** Run `uvx nox -s lint typecheck tests-3.10 tests-3.14`. Expected: all succeed. The 3.10 run proves the `tomli` fallback and syntax floor; 3.14 proves the ceiling.
- [ ] **Step 4: Run the acceptance session.** Run `docker compose up -d --wait && uvx nox -s acc`. Expected: 3 passed.
- [ ] **Step 5: Commit.** `git add -A && git commit -m "build: add nox sessions for lint, typecheck, test matrix and acceptance"`

---

### Task 5: CI workflow

**Files:**
- Create: `.github/workflows/ci.yml`, `.github/dependabot.yml` (ecosystem `github-actions`, weekly, to keep the SHA-pinned actions current)

**Decisions:**
- Triggers: `pull_request`, and `push` to `main`. `permissions: contents: read`. A `concurrency` group cancels superseded runs on PRs.
- Jobs:
  - `lint`: `ubuntu-latest`, runs `uvx nox -s lint typecheck`
  - `tests`: `ubuntu-latest`, matrix `python: ["3.10","3.11","3.12","3.13","3.14"]`, runs `uvx nox -s tests-${{ matrix.python }}`
  - `acc`: `ubuntu-latest`, with `services:` `postgres:16` and `redis:7` (env and healthchecks as in the compose file, ports mapped to localhost); runs `uvx nox -s acc`
  - `other-os`: matrix `os: [macos-latest, windows-latest]`, runs `uvx nox -s tests-3.12` (`pty` tests skip on Windows because of the conftest rule)
  - `docs`: runs `uvx nox -s docs`
- Every job uses `actions/checkout` and `astral-sh/setup-uv`, pinned to a full commit SHA with a `# vX.Y.Z` comment. Look up each action's current release at implementation time.

- [ ] **Step 1: Write `ci.yml` and `dependabot.yml`** using the decisions above.
- [ ] **Step 2: Lint the workflow.** Run `uvx --from actionlint-py actionlint`. Expected: no output, exit code 0.
- [ ] **Step 3: Confirm actions are pinned by SHA.** Run `grep -E 'uses: [^@]+@[0-9a-f]{40} # v' .github/workflows/ci.yml | wc -l`. Expected: equal to the number of `uses:` lines (`grep -c 'uses:' .github/workflows/ci.yml`).
- [ ] **Step 4: Commit.** `git add -A && git commit -m "ci: add lint, test matrix, acceptance and cross-OS workflow"`

The first real CI run happens in Task 8, once a GitHub remote exists.

---

### Task 6: Release pipeline (release-please + Trusted Publishing) — DEFERRED

**Files:**
- Create: `release-please-config.json`, `.release-please-manifest.json`, `.github/workflows/release.yml`
- Test: `tests/test_release_config.py`

**Decisions:**
- **Config:**
  - `"separate-pull-requests": true` (one release PR per package)
  - `"include-component-in-tag": true`
  - `"bump-minor-pre-major": true`
  - `packages`: `"packages/devrun": {"release-type": "python", "package-name": "devrun", "component": "devrun"}`, and the same for `packages/devrun-fastapi`
- **Manifest:** both paths at `"0.0.0"`.
- **`release.yml` has two triggers:**
  1. `push` to `main` runs the `release-please` job (`googleapis/release-please-action`, outputs `releases_created` and `paths_released`). Then a `publish` job (`needs: release-please`, `if: releases_created`, matrix over `fromJSON(paths_released)`) runs `uv build <path> --out-dir dist/` and `pypa/gh-action-pypi-publish` with `repository-url: https://test.pypi.org/legacy/` and `environment: testpypi`.
  2. `workflow_dispatch` takes an input `index` (choice: `testpypi` or `pypi`) and an input `package` (choice: `devrun` or `devrun-fastapi`). It builds and publishes that package from `main` into the chosen environment (`testpypi` or `pypi`). This path exists for the one-off name reservation in Task 8.
- **Permissions:** `publish` jobs get `id-token: write` and `contents: read`. The `release-please` job gets `contents: write` and `pull-requests: write`. There are no secrets. Attestations stay on (the action's default).

- [ ] **Step 1: Write the failing test**

```python
# tests/test_release_config.py
import json, sys
from pathlib import Path
if sys.version_info >= (3, 11):
    import tomllib
else:
    import tomli as tomllib

ROOT = Path(__file__).resolve().parents[1]
CFG = json.loads((ROOT / "release-please-config.json").read_text())
MANIFEST = json.loads((ROOT / ".release-please-manifest.json").read_text())

def test_config_and_manifest_cover_same_packages():
    assert set(CFG["packages"]) == set(MANIFEST) == {"packages/devrun", "packages/devrun-fastapi"}

def test_one_release_pr_per_package():
    assert CFG["separate-pull-requests"] is True

def test_manifest_matches_pyproject():
    for path, entry in CFG["packages"].items():
        project = tomllib.loads((ROOT / path / "pyproject.toml").read_text())["project"]
        assert project["name"] == entry["package-name"]
        assert project["version"] == MANIFEST[path]
```

- [ ] **Step 2: Run it and confirm it fails.** Run `uv run pytest tests/test_release_config.py -v`. Expected: FAIL with `FileNotFoundError`.
- [ ] **Step 3: Create the config, manifest and `release.yml`** using the decisions above.
- [ ] **Step 4: Run the test, then lint the workflow.** Run `uv run pytest tests/test_release_config.py -v && uvx --from actionlint-py actionlint`. Expected: 3 passed and no actionlint output.
- [ ] **Step 5: Commit.** `git add -A && git commit -m "ci: add release-please and trusted publishing to TestPyPI"`

---

### Task 7: Docs site skeleton

**Files:**
- Create: `mkdocs.yml`, `docs/index.md`, `docs/adr/0000-template.md`

**Decisions:**
- `site_name: devrun`, `theme: {name: material}`, `strict: true`.
- `nav`: Home (`index.md`), Roadmap (`ROADMAP.md`), Design v1 (`design/devshell-v1-design.md`), and ADRs (`adr/0000-template.md`, `adr/0001-project-name.md`).
- `exclude_docs: superpowers/`. Plans aren't published.
- ADR template headings: `# ADR-NNNN: Title`, then `- **Status:**`, `- **Date:**`, `## Context`, `## Decision`, `## Consequences`.
- `docs/index.md` gives a one-paragraph pitch and links to the roadmap.

- [ ] **Step 1: Run the docs build and confirm it fails.** Run `uvx nox -s docs`. Expected: FAIL, because there's no `mkdocs.yml` yet.
- [ ] **Step 2: Create the files** using the decisions above.
- [ ] **Step 3: Run the docs build and confirm it passes.** Run `uvx nox -s docs`. Expected: exit code 0, and `site/index.html` exists. Fix any strict-mode warning (for example, a broken relative link in the roadmap) in the source doc.
- [ ] **Step 4: Commit.** `git add -A && git commit -m "docs: add mkdocs material site skeleton and ADR template"`

---

### Task 8: Name reservation, governance and the first live pipeline run — DEFERRED

Most steps here need the **maintainer's own accounts**. Each step says who does it and how to verify it.

- [ ] **Step 1 (maintainer): Decide the name.** Choose it in ADR-0001, set *Status: Accepted*, and fill in the final name. If the choice isn't `devrun`, run the replacement command from Global Constraints across the repo, plus a `git mv` of the package dirs. Then run `uv sync && uv run pytest`; expected: all non-`acc` tests pass.
- [ ] **Step 2 (maintainer): Set up the GitHub org and repo.**
  1. Create the GitHub org `devrun` and add a **second owner**.
  2. Create the teams `maintainers` and `fastapi-adapter`.
  3. Create the repo `devrun/devrun`.
  4. Enable private vulnerability reporting.
  5. Protect `main`: require PRs and require the CI jobs `lint`, `tests`, `acc` and `docs` to pass.
- [ ] **Step 3: Push and confirm CI is green.**

  ```bash
  git remote add origin git@github.com:devrun/devrun.git
  git push -u origin main phase-0-foundations
  ```

  Open a PR from `phase-0-foundations`. Expected: every CI job is green. Fix and push until it is.
- [ ] **Step 4 (maintainer): Set up Trusted Publishing on TestPyPI.**
  1. On TestPyPI, add a **pending trusted publisher** for `devrun` and for `devrun-fastapi`: owner `devrun`, repo `devrun`, workflow `release.yml`, environment `testpypi`.
  2. In GitHub, create the environments `testpypi` and `pypi`.
  3. Give `pypi` a required reviewer: the maintainer.
- [ ] **Step 5: First release (Phase 0 exit criterion).** Merge the PR. release-please opens two release PRs, one per package. Merge both. Then verify:

  ```bash
  for p in devrun devrun-fastapi; do curl -s -o /dev/null -w "$p %{http_code}\n" https://test.pypi.org/pypi/$p/json; done
  ```

  Expected: `200` for both. The published version is whatever release-please cut, for example `0.0.1`.
- [ ] **Step 6 (maintainer): Reserve the name on real PyPI.**
  1. On PyPI, add pending trusted publishers for both packages (environment `pypi`).
  2. Run `release.yml` with `workflow_dispatch` (`index=pypi`, once per package) and approve the environment gate.
  3. On PyPI, add the **second owner** to both projects.

  Verify: `curl -s -o /dev/null -w '%{http_code}' https://pypi.org/pypi/devrun/json` returns `200`.
- [ ] **Step 7 (maintainer): Reserve the name on npm.**
  1. With 2FA enabled, `npm publish` a placeholder package `devrun` (version `0.0.1`). Its README should link the GitHub repo and say that the Node runtime arrives in 0.2.
  2. Add the second owner with `npm owner add`.

  Verify: `npm view devrun name` prints `devrun`.
- [ ] **Step 8: Record the outcome and tag the end of Phase 0.**
  1. In `docs/ROADMAP.md` Phase 0, tick 0.1–0.10, and mark the Q1 row "Answered: ADR-0001".
  2. Commit with `docs: close phase 0`.
  3. Merge that commit, then tag the merged commit: `git tag phase-0-done && git push --tags`.

---

# Phase 1 — One-loop spike (go/no-go)

All Phase 1 paths are relative to `spikes/one_loop/`. Run commands from that directory. The services come from the root `docker-compose.yml`.

### Task 9: Spike project and the app under test

**Files:**
- Create: `pyproject.toml`, `spike_app.py`, `conftest.py`, `tests/__init__.py`, `tests/test_spike_app.py`

**Interfaces:**
- Produces, in `spike_app.py`:
  - `class Ticker` with `count: int` and `async def run(self, interval: float = 0.05) -> None` (increments `count` forever)
  - `def create_app(pg_dsn: str, redis_url: str, events: list[str]) -> FastAPI`. Its lifespan:
    1. appends `"startup"`
    2. creates `create_async_engine(pg_dsn_asyncpg, connect_args={"server_settings": {"application_name": "devrun-spike"}})`, `redis.asyncio.from_url(redis_url)`, and a `Ticker` task
    3. yields `{"engine", "redis", "ticker"}`
    4. in `finally`: cancels and awaits the ticker task, then `await redis.aclose()`, then `await engine.dispose()`, then appends `"shutdown"`
  - `GET /ping`: runs `SELECT 1` on `request.state.engine` and returns `{"db": 1}`
  - `def create_failing_app(events: list[str]) -> FastAPI`. Its lifespan appends `"startup-begin"`, then raises `RuntimeError("boom")` before it yields.
  - `def to_asyncpg_dsn(dsn: str) -> str`: rewrites `postgresql://` to `postgresql+asyncpg://`
- Produces, in `conftest.py`: the same `acc`/`pty` markers and skip rules, and the `pg_dsn`/`redis_url` fixtures as root `tests/conftest.py`. Copy them; the spike can't import from the workspace.

**`pyproject.toml`:**
- `name = "one-loop-spike"`, `requires-python = ">=3.10"`, `[tool.uv] package = false`
- deps: `ipython==9.19.1`, `fastapi==0.166.0`, `sqlalchemy[asyncio]>=2.0`, `asyncpg`, `redis>=5`, `httpx`, `pytest>=8`, `pytest-timeout`, `pexpect`
- pytest: `timeout = 30`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_spike_app.py
import asyncio, pytest
from spike_app import create_app, to_asyncpg_dsn

def test_to_asyncpg_dsn():
    assert to_asyncpg_dsn("postgresql://u:p@h/d") == "postgresql+asyncpg://u:p@h/d"

@pytest.mark.acc
def test_lifespan_yields_state_and_runs_shutdown(pg_dsn, redis_url):
    events: list[str] = []
    app = create_app(pg_dsn, redis_url, events)
    async def go():
        async with app.router.lifespan_context(app) as state:
            return set(state)
    assert asyncio.run(go()) == {"engine", "redis", "ticker"}
    assert events == ["startup", "shutdown"]
```

- [ ] **Step 2: Run it and confirm it fails.** Run `uv run pytest tests/test_spike_app.py -v`. Expected: FAIL with `ModuleNotFoundError: spike_app`.
- [ ] **Step 3: Implement `pyproject.toml`, `spike_app.py` and `conftest.py`** as specified above.
- [ ] **Step 4: Run the tests and confirm they pass.** Run `DEVRUN_ACC=1 uv run pytest tests/test_spike_app.py -v` with services up. Expected: 2 passed.
- [ ] **Step 5: Commit.** `git add -A && git commit -m "test(spike): add one-loop spike project and lifespan app under test"`

---

### Task 10: `ShellLoop`

**Files:**
- Create: `shell_loop.py`, `tests/test_shell_loop.py`

**Interfaces:**
- Produces `class ShellLoop` with:
  - `loop: asyncio.AbstractEventLoop`
  - `thread: threading.Thread` (a daemon, named `"devrun-loop"`)
  - `__init__(self) -> None`: creates the loop and starts the thread running `loop.run_forever`
  - `run(self, coro: Coroutine[Any, Any, T], timeout: float | None = None) -> T`:
    - If called **on the loop thread**, close `coro` and raise `RuntimeError("run() was called from code already running on the shell loop; use 'await' instead")`.
    - On timeout, cancel the future and raise the **builtin** `TimeoutError`. On 3.10, `concurrent.futures.TimeoutError` is a different class, so convert it.
    - On `KeyboardInterrupt`, cancel the future and re-raise.
  - `close(self, stack: contextlib.AsyncExitStack | None = None, join_timeout: float = 5.0) -> None`, in this order:
    1. `stack.aclose()` on the loop
    2. cancel every remaining task on the loop and await them, as `asyncio.run` does
    3. `loop.shutdown_asyncgens()`
    4. stop the loop
    5. join the thread for up to `join_timeout`
    6. `loop.close()`

    It must be safe to call twice.

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_shell_loop.py
import asyncio, contextlib, os, signal, sys, threading, time
import pytest
from shell_loop import ShellLoop

@pytest.fixture
def sl():
    s = ShellLoop()
    yield s
    s.close()

def test_run_returns_result(sl):
    assert sl.run(asyncio.sleep(0, result=42)) == 42

def test_runs_on_dedicated_thread(sl):
    async def name(): return threading.current_thread().name
    assert sl.run(name()) == "devrun-loop"

def test_same_loop_across_calls(sl):
    async def lid(): return id(asyncio.get_running_loop())
    assert sl.run(lid()) == sl.run(lid()) == id(sl.loop)

def test_timeout_raises_builtin_and_cancels(sl):
    cancelled = threading.Event()
    async def slow():
        try:
            await asyncio.sleep(5)
        except asyncio.CancelledError:
            cancelled.set(); raise
    with pytest.raises(TimeoutError):
        sl.run(slow(), timeout=0.05)
    assert cancelled.wait(1)

def test_run_from_loop_thread_raises(sl):
    async def nested():
        sl.run(asyncio.sleep(0))
    with pytest.raises(RuntimeError, match="use 'await' instead"):
        sl.run(nested(), timeout=2)

@pytest.mark.skipif(sys.platform == "win32", reason="POSIX SIGINT delivery")
def test_ctrl_c_cancels_inflight_and_loop_survives(sl):
    cancelled = threading.Event()
    async def slow():
        try:
            await asyncio.sleep(5)
        except asyncio.CancelledError:
            cancelled.set(); raise
    threading.Timer(0.1, os.kill, (os.getpid(), signal.SIGINT)).start()
    t0 = time.monotonic()
    with pytest.raises(KeyboardInterrupt):
        sl.run(slow())
    assert time.monotonic() - t0 < 1
    assert cancelled.wait(1)
    assert sl.run(asyncio.sleep(0, result=1)) == 1

def test_close_runs_stack_on_loop_and_stops_thread():
    s = ShellLoop(); seen = []
    stack = contextlib.AsyncExitStack()
    async def cb(): seen.append(id(asyncio.get_running_loop()))
    stack.push_async_callback(cb)
    loop_id = id(s.loop)
    s.close(stack)
    assert seen == [loop_id]
    assert not s.thread.is_alive() and s.loop.is_closed()
    s.close()  # idempotent

def test_close_with_pending_task_does_not_hang():
    s = ShellLoop()
    async def spawn(): asyncio.get_running_loop().create_task(asyncio.sleep(3600))
    s.run(spawn())
    t0 = time.monotonic(); s.close(join_timeout=2)
    assert time.monotonic() - t0 < 3 and not s.thread.is_alive()
```

- [ ] **Step 2: Run them and confirm they fail.** Run `uv run pytest tests/test_shell_loop.py -v`. Expected: FAIL with `ModuleNotFoundError: shell_loop`.
- [ ] **Step 3: Implement `ShellLoop`** as specified in the Interfaces block. Detect the loop thread with `threading.current_thread() is self.thread`.
- [ ] **Step 4: Run them and confirm they pass.** Run `uv run pytest tests/test_shell_loop.py -v`. Expected: 8 passed (the Ctrl-C test is skipped on Windows).
- [ ] **Step 5: Commit.** `git add -A && git commit -m "test(spike): add ShellLoop with loop-thread guard, timeout and ctrl-c cancellation"`

---

### Task 11: Lifespan and real resources on the shared loop

**Files:**
- Create: `tests/test_lifespan_on_loop.py`

**Interfaces:**
- Consumes `ShellLoop` (Task 10), plus `create_app` and `create_failing_app` (Task 9).
- Produces the fixture `booted(pg_dsn, redis_url) -> tuple[ShellLoop, AsyncExitStack, dict, list[str]]`. It enters `app.router.lifespan_context(app)` on the loop through `stack.enter_async_context`, and its teardown calls `sl.close(stack)`.

- [ ] **Step 1: Write the tests.** Every test in this file is `pytestmark = pytest.mark.acc`.

```python
def test_engine_usable_across_calls(booted):
    sl, _, state, _ = booted
    assert sl.run(select_one(state["engine"])) == 1
    assert sl.run(select_one(state["engine"])) == 1      # second call: no "different loop" error

def test_redis_usable_across_calls(booted):
    sl, _, state, _ = booted
    assert sl.run(state["redis"].ping()) is True
    assert sl.run(state["redis"].ping()) is True

def test_background_task_advances_while_idle(booted):
    sl, _, state, _ = booted
    c1 = state["ticker"].count; time.sleep(0.3)
    assert state["ticker"].count > c1

@pytest.mark.skipif(sys.platform == "win32", reason="POSIX SIGINT delivery")
def test_ctrl_c_during_db_await_keeps_pool_usable(booted):
    sl, _, state, _ = booted
    threading.Timer(0.2, os.kill, (os.getpid(), signal.SIGINT)).start()
    with pytest.raises(KeyboardInterrupt):
        sl.run(sql(state["engine"], "SELECT pg_sleep(5)"))
    assert sl.run(select_one(state["engine"])) == 1

def test_close_runs_shutdown_and_releases_connections(pg_dsn, redis_url):
    sl, stack, state, events = boot(pg_dsn, redis_url)
    sl.run(select_one(state["engine"]))
    sl.close(stack)
    assert events == ["startup", "shutdown"]
    assert spike_connection_count(pg_dsn) == 0           # pg_stat_activity WHERE application_name='devrun-spike'

def test_failing_lifespan_raises_and_cleans_up():
    events: list[str] = []
    sl, stack = ShellLoop(), contextlib.AsyncExitStack()
    app = create_failing_app(events)
    with pytest.raises(RuntimeError, match="boom"):
        sl.run(stack.enter_async_context(app.router.lifespan_context(app)), timeout=5)
    sl.close(stack)
    assert events == ["startup-begin"] and not sl.thread.is_alive()
```

  These helpers live in the same test file:
  - `select_one(engine) -> Coroutine[int]`
  - `sql(engine, stmt: str) -> Coroutine[Any]`
  - `boot(pg_dsn, redis_url)`, which the fixture also uses
  - `spike_connection_count(pg_dsn) -> int`: opens its own short `asyncpg` connection through `asyncio.run` on the main thread, and excludes that connection by `pid <> pg_backend_pid()`
- [ ] **Step 2: Run them.** Run `DEVRUN_ACC=1 uv run pytest tests/test_lifespan_on_loop.py -v`. Expected: 6 passed. If one fails, that's a **finding**, not something to fix inside the spike. Record the failure output verbatim for ADR-0002, and check it against the no-go fallbacks in the roadmap's Phase 1.
- [ ] **Step 3: Commit.** `git add -A && git commit -m "test(spike): prove lifespan resources work across calls on one loop"`

---

### Task 12: IPython integration probes

**Files:**
- Create: `probe_ext.py`, `tests/test_ipython_probes.py`

**Interfaces:**
- Consumes `ShellLoop`.
- Produces:
  - In `probe_ext.py`: `load_ipython_extension(ip) -> None`, which sets `ip.user_ns["probe_loaded"] = True`.
  - The fixture `shell(tmp_path) -> tuple[InteractiveShell, ShellLoop]`. It builds a `traitlets.config.Config` with:
    - `InteractiveShell.loop_runner = sl.run`
    - `InteractiveShell.autoawait = True`
    - `HistoryManager.hist_file = str(tmp_path / "history.sqlite")`

    It then calls `InteractiveShell.instance(config=cfg, user_ns={"asyncio": asyncio, "threading": threading, "run": sl.run})`. Teardown: `InteractiveShell.clear_instance()`, then `sl.close()`.

These tests need no services.

- [ ] **Step 1: Write the tests**

```python
def cell(sh, src):
    res = sh.run_cell(src, store_history=True)
    return res

def test_loop_runner_accepts_callable(shell):
    sh, sl = shell
    assert sh.loop_runner == sl.run

def test_await_cell_runs_on_shell_loop(shell):
    sh, sl = shell
    cell(sh, "await asyncio.sleep(0); lid = id(asyncio.get_running_loop())")
    assert sh.user_ns["lid"] == id(sl.loop)

def test_await_cells_on_loop_thread_sync_cells_on_main(shell):      # Fact 2, made permanent
    sh, _ = shell
    cell(sh, "await asyncio.sleep(0); a = threading.current_thread().name")
    cell(sh, "s = threading.current_thread().name")
    assert (sh.user_ns["a"], sh.user_ns["s"]) == ("devrun-loop", "MainThread")

def test_sync_run_helper_in_sync_cell_works(shell):
    sh, _ = shell
    cell(sh, "x = run(asyncio.sleep(0, result=3))")
    assert sh.user_ns["x"] == 3

def test_sync_run_helper_inside_await_cell_raises_clearly(shell):     # Review Focus 1
    sh, _ = shell
    res = cell(sh, "await asyncio.sleep(0); run(asyncio.sleep(0))")
    assert isinstance(res.error_in_exec, RuntimeError)
    assert "use 'await' instead" in str(res.error_in_exec)

def test_background_task_advances_between_cells(shell):
    sh, _ = shell
    cell(sh, "c = [0]\nasync def tick():\n    while True:\n        c[0] += 1; await asyncio.sleep(0.01)\n"
             "t = asyncio.get_running_loop().create_task(tick()); await asyncio.sleep(0)")
    first = sh.user_ns["c"][0]; time.sleep(0.2)
    assert sh.user_ns["c"][0] > first

@pytest.mark.skipif(sys.platform == "win32", reason="POSIX SIGINT delivery")
def test_ctrl_c_in_await_cell_then_next_cell_works(shell):            # Review Focus 2
    sh, _ = shell
    threading.Timer(0.1, os.kill, (os.getpid(), signal.SIGINT)).start()
    res = cell(sh, "await asyncio.sleep(5)")
    assert isinstance(res.error_in_exec, KeyboardInterrupt)
    cell(sh, "y = await asyncio.sleep(0, result=7)")
    assert sh.user_ns["y"] == 7

def test_history_db_survives_await_cells(shell):
    sh, _ = shell
    for i in range(3):
        assert cell(sh, f"await asyncio.sleep(0); v{i} = {i}").success
    sh.history_manager.writeout_cache()
    inputs = [src for _, _, src in sh.history_manager.get_range(output=False)]
    assert any("v2 = 2" in s for s in inputs)

def test_config_traits_exist_and_extension_loads(shell):
    sh, _ = shell
    from IPython.terminal.interactiveshell import TerminalInteractiveShell
    from IPython.core.shellapp import InteractiveShellApp
    assert "banner1" in TerminalInteractiveShell.class_trait_names()
    assert "extensions" in InteractiveShellApp.class_trait_names()
    sh.extension_manager.load_extension("probe_ext")
    assert sh.user_ns["probe_loaded"] is True
```

- [ ] **Step 2: Run them.** Run `uv run pytest tests/test_ipython_probes.py -v`. Expected: 9 passed. If `test_sync_run_helper_inside_await_cell_raises_clearly` hangs, the loop-thread guard isn't reached; fix `ShellLoop.run`. Any *other* failure is a finding for ADR-0002.
- [ ] **Step 3: Commit.** `git add -A && git commit -m "test(spike): probe IPython loop_runner, threading, ctrl-c and history behaviour"`

---

### Task 13: Lazy namespace probes

**Files:**
- Create: `lazy_ns.py`, `tests/test_lazy_ns.py`

**Interfaces:**
- Produces:
  - `class LazyNamespace(dict)`, constructed as `LazyNamespace(loaders: dict[str, Callable[[], Any]], **initial)`. `__missing__(key)` calls the loader, stores the result, and returns it; when there's no loader it raises `KeyError`. It also has `loaded: list[str]`, recording the order of loads.
  - `def referenced_names(source: str) -> set[str]`: every `ast.Name` in a `Load` context, in the whole tree, including function, lambda, comprehension and class bodies.
  - `class MaterializeNames(ast.NodeTransformer)`, constructed as `MaterializeNames(ns: LazyNamespace)`. `visit_Module` imports every referenced name that has a loader and isn't yet loaded, then returns the tree unchanged. It is registered with `shell.ast_transformers.append(...)`.

**Hypotheses** (strict `xfail` makes an unexpected pass fail loudly, so a wrong hypothesis can't go unnoticed):
- H1: `__missing__` resolves top-level names under IPython.
- H2: `__missing__` does **not** resolve names inside a function defined in the shell, because `LOAD_GLOBAL` bypasses `__missing__`.
- H3: the AST pre-pass resolves names in every context.

- [ ] **Step 1: Write the tests**

```python
CONTEXTS = {
    "top_level":     "r = User",
    "in_function":   "def f():\n    return User\nr = f()",
    "in_lambda":     "r = (lambda: User)()",
    "in_comprehen":  "r = [User for _ in range(1)][0]",
    "in_class_body": "class C:\n    u = User\nr = C.u",
}

def make_shell(use_prepass):
    ns = LazyNamespace({"User": lambda: "USER", "Order": lambda: "ORDER"})
    sh = InteractiveShell.instance(user_ns=ns)
    if use_prepass:
        sh.ast_transformers.append(MaterializeNames(ns))
    return sh, ns

def test_ipython_keeps_dict_subclass_as_user_ns():
    sh, ns = make_shell(False)
    assert sh.user_ns is ns

def test_missing_resolves_top_level():                                   # H1
    sh, _ = make_shell(False)
    sh.run_cell(CONTEXTS["top_level"])
    assert sh.user_ns["r"] == "USER"

@pytest.mark.xfail(strict=True, reason="H2: LOAD_GLOBAL bypasses __missing__")
def test_missing_resolves_inside_function():
    sh, _ = make_shell(False)
    sh.run_cell(CONTEXTS["in_function"])
    assert sh.user_ns.get("r") == "USER"

@pytest.mark.parametrize("ctx", CONTEXTS)
def test_prepass_resolves_every_context(ctx):                             # H3
    sh, _ = make_shell(True)
    assert sh.run_cell(CONTEXTS[ctx]).success
    assert sh.user_ns["r"] == "USER"

def test_prepass_does_not_import_unreferenced():
    sh, ns = make_shell(True)
    sh.run_cell("r = User")
    assert ns.loaded == ["User"]

def test_referenced_names_sees_nested_scopes():
    assert {"User", "Order"} <= referenced_names("def f():\n    return [Order for _ in User]")
```

  Add an autouse fixture that calls `InteractiveShell.clear_instance()` after each test.

  Also add a `__main__` block to `tests/test_lazy_ns.py` that prints a context × {`__missing__`, pre-pass} matrix of outcomes, so the ADR can quote all five contexts for both approaches.
- [ ] **Step 2: Run them.** Run `uv run pytest tests/test_lazy_ns.py -v -rxX`, then `uv run python -m tests.test_lazy_ns` for the matrix. Expected: H1 passes, H2 shows `XFAIL`, and H3 passes for all 5 contexts. Record the matrix output verbatim. An `XPASS(strict)` failure means H2 was wrong; record that too, because it would allow the simpler `__missing__` design.
- [ ] **Step 3: Commit.** `git add -A && git commit -m "test(spike): compare __missing__ vs AST pre-pass for lazy namespace loading"`

---

### Task 14: `Depends(scope="lifespan")` probe (roadmap Q3)

**Files:**
- Create: `lifespan_dep_app.py`, `tests/test_lifespan_scope_dep.py`

**Interfaces:**
- Produces:
  - `def create_dep_app(events: list[str]) -> FastAPI`. It has `async def get_pool()`, which appends `"dep-start"`, yields `"POOL"`, then appends `"dep-end"`. It has a route `GET /pool` with `pool: Annotated[str, Depends(get_pool, scope="lifespan")]` that returns `{"pool": pool}`. There is no explicit `lifespan=`.
  - `class StateInjector`, constructed as `StateInjector(app, state: dict)`. As an ASGI callable, it sets `scope["state"] = dict(state)` for `http` scopes and then calls `app`.
  - `async def asgi_lifespan_startup_shutdown(app) -> tuple[list[dict], Callable[[], Awaitable[None]]]`: drives the ASGI `lifespan` protocol (`lifespan.startup` → `lifespan.startup.complete`) the way a server does. It returns the sent messages and a shutdown coroutine function. This is the **control** path.

- [ ] **Step 1: Write the tests**

```python
def test_control_asgi_lifespan_runs_dep_at_startup():
    events = []; app = create_dep_app(events)
    async def go():
        _, shutdown = await asgi_lifespan_startup_shutdown(app)
        started = list(events); await shutdown(); return started
    assert "dep-start" in asyncio.run(go())
    assert events[-1] == "dep-end"

def test_probe_direct_lifespan_context_runs_dep_at_startup():    # Q3: the answer we need
    events = []; app = create_dep_app(events)
    async def go():
        async with app.router.lifespan_context(app) as state:
            return list(events), state
    started, state = asyncio.run(go())
    print(f"\nQ3 direct lifespan_context: events_at_startup={started} state_keys={list(state or {})} final={events}")
    assert "dep-start" in started          # if this FAILS: record it; Phase 5 must use the ASGI lifespan path

def test_probe_request_after_direct_lifespan_gets_pool():
    events = []; app = create_dep_app(events)
    async def go():
        async with app.router.lifespan_context(app) as state:
            transport = httpx.ASGITransport(app=StateInjector(app, state or {}))
            async with httpx.AsyncClient(transport=transport, base_url="http://t") as c:
                return (await c.get("/pool")).json()
    assert asyncio.run(go()) == {"pool": "POOL"}
```

- [ ] **Step 2: Run them.** Run `uv run pytest tests/test_lifespan_scope_dep.py -v -s`. The control must pass. The two probes answer Q3. **Either result is acceptable.** Record the printed line and pass/fail verbatim. If they fail, read FastAPI 0.166.0's `routing.py` and `dependencies/utils.py` to find where lifespan-scoped values live, and record the file and function names for Phase 5.
- [ ] **Step 3: Commit.** `git add -A && git commit -m "test(spike): probe lifespan-scoped dependencies under direct lifespan_context"`

---

### Task 15: Stdlib fallback console

**Files:**
- Create: `console.py`, `tests/test_console.py`

**Interfaces:**
- Consumes `ShellLoop`.
- Produces `class AsyncConsole(code.InteractiveConsole)`, constructed as `AsyncConsole(ns: dict, shell_loop: ShellLoop)`:
  - Its compile flags include `ast.PyCF_ALLOW_TOP_LEVEL_AWAIT`.
  - `runcode(code)`: if `code.co_flags & inspect.CO_COROUTINE`, it runs `shell_loop.run(types.FunctionType(code, self.locals)())`. Otherwise it calls `exec(code, self.locals)`. Exceptions go to `self.showtraceback()`, and `KeyboardInterrupt` is reported, not propagated. Modelled on CPython's `asyncio/__main__.py`.

- [ ] **Step 1: Write the tests**

```python
@pytest.fixture
def con():
    sl = ShellLoop(); ns = {"asyncio": asyncio}
    yield AsyncConsole(ns, sl), ns, sl
    sl.close()

def test_top_level_await(con):
    c, ns, _ = con
    c.push("x = await asyncio.sleep(0, result=5)")
    assert ns["x"] == 5

def test_await_runs_on_shell_loop(con):
    c, ns, sl = con
    c.push("await asyncio.sleep(0); lid = id(asyncio.get_running_loop())")
    assert ns["lid"] == id(sl.loop)

def test_error_does_not_kill_console(con, capsys):
    c, ns, _ = con
    c.push("1/0"); c.push("y = 2")
    assert ns["y"] == 2 and "ZeroDivisionError" in capsys.readouterr().err

def test_multiline_async_def_then_await(con):
    c, ns, _ = con
    for line in ["async def f():", "    return 3", ""]:
        c.push(line)
    c.push("z = await f()")
    assert ns["z"] == 3
```

- [ ] **Step 2: Run them and confirm they fail.** Run `uv run pytest tests/test_console.py -v`. Expected: FAIL with `ModuleNotFoundError: console`.
- [ ] **Step 3: Implement `AsyncConsole`.**
- [ ] **Step 4: Run them and confirm they pass.** Run `uv run pytest tests/test_console.py -v`. Expected: 4 passed.
- [ ] **Step 5: Commit.** `git add -A && git commit -m "test(spike): stdlib async console fallback on the shared loop"`

---

### Task 16: Real terminal smoke test

**Files:**
- Create: `run_shell.py`, `tests/test_terminal_smoke.py`

**Interfaces:**
- `run_shell.py` is a script. It:
  1. Reads DSNs from `DEVRUN_TEST_PG_DSN` / `DEVRUN_TEST_REDIS_URL` (falling back to the Global Constraints defaults).
  2. Boots `create_app` on a `ShellLoop` via an `AsyncExitStack`.
  3. Builds `ns` = `{app, engine, redis, ticker, run, asyncio, ping}`, where `async def ping() -> int` runs `SELECT 1`.
  4. Calls `IPython.start_ipython(argv=[], user_ns=ns, config=cfg)`, where `cfg` sets `loop_runner = sl.run`, `autoawait = True`, `TerminalInteractiveShell.banner1 = "DEVRUN SPIKE\n"`, `TerminalInteractiveShell.colors = "nocolor"`, and `HistoryManager.hist_file = ":memory:"`.
  5. After `start_ipython` returns, calls `sl.close(stack)` and prints `f"events: {events}"`.

- [ ] **Step 1: Write the test.** Mark it `pytest.mark.acc` and `pytest.mark.pty`, with `timeout = 60`. Spawn `pexpect.spawn("uv run python run_shell.py", env={**os.environ, "TERM": "dumb"}, encoding="utf-8", timeout=15)`, then:
  1. expect `"DEVRUN SPIKE"`
  2. `sendline("await ping()")` → expect `"1"`
  3. `sendline("a = ticker.count")`, sleep 0.3 s, `sendline("ticker.count > a")` → expect `"True"`
  4. `sendline("await asyncio.sleep(10)")`, sleep 0.3 s, `sendintr()` → expect `"KeyboardInterrupt"`
  5. `sendline("await ping()")` → expect `"1"`
  6. `sendline("exit")` → expect `"events: ['startup', 'shutdown']"`, then expect `pexpect.EOF`
  7. `close()`, then assert `exitstatus == 0`
- [ ] **Step 2: Run it.** Run `DEVRUN_ACC=1 uv run pytest tests/test_terminal_smoke.py -v`. Expected: 1 passed. If matching the prompt_toolkit output is flaky under `TERM=dumb`, set `TerminalInteractiveShell.simple_prompt = True` in `run_shell.py`, re-run, and note the change in ADR-0002 (Phase 2's smoke tests will need the same setting).
- [ ] **Step 3: Manual check (≈2 min).** Run `uv run python run_shell.py` yourself. Try Tab completion on `engine.`, ↑ history, Ctrl-C during `await asyncio.sleep(10)`, then Ctrl-D. Note anything that feels wrong.
- [ ] **Step 4: Commit.** `git add -A && git commit -m "test(spike): end-to-end pexpect smoke test of the one-loop IPython shell"`

---

### Task 17: ADR-0002, Windows probe and the go/no-go decision

**Files:**
- Create: `docs/adr/0002-one-loop-runtime.md`
- Modify: `docs/ROADMAP.md` (Phase 1 checkboxes, §6 rows Q2, Q3, Q3b, Q5), `mkdocs.yml` (add ADR-0002 to `nav`)

- [ ] **Step 1: Windows probe (best effort).** If a Windows machine is available, run `uv run pytest tests/test_shell_loop.py tests/test_ipython_probes.py tests/test_console.py -v` there, then run `run_shell.py` and press Ctrl-C during `await asyncio.sleep(10)`. Record what happens. If no machine is available, write "Q5: not tested; deferred to Phase 8".
- [ ] **Step 2: Collect the evidence.** From `spikes/one_loop`, run:

  ```bash
  DEVRUN_ACC=1 uv run pytest -v -rxX -s 2>&1 | tee /tmp/spike-results.txt
  uv run python -m tests.test_lazy_ns
  uv run python -c "import IPython, fastapi, sqlalchemy, sys; print(sys.version, IPython.__version__, fastapi.__version__, sqlalchemy.__version__)"
  ```

- [ ] **Step 3: Write ADR-0002** using the template headings. It must contain:
  - **Decision:** `GO`, or `NO-GO → fallback (a)/(b)/(c)` from the roadmap.
  - **Evidence:** a table with one row per test in Tasks 10–16 and its result. Quote any failure text verbatim.
  - **Versions:** the exact versions printed in Step 2.
  - **Confirmed config:** the traitlet names and value types that actually worked: `loop_runner` as a callable, `autoawait`, `banner1`, `extensions`, `HistoryManager.hist_file`, `colors`, and `simple_prompt` if it was needed.
  - **Finding F1:** `await` cells run on the loop thread and sync cells on the main thread. Consequences for Phase 2:
    - `ShellLoop.run`'s loop-thread guard is mandatory.
    - Document that blocking sync code inside an `await` cell blocks background tasks.
    - Thread-local state set during boot is only visible in `await` cells.
  - **Lazy namespace decision:** the outcome matrix and the chosen approach: `__missing__`, the AST pre-pass, or both.
  - **Q3 answer:** whether the direct `lifespan_context` runs `scope="lifespan"` deps, and what Phase 5 must do about it.
  - **Fallback console:** status.
  - **Q5:** status (from Step 1).
  - **Spike disposition:** `spikes/one_loop/` stays until Phase 2 productionises `ShellLoop`, `AsyncConsole` and the lazy namespace, then gets deleted. The tests move into `packages/devrun/tests/`.
- [ ] **Step 4: Update the roadmap.** Tick Phase 1 steps 1.1–1.9. Mark Q2, Q3, Q3b and Q5 "Answered: ADR-0002", or "Deferred" for Q5 if untested. If the decision is NO-GO, rewrite Phase 2's steps 2.5 and 4.9 around the chosen fallback before closing the phase.
- [ ] **Step 5: Verify the docs build.** Run `uvx nox -s docs` from the repo root. Expected: exit code 0.
- [ ] **Step 6: Commit and tag.**

  ```bash
  git add -A
  git commit -m "docs: ADR-0002 one-loop runtime go/no-go with spike evidence"
  git tag phase-1-done
  ```

  The maintainer reviews ADR-0002 before Phase 2 planning starts.

---

## Exit criteria

- **Phase 0 (rescoped):** `uvx nox` passes every session locally, including `acc` with services up and `docs`. `ci.yml` passes actionlint. Publishing exit criteria move to deferred Tasks 6 and 8.
- **Phase 1:** ADR-0002 is merged with a GO or a chosen fallback, backed by the Task 10–16 test results, and roadmap questions Q2, Q3 and Q3b are answered.
