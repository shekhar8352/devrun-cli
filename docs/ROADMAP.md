# devrun — Development Roadmap

**Goal:** Ship `devrun` 0.1.0: a Python CLI that opens an app-aware, async-correct REPL for FastAPI projects, with a rollback sandbox and a read-only production mode. Build it on a launch-spec and adapter contract that Node (0.2) and Go (0.3) runtimes can plug into later.

**Spec:** [`docs/design/devshell-v1-design.md`](design/devshell-v1-design.md). Every phase below implements part of it. Section references (§) point there.

**Detailed plans:** Phases 0–1 → [`superpowers/plans/2026-12-10-phase-0-1-foundations-and-spike.md`](superpowers/plans/2026-12-10-phase-0-1-foundations-and-spike.md)

**Budget:** 8–10 focused hours a week. 0.1.0 is estimated at **13–19 weeks**.

---

## 1. How we will approach it

Seven working rules. They apply to every phase.

1. **Risk first.** The one-loop REPL (§ "One loop, owned by a thread") can kill the whole design, so it gets proven in a throwaway spike (Phase 1) before anything permanent is built on it. The phase ends with an explicit go/no-go decision.
2. **Walking skeleton before breadth.** After the spike, build the thinnest possible end-to-end path: `devrun` → launch spec → `exec` runtime → load adapter → boot lifespan → IPython. Then widen each layer. This changes the design doc's strict M2→M3→M4 order. The reason: problems at the boundaries (spec format, entry-point loading, `exec` and TTY ownership) show up in week 4 instead of week 12.
3. **Contract-first.** The launch spec (`spec_version: 1`) and the adapter Protocol (API `0.1`) are written down and tested before the code that uses them. Changing either needs a short ADR.
4. **One detailed plan per phase, written just in time.** This roadmap fixes scope, order and exit criteria. When a phase starts, we write its own TDD implementation plan in `docs/superpowers/plans/YYYY-MM-DD-<phase>.md`, using what the earlier phases taught us.
5. **TDD, three test layers** (§ conformance kit). Unit tests run in-process. Integration tests run against real Postgres and Redis behind `DEVRUN_ACC=1`. Keep pexpect pty smoke tests to two or three.
6. **Each phase ends in something releasable.** Dev releases (`0.0.N`) go to TestPyPI from CI, so the release pipeline is exercised all the time instead of only on launch day.
7. **Decisions are recorded.** Each decision gets a short ADR in `docs/adr/NNNN-title.md`: context, decision, consequences. Open questions (§ "Risks") are tracked in §6 below until an ADR closes them.

---

## 2. Target repository layout

This is a uv-workspace monorepo. Official adapters live in the same repo, as § "Open-source setup" specifies.

```
devrun-cli/
├── pyproject.toml                 # uv workspace root (dev tooling only)
├── noxfile.py                     # lint, typecheck, tests × py3.10–3.14 × FastAPI {min, latest}
├── docker-compose.yml             # postgres + redis for local integration tests
├── release-please-config.json     # one release PR per package
├── .github/workflows/             # ci.yml, release.yml
├── packages/
│   ├── devrun/                  # core: launcher + runtime + contract + testing kit
│   │   └── src/devrun/
│   │       ├── adapter.py         # Detection, Entry, ShellContext, Capabilities, Adapter (API 0.1)
│   │       ├── spec.py            # LaunchSpec dataclass, JSON (de)serialisation, spec_version
│   │       ├── cli/               # Typer app: main.py, discover.py (interpreter), detect.py (framework),
│   │       │                      #   config.py, envclass.py, statedir.py, doctor.py, handoff.py
│   │       ├── runtime/           # __main__.py (--spec / --describe / --script), loop.py, loader.py,
│   │       │                      #   namespace.py, banner.py, prompt.py, ipython.py, ipython_ext.py,
│   │       │                      #   console.py (stdlib fallback), startup.py, reload.py
│   │       ├── safety/            # policy.py, redact.py, audit.py, paste_guard.py
│   │       └── testing/           # pytest plugin: get_adapter_test_class, transcript driver
│   └── devrun-fastapi/
│       └── src/devrun_fastapi/  # adapter.py, discover.py, boot.py, state_injector.py,
│                                  #   introspect.py, deps.py, sandbox.py, client.py, echo.py
├── fixtures/apps/                 # the 8 v1 fixture apps (each its own tiny project)
├── spikes/one_loop/               # Phase 1 throwaway, deleted or archived after the ADR
├── templates/adapter-cookiecutter/
└── docs/                          # MkDocs Material site + design/, adr/, superpowers/plans/
```

---

## 3. Phase overview

| # | Phase | Maps to | Weeks (part-time) | Cumulative | Gate / exit criterion |
|---|---|---|---|---|---|
| 0 | Decisions & foundations | M0 | 1–2 | wk 2 | Empty package publishes to TestPyPI from CI |
| 1 | Spike: the one-loop REPL | M1 | 1–2 | wk 4 | **Go/no-go ADR** on the loop design + answers to 4 unknowns |
| 2 | Walking skeleton | M2+M3+M4 (thin) | 2 | wk 6 | `devrun` in a fixture project opens IPython with lifespan state; `await` works; exit runs shutdown |
| 3 | Launcher complete | M2 | 1.5–2.5 | wk 8.5 | Right venv chosen in 6 project layouts on Linux + macOS |
| 4 | Runtime complete | M3 | 2–3 | wk 11.5 | Runtime passes integration tests with a dummy adapter |
| 5 | FastAPI adapter complete | M4 | 3–4 | wk 15.5 | All 8 fixture apps boot and pass integration tests |
| 6 | Safety | M5 | 2–3 | wk 18.5 | Safety conformance tests green on Postgres |
| 7 | Conformance kit, docs, launch | M6 | 2 | wk 19–20 | A second person writes a toy adapter from docs only; **0.1.0 on PyPI** |
| 8 | 0.1.x stabilisation | — | feedback-driven | — | Adoption gate for Node/Go (see Phase 8) |
| 9 | Node runtime | 0.2 | ~8–12 | — | Express + Fastify adapters pass the transcript conformance suite |
| 10 | Go runtime + front-door decision | 0.3 | ~12 | — | Gin adapter passes the transcript suite; native front door ADR |
| 11 | Adapter API 1.0 freeze | 1.0 | — | — | Contract validated by 3 languages |

Phase 2 doesn't add time to the total. It pulls work forward from Phases 3–5, which are shorter as a result. The total still lands inside 13–19 weeks.

```
P0 ──► P1 ──(go)──► P2 ──► P3 ─┐
                         │      ├──► P5 ──► P6 ──► P7 ──► 0.1.0 ──► P8 ──(gate)──► P9 ──► P10 ──► P11
                         └──► P4 ┘
```
Once Phase 2 is done, Phases 3 and 4 touch disjoint packages (`cli/` vs `runtime/`), so they can run in parallel if a second contributor shows up.

---

## 4. Phases in detail

### Phase 0 — Decisions & foundations (M0) · 1–2 weeks

**Goal:** Every irreversible or slow-to-change decision is made, and the repo/CI/release pipeline works end-to-end on an empty package.

**Steps**

- [x] **0.1 Decide the name (D1).** Decided: **`devrun`** (ADR-0001). The original placeholder `devshell` is taken on PyPI and npm.
- [ ] **0.2 Reserve the name** on PyPI. *(Deferred until we decide to publish. npm `devrun` is taken, so the Node runtime will use `devrun-runtime` or `@devrun/runtime`, both free on 2026-12-10.)*
- [ ] **0.3 Governance setup:** GitHub org and second admins. *(Deferred: solo, unpublished project for now. Revisit before any public release.)*
- [x] **0.4 Initialise the repo:** `git init`, uv workspace, `packages/devrun` and `packages/devrun-fastapi` (src layout, `requires-python = ">=3.10"`), ruff, pyright or mypy, pytest, pre-commit, `.editorconfig`.
- [x] **0.5 Repo hygiene:** Apache-2.0 `LICENSE`, `CONTRIBUTING.md` (Conventional Commits, AI-PR policy), Contributor Covenant, `SECURITY.md`, issue forms (bug / adapter request / new-adapter announcement), `CODEOWNERS` per package.
- [x] **0.6 Local services:** a `docker-compose.yml` with Postgres 16 and Redis 7. Add a `DEVRUN_ACC=1` pytest marker and conftest gate.
- [x] **0.7 nox:** sessions `lint`, `typecheck`, `tests` (py3.10–3.14), `tests_fastapi_min` and `tests_fastapi_latest`, `acc` (integration).
- [x] **0.8 CI:** a GitHub Actions `ci.yml`. Linux matrix with `services:` postgres and redis. A lighter macOS and Windows job without pty tests.
- [ ] **0.9 Release:** release-please and Trusted Publishing to TestPyPI. *(Deferred until we decide to publish; plan Task 6.)*
- [x] **0.10 Docs skeleton:** MkDocs Material with `docs/adr/0000-template.md`, plus a docs build step in CI. *(Note: Material for MkDocs reaches end of life on 2027-05-05; its successor Zensical reads `mkdocs.yml`. Re-evaluate before Phase 7.)*

**Deliverables (rescoped 2026-12-10 for a solo, unpublished project):** a git repo with a uv workspace, hygiene files, local Postgres/Redis, nox sessions that all pass locally, a CI workflow ready for whenever a remote exists, and a docs build.
**Exit:** `uvx nox` runs every session green locally (lint, typecheck, tests on 3.10–3.14, acc with services up, docs). The TestPyPI publish exit moves to whenever we decide to publish.

---

### Phase 1 — Spike: the one-loop REPL (M1) · 1–2 weeks · **GO/NO-GO GATE**

**Goal:** Prove or disprove the central design: one persistent event-loop thread drives the lifespan and every IPython cell. Answer the unknowns that later phases depend on. All code lives in `spikes/one_loop/` and is thrown away afterwards. What we keep is the findings.

**Steps**

- [ ] **1.1 Spike app:** a "full-stack-template" style FastAPI app. Its lifespan creates an async SQLAlchemy engine (asyncpg) and a `redis.asyncio` client, and starts a background task that increments a counter every 0.5 s. All three are yielded as lifespan state.
- [ ] **1.2 `ShellLoop`** as sketched in the spec. Boot with `ShellLoop.run(stack.enter_async_context(app.router.lifespan_context(app)))`.
- [ ] **1.3 IPython wiring.** Confirm the exact IPython 9 traitlets: does `InteractiveShell.loop_runner` accept a callable or need an import string? Do `TerminalInteractiveShell.banner1` and `InteractiveShellApp.extensions` exist? Is `autoawait` respected with `start_ipython(user_ns=…)`? Record every name and version.
- [ ] **1.4 Behaviour checks.** Each becomes an automated test where possible:
  - [ ] `await` on the engine and on Redis works in cell 1 and again in cell 5, with no "attached to a different loop" error.
  - [ ] The background counter advances between prompts while the REPL is idle.
  - [ ] Ctrl-C during `await asyncio.sleep(30)` cancels that coroutine, and the loop and pools still work in the next cell.
  - [ ] Exit closes the stack on the same loop. Lifespan shutdown runs, and `pg_stat_activity` returns to baseline.
  - [ ] Sync helper `run(coro)` works from a plain function defined in the shell.
- [ ] **1.5 Lazy-loading check (new risk, not in spec).** IPython executes cells with separate globals and locals mappings. Find out whether a `__missing__`-based lazy namespace works:
  - (a) for top-level names (`LOAD_NAME`)
  - (b) for names used *inside functions defined in the shell* (`LOAD_GLOBAL` bypasses `__missing__` on dict subclasses)

  If (b) fails, Phase 4 switches to lazy *proxy objects* placed in the namespace.
- [ ] **1.6 `Depends(scope="lifespan")`:** does entering `lifespan_context` directly initialise lifespan-scoped dependencies, or do they need the ASGI `Router.lifespan` path? Write a minimal fixture app and record the answer.
- [ ] **1.7 Stdlib fallback:** run the same checks with `code.InteractiveConsole` plus `PyCF_ALLOW_TOP_LEVEL_AWAIT`, submitting to the loop thread. This confirms the safety net works.
- [ ] **1.8 Windows note (best effort):** check Ctrl-C delivery to the main thread while it blocks on `fut.result()`. Record the answer as "unknown" if no Windows machine is available.
- [ ] **1.9 Write ADR-0002 "One-loop runtime"** with the go/no-go decision, the confirmed traitlet names, and the answers to 1.5 and 1.6.

**No-go fallbacks**, in order:
- (a) make the stdlib console primary, with IPython optional;
- (b) run the IPython shell itself on a loop-aware runner, ptpython-style;
- (c) give up "background tasks advance between cells" and document it.

**Exit:** ADR-0002 merged with a clear GO (or a chosen fallback), and 4 open questions closed: traitlets, lazy namespace, lifespan-scoped deps, stdlib fallback.

---

### Phase 2 — Walking skeleton · ~2 weeks

**Goal:** The thinnest real path through all three layers, in production code with tests. Every boundary gets exercised once.

**Steps**

- [ ] **2.1 Contract module** `devrun/adapter.py`: `Detection`, `Entry`, `ShellContext`, `Capabilities`, `Adapter` exactly as in the spec (API `(0, 1)`). Unit tests check that a minimal class satisfies the Protocol.
- [ ] **2.2 Launch spec** `devrun/spec.py`: a `LaunchSpec` dataclass covering every field of the spec's JSON example, with `to_json`/`from_json` and validation (unknown `spec_version` → readable error). Publish a JSON Schema at `docs/reference/launch-spec.schema.json`. Round-trip tests.
- [ ] **2.3 Runtime entry** `python -m devrun.runtime`:
  - `--describe` prints `{runtime_version, spec_versions: [1], adapters: [{name, api_version, language}]}`. Detection scores come in Phase 3.
  - `--spec PATH` boots.
- [ ] **2.4 Adapter loading:** `importlib.metadata.entry_points(group="devrun.adapters")`. Refuse a different major API version, warn on a newer minor.
- [ ] **2.5 `ShellLoop` + IPython start**, productionised from the spike using the confirmed traitlets. `ctx.stack` closes in `finally` and via `atexit`.
- [ ] **2.6 Minimal `devrun-fastapi`:** registered as an entry point. `detect()` reads the explicit `app` only. `boot()` loads `module:attr` and enters the lifespan. `namespace()` returns `app` and the lifespan state entries.
- [ ] **2.7 Minimal launcher** (`devrun` Typer command). Supports `--app` and `--python` only, otherwise uses `./.venv/bin/python`. It writes the spec to the state dir, runs `--describe`, checks `spec_version`, then `os.execv`s the runtime.
- [ ] **2.8 First fixture app** `fixtures/apps/async_sqlalchemy` (async SQLAlchemy + asyncpg) with its own `.venv` that installs both packages in editable mode.
- [ ] **2.9 First pexpect smoke test:** spawn `devrun` in the fixture, run `await` against the engine, then `exit`. Assert that the lifespan shutdown marker was printed.
- [ ] **2.10 Dev release** `0.0.2` to TestPyPI.

**Exit:** From the fixture project, `devrun` opens IPython with `app` and the engine in the namespace. `await` works across cells, and exit runs lifespan shutdown. The smoke test is green in CI.

---

### Phase 3 — Launcher complete (M2) · 1.5–2.5 weeks

**Goal:** `devrun` picks the right interpreter, framework and config in every common project layout, or explains clearly why it can't.

**Steps**

- [ ] **3.1 Interpreter discovery** in ty's order:
  1. `--python` or `[tool.devrun] python`
  2. `VIRTUAL_ENV`
  3. a non-base Conda env
  4. `./.venv`
  5. `python3`/`python` on PATH, with a warning

  One unit test per rung, using tmp dirs and fake env vars.
- [ ] **3.2 `--via uv|poetry|pdm`:** wraps the runtime command in `uv run` / `poetry run` / `pdm run`.
- [ ] **3.3 Config loading and precedence:** CLI flags, then `DEVRUN_*` env vars, then `devrun.toml`, then `[tool.devrun]`, then defaults. Table-driven tests cover every pairwise override.
- [ ] **3.4 Framework detection:** read `[project].dependencies`, optional-dependencies, `[dependency-groups]`, `requirements*.txt` and lockfiles, then merge with each adapter's `detect()` score from `--describe`. If scores tie, prompt once and persist the answer to `devrun.toml`.
- [ ] **3.5 Missing runtime:** if `devrun.runtime` isn't importable in the target interpreter, detect the project manager (uv / poetry / pdm / pip) and print the exact install command, for example `uv add --dev "devrun[fastapi]"`. Exit non-zero.
- [ ] **3.6 Handshake hardening:** a `spec_version` or adapter-API mismatch gives a go-plugin-style human-readable error.
- [ ] **3.7 Environment classification, launcher side:** `--env` / `[tool.devrun] env`, then `APP_ENV`, `ENV`, `ENVIRONMENT`, `FASTAPI_ENV`, `PYTHON_ENV`. Non-localhost or managed-cloud DB/Redis hosts in the env produce *warnings only*. The adapter's `environment()` hint is merged in at runtime (Phase 6).
- [ ] **3.8 State dir and history path:** `$XDG_STATE_HOME` or `~/.local/state/devrun/<project-hash>/history`, mode 0600. The hash is computed from the absolute `project_root`.
- [ ] **3.9 `devrun doctor`:** interpreter chosen and why, runtime version, adapters and scores, config sources, env classification. `devrun adapters` lists them.
- [ ] **3.10 Six layout fixtures:** uv `.venv`, active `VIRTUAL_ENV`, conda env, poetry (out-of-tree env via `--via poetry`), PATH fallback, runtime-missing.

**Exit:** On Linux and macOS, the launcher picks the right interpreter, or prints the right install hint, in all 6 layouts. `doctor` output explains each decision.

---

### Phase 4 — Runtime complete (M3) · 2–3 weeks

**Goal:** The runtime gives the same UX whatever the framework, proven with a dummy adapter so that nothing FastAPI-specific leaks in.

**Steps**

- [ ] **4.1 Dummy test adapter** `tests/dummy_adapter`: entry point registered in the test env. It exposes groups, colliding names, a resource with a secret DSN, and a background task.
- [ ] **4.2 Namespace merge:** grouped entries (`models` / `services` / `resources` / `settings` / `helpers`). Collisions follow shell_plus: last-in loses, and module-prefix aliases are created (`schemas_User`). Every resolution is reported to the banner.
- [ ] **4.3 Include/exclude** from `spec.imports`. Glob tests.
- [ ] **4.4 Lazy loading**, implemented the way the Phase 1 finding decided (`__missing__` or proxies). `--eager` restores eager imports. Test: a name used inside a shell-defined function resolves.
- [ ] **4.5 Banner:** grouped counts, an "N objects imported automatically" summary, masked DSNs and `SecretStr`, and collision notes.
- [ ] **4.6 Prompt:** `project(env)>`, red for production, with `[sandbox]` / `PROD-WRITE` variants (the variants are wired up in Phase 6). Tested via prompt_toolkit `create_pipe_input()`/`DummyOutput()`.
- [ ] **4.7 IPython extension** `ipython_ext.py`: `%models`, `%deps`, `%atimeit`, `%reset_deps`, `%reload`. `%sql` and `%echo` register only if the adapter reports `sql_echo`.
- [ ] **4.8 `%reload` = restart:** close the stack on the loop, then `os.execv` the runtime with the same spec. History survives, and the startup file is replayed.
- [ ] **4.9 Stdlib fallback console:** used automatically when IPython isn't importable. Same namespace, banner and loop.
- [ ] **4.10 Startup file:** runs `.devrun_startup.py` in the namespace after boot. If it raises, show the traceback and keep the shell usable.
- [ ] **4.11 `devrun run script.py`:** same boot, runs the script with the namespace as globals, then tears down. The sandbox default is decided in Phase 6 (open question Q6).
- [ ] **4.12 History:** redirect IPython's SQLite history into the state dir with 0600 permissions. Redact secret patterns before they are written. Disable history when the spec says `history.enabled = false`.
- [ ] **4.13 Transcript mode (early):** `--script cells.json --emit-json` runs the cells non-interactively and emits JSON results. Phase 7's conformance kit is built on it, so build it now while the runtime is fresh.

**Exit:** Integration tests drive the runtime with the dummy adapter through transcript mode: namespace, collisions, lazy loading, magics, fallback console, startup file, `run`, and restart are all green.

---

### Phase 5 — FastAPI adapter complete (M4) · 3–4 weeks

**Goal:** Real-world FastAPI projects boot and are fully explorable.

**Steps**

- [ ] **5.1 Fixture apps:** the 8 from the spec.
  1. async SQLAlchemy + asyncpg (from Phase 2)
  2. sync SQLAlchemy
  3. SQLModel
  4. Redis in lifespan
  5. legacy `@app.on_event`
  6. `create_app()` factory
  7. mounted sub-app with its own lifespan
  8. `Depends(scope="lifespan")`
- [ ] **5.2 App discovery:**
  1. explicit `app` setting or `--app`
  2. fastapi-cli file order (`main.py`, `app.py`, `api.py`, `app/main.py`, `app/app.py`, `app/api.py`)
  3. names `app`, then `api`, then the first `FastAPI` instance in the module

  Add the `__init__.py` walk-up with `sys.path` insertion, and factory refs `pkg.main:create_app()`. Scores: 90 when the app is confirmed, 50 when FastAPI is only a dependency.
- [ ] **5.3 Boot:** `lifespan_context` plus mounted sub-app lifespans (`--boot-mounts`, default true), with state merged. Apply the Phase 1 finding for `scope="lifespan"`. Test: no listening socket opens during boot.
- [ ] **5.4 `StateInjector`** and the in-process `client` (`httpx.AsyncClient(transport=ASGITransport(app=StateInjector(app, state)))`). Test: an endpoint that reads `request.state.db` works through `await client.get(...)`.
- [ ] **5.5 Introspection:**
  - **Models:** `DeclarativeBase` registries, SQLModel tables, Beanie/ODMantic documents. Optionally walk `models` packages first.
  - **Settings:** the first `BaseSettings` instance.
  - **Resources:** lifespan state, `app.state`, and module globals that are engines, sessionmakers or Redis clients.
  - **Services:** callables in `services`/`crud`/`repositories` modules.
- [ ] **5.6 `environment()`:** returns `settings.environment` (or a similar field) as the hint.
- [ ] **5.7 `dep()`** for:
  - plain, async, generator and async-generator deps
  - `dependency_overrides`
  - `Annotated[..., Depends()]` unwrapping
  - nested `Depends`, via the version-guarded `solve_dependencies` fallback
  - the `headers=`/`as_user=` synthetic request

  `%reset_deps` closes the session stack.
- [ ] **5.8 SQL echo:** `%echo on|off` toggles `engine.echo` on discovered engines. `%sql "SELECT …"` runs on the main engine.
- [ ] **5.9 `%models` / `%deps` data:** the adapter supplies the model list (table, columns) and the dependency graph of routes.
- [ ] **5.10 FastAPI version matrix:** CI runs against the minimum supported FastAPI and the latest. The private-API path fails with a readable message on unknown versions.

**Exit:** With `DEVRUN_ACC=1`, all 8 fixture apps boot, expose the expected namespace groups, pass `dep()` and `client` tests, and tear down to a clean `pg_stat_activity` baseline. This holds on both FastAPI versions.

---

### Phase 6 — Safety (M5) · 2–3 weeks

**Goal:** Implement the production safety ladder from the spec's table, plus the dev sandbox. **Non-negotiable for 0.1:** read-only-by-default in production, and refusal when that can't be enforced.

**Steps**

- [ ] **6.1 `guard(ctx, mode)` in the adapter:**
  - Per discovered engine (sync and async): an outer connection plus a transaction, rollback pushed on `ctx.stack`, and a `sessionmaker` with `join_transaction_mode="create_savepoint"`.
  - Patch both paths: `dependency_overrides` for session deps, and module attributes for `SessionLocal`/`async_session`.
  - Return the names that were actually guarded.
- [ ] **6.2 `read_only`:** `SET TRANSACTION READ ONLY` on Postgres. Report non-Postgres engines as unguarded for read-only.
- [ ] **6.3 Runtime policy engine** `safety/policy.py`:
  - final env classification (launcher result plus the adapter hint)
  - `production = "read_only" | "refuse" | "allow"`, default `read_only`
  - refuse if any discovered engine is left unguarded and writes are not allowed
- [ ] **6.4 Write unlock:** `--allow-production-writes` **and** typing the app name at a confirmation prompt. The prompt becomes `app(PROD-WRITE)>`.
- [ ] **6.5 Non-TTY in production:** refused unless `--allow-production-writes --non-interactive-confirm=<app-name>` is passed.
- [ ] **6.6 Sandbox UX:**
  - `--sandbox` flag
  - `[sandbox]` prompt tag
  - statement counter, and "N statements rolled back" on exit
  - 30-minute default timeout that warns, then rolls back
- [ ] **6.7 Redaction:** secret-pattern redaction for history and the audit log. `repr` masking of `SecretStr` and DSN passwords in the banner and output.
- [ ] **6.8 History off in production.**
- [ ] **6.9 Audit log** (optional `audit_log = "path"`): JSONL with timestamp, user, host, env and redacted input. *(May slip to 0.1.x.)*
- [ ] **6.10 Paste guard:** in production, multi-line pastes need confirmation. *(May slip to 0.1.x.)*
- [ ] **6.11 Redis:** print a warning banner line in production (no rollback is possible).
- [ ] **6.12 Escape-hatch honesty:** document what the sandbox does *not* cover (§ "Sandbox mode"). Test that code calling `engine.connect()` directly is surfaced as unguarded where detectable.
- [ ] **6.13 Decide Q6:** should `devrun run` default to sandbox? Record the decision in an ADR.

**Exit:** Safety tests pass on Postgres:
- sandbox writes roll back, through both `dep()` and `client`
- production becomes read-only
- a write in production fails
- refusal triggers on an unguarded engine
- the unlock flow works
- secrets never reach the history file

---

### Phase 7 — Conformance kit, docs, launch (M6) · ~2 weeks

**Goal:** "Official adapter" becomes a test result, and a stranger can use the tool and extend it.

**Steps**

- [ ] **7.1 `devrun.testing`:** a pytest plugin with `get_adapter_test_class(adapter_cls, fixture_app, services, expect)`. The generated tests cover:
  - detect scores the fixture and rejects a non-matching project
  - no listening port during boot
  - lifespan state is reachable
  - `await` works on the shell loop
  - a background task advances between cells
  - the expected groups exist
  - secrets are masked
  - sandbox writes roll back, and `guard()` reports every engine
  - production classification triggers read-only
  - teardown returns to the `pg_stat_activity` baseline

  The assertions go through `--describe` and transcript mode, so they stay language-neutral.
- [ ] **7.2 Run the kit against `devrun-fastapi`** in CI. The adapter must pass its own kit.
- [ ] **7.3 Adapter cookiecutter** in `templates/adapter-cookiecutter`, with Apache-2.0 or MIT choice, the entry point, and a conformance test stub.
- [ ] **7.4 Docs site:**
  - Quickstart
  - Configuration reference
  - Launch spec reference
  - FastAPI guide (`dep`, `client`, magics)
  - Sandbox (what it does and doesn't cover)
  - Production safety
  - Writing an adapter
  - Troubleshooting (`doctor`)
- [ ] **7.5 Terminal recording** for the README: auto-imported models, `await` on a service, the red production prompt.
- [ ] **7.6 External validation:** someone other than the maintainer writes a toy adapter using only the docs. Fix every doc gap they hit.
- [ ] **7.7 Release 0.1.0** to real PyPI via Trusted Publishing.
- [ ] **7.8 Launch:** r/FastAPI, Show HN, and a link back from FastAPI #1049 / discussion #7621.

**Exit:** Step 7.6 succeeds, and `uv add --dev "devrun[fastapi]"` followed by `devrun` works in a fresh FastAPI project.

---

### Phase 8 — 0.1.x stabilisation · ongoing

- Triage issues and fix boot failures in real-world layouts; add each one as a new fixture.
- Ship whatever slipped from Phase 6: the audit log and the paste guard.
- v1.x candidates: a Redis write-blocking proxy and Redis isolation (Q4); Windows support (Q5); the optional `fastapi-injectable` integration.
- **Adoption gate before Phase 9.** Do not start Node until there are outside users: for example, issues or PRs from at least 3 people who are not maintainers, plus one team using it day to day. This is the spec's main protection against burnout.

### Phase 9 — Node runtime (0.2) · ~2–3 months

1. Research spike: TypeScript loading (tsx) and monorepo workspaces (Q7). Write an ADR.
2. Build the `devrun-runtime` npm package on `repl`. It reads launch spec v1 and implements `--describe` and transcript mode.
3. Launcher: add `package.json` detection and Node interpreter discovery.
4. Fastify adapter: `await app.ready()`, never `listen()`.
5. Express adapter: use an exported app or factory, and intercept `listen` as the fallback.
6. Sandbox: Prisma, then Knex, then TypeORM transactions.
7. Both adapters must pass the transcript conformance suite.

### Phase 10 — Go runtime (0.3) · ~3 months

1. The `devrun-go` module: `ds.Boot`, `ds.Register`, a reflection-based JSON→params call path, and `http` via `httptest`.
2. The launcher runs `go run -tags devrun .`.
3. Gin adapter. The engine is built but `Run()` is never called.
4. Sandbox through a swappable `*sql.Tx` provider.
5. Investigate generating the registration file instead of writing it by hand (Q8).
6. **ADR: native front door.** Decide on Go + GoReleaser (Homebrew, Scoop, Winget, npm) vs. keeping the Python launcher.

### Phase 11 — Adapter API 1.0

Freeze `api_version = (1, 0)` only after the Python, Node and Go adapters have all passed the conformance kit against the same contract.

---

## 5. Cross-cutting tracks (run through every phase)

| Track | Practice |
|---|---|
| Testing | Unit tests in every PR. `DEVRUN_ACC=1` integration tests in CI with services. At most 2–3 pexpect smoke tests. Every bug found in the field becomes a fixture or a test. |
| Compatibility | nox matrix: Python 3.10–3.14 × FastAPI {min, latest}. Re-check the IPython major version on every release. |
| Contract changes | Any change to the launch spec or adapter API needs an ADR and a version bump. Additive fields go in `ctx.extras`. |
| Security | Run the redaction tests on every PR. `SECURITY.md` must state a response time. Use no long-lived publish tokens, ever. |
| Docs | Each phase updates the docs pages for the features it adds. Docs are part of the definition of done, not a Phase 7 afterthought. |
| Releases | A dev release to TestPyPI at the end of each phase. Conventional Commits throughout. |

---

## 6. Open questions → where they get answered

| # | Question | Resolved in | How |
|---|---|---|---|
| Q1 | Final name and its availability | Phase 0.1 | **Answered:** `devrun`, [ADR-0001](adr/0001-project-name.md) |
| Q2 | Exact IPython 9 traitlets (`loop_runner` callable?, `banner1`, `extensions`) | Phase 1.3 | ADR-0002 |
| Q3 | Does `lifespan_context` initialise `Depends(scope="lifespan")`? | Phase 1.6 → fixture 8 in 5.1 | ADR-0002 + permanent fixture |
| Q3b | Does a `__missing__` lazy namespace work inside shell-defined functions? *(added by this roadmap)* | Phase 1.5 | ADR-0002 |
| Q4 | Redis isolation (DB index / key prefix) in v1.x? | Phase 8 | ADR, driven by user demand |
| Q5 | Windows: loop thread + Ctrl-C cancellation | Phase 1.8 (probe), Phase 8 (support) | CI Windows job |
| Q6 | Should `devrun run` default to sandbox? | Phase 6.13 | ADR |
| Q7 | TypeScript loading in the Node runtime | Phase 9.1 | ADR |
| Q8 | Can the Go registration file be generated? | Phase 10.5 | ADR |

---

## 7. Risk register

| Risk | Likelihood | Impact | Mitigation | Owner phase |
|---|---|---|---|---|
| One-loop REPL fails (IPython runner hook is "experimental") | Medium | Fatal | Phase 1 spike with a go/no-go gate; stdlib fallback console; ranked fallbacks | 1 |
| Lazy namespace doesn't resolve inside functions | Medium | Medium | Probe in 1.5; lazy proxies as an alternative | 1, 4 |
| FastAPI internals churn (`solve_dependencies` private scope keys) | High | Medium | Public-Python `dep()` as the main path; version guard; FastAPI min/latest CI | 5 |
| Sandbox leakage (code opening its own connections) | High | High in prod | `guard()` reports what it protected; production refuses when anything is unguarded; honest docs | 6 |
| Scope creep / solo-maintainer burnout | High | High | Strict v1 out-of-scope list; adoption gate before Node/Go; audit log and paste guard allowed to slip | 8 |
| Adoption (features alone don't attract users, as NodeSH shows) | Medium | High | Polish over breadth; recording-first README; targeted launch | 7 |
| Single-admin governance trap | Low (if done early) | High | 2 admins on GitHub and PyPI, plus Trusted Publishing, from Phase 0 | 0 |

---

## 8. Definition of done for 0.1.0

- [ ] Everything in the spec's "In v1 (0.1.0)" column is shipped, except the audit log and paste guard, which may slip.
- [ ] `devrun-fastapi` passes `devrun.testing` in CI on Python 3.10–3.14 × FastAPI {min, latest}.
- [ ] In production: read-only by default, refusal when an engine is unguarded, and the two-step write unlock. All are tested.
- [ ] No secrets in history, the banner or reprs. Tested.
- [ ] Docs cover quickstart, config, sandbox limits, production safety, and writing an adapter, and a second person has built an adapter from them.
- [ ] Published to PyPI through Trusted Publishing from a release-please PR, with 2 admins on the PyPI project.
