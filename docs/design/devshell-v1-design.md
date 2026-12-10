# Build the Python runtime first, then generalize

> Source design document for the project. The roadmap in [`../ROADMAP.md`](../ROADMAP.md) implements this.
> `devshell` is a working name (see Roadmap Phase 0, decision D1).

v1 should ship as a **Python package (working name `devshell`) with a Typer CLI, a JSON "launch spec" that hands off to a runtime running in the project's own interpreter, an IPython REPL driven by one persistent event-loop thread, and a FastAPI adapter that is published and loaded as a plugin exactly as a community adapter would be**. The launcher/runtime boundary matters more than the language the launcher is written in. The FastAPI runtime has to `import` the user's app, so it must run in the project venv whatever the front door is written in. A native Go or Rust front door can replace the Python one later without breaking adapters; Turborepo made the same kind of swap incrementally ([Vercel](https://vercel.com/blog/turborepo-migration-go-rust)). The space is open. FastAPI users have asked for a shell since 2020 ([FastAPI #1049](https://github.com/tiangolo/fastapi/issues/1049)). The only package, `fastapi-shell`, stopped after three beta releases in January 2023 ([PyPI](https://pypi.org/project/fastapi-shell/)). The one multi-framework attempt found, NodeSH, has a single star ([GitHub](https://github.com/eftech93/nodesh)). The hard parts are technical: run the app's lifespan without a server, keep every async resource on one event loop, resolve `Depends()` outside a request, and offer a Rails-style rollback sandbox, which no FastAPI or Go attempt has. In production I recommend a **loud warning, a red prompt, and a read-only sandbox by default, with writes unlocked by an explicit flag plus a typed confirmation**. That replaces the flat refusal you originally wanted. Flat refusal stays available as a config option and is the automatic fallback when read-only can't be enforced. Part-time, v1 is about **13–19 weeks** of work. Node follows in roughly 2–3 months and Go in roughly 3.

## Build the v1 stack in Python, because the runtime has to live in the venv anyway

The front door makes three decisions: which framework, which interpreter, and which adapter. It then hands off. The expensive part of startup is Python booting and importing the app, so a native front door's speed advantage disappears in practice. A Python front door also lowers the barrier for the first wave of adapter authors, who will be FastAPI users writing Python. The pattern of shipping a native binary later through PyPI wheels is proven: uv ships `py3-none` binary wheels for every major platform and is installable through `pip`, `pipx`, or a curl installer ([PyPI: uv](https://pypi.org/project/uv/0.12.0/)), and maturin's `bin` mode packages a Rust binary as a wheel script on PATH ([maturin](https://www.maturin.rs/bindings.html)). That path stays open without being needed for v1.

| Component | v1 choice | Why | Rejected alternatives |
|---|---|---|---|
| Front-door language | Python ≥3.10, Typer (Click underneath) + Rich | Same language as the runtime and the first adapters. The stdlib `importlib.metadata` selectable entry-points API exists from 3.10 ([docs](https://docs.python.org/3/library/importlib.metadata.html)) | Go/Cobra or Rust/clap now: no startup benefit when Python boots anyway, and a second toolchain for a solo maintainer. Revisit at the Go milestone |
| Launcher→runtime handoff | JSON launch spec file + `exec` of `<project-python> -m devshell.runtime --spec <path>` | Jupyter's `{connection_file}` pattern ([jupyter_client](https://jupyter-client.readthedocs.io/en/stable/kernels.html)). `exec` gives clean TTY and signal ownership | In-process import (breaks under `pipx`/`uv tool` isolated venvs). JSON-RPC control channel (unnecessary until editors drive it) |
| Interactive shell | IPython 9 via `start_ipython(user_ns=…, config=…)` with a custom `loop_runner` | Best completion, magics, history. The runner hook is documented ([IPython autoawait](https://ipython.readthedocs.io/en/stable/interactive/autoawait.html)) | `IPython.embed()` (its fake runner blocks `%autoawait`). ptpython (async embed API unverified). Jupyter kernel as core runtime (ZeroMQ, kernelspec install per venv) |
| Fallback shell | stdlib `code.InteractiveConsole` with `PyCF_ALLOW_TOP_LEVEL_AWAIT`, modelled on `python -m asyncio` | Zero dependencies. Same one-loop design as CPython's own asyncio REPL ([Python docs](https://docs.python.org/3/library/asyncio.html)) | None; this is the safety net when IPython is absent |
| Plugin discovery | Entry points, group `devshell.adapters` | The PyPA-recommended mechanism ([PyPA guide](https://packaging.python.org/guides/creating-and-discovering-plugins/)) | Name-prefix scanning, namespace packages (one bad plugin can break imports). pluggy (deferred, see below) |
| Lifespan boot | Direct `app.router.lifespan_context(app)` on an `AsyncExitStack` | No 5-second timeouts. Shutdown always attempted | `asgi-lifespan` `LifespanManager` (default 5 s timeouts, skips shutdown after errors ([README](https://github.com/florimondmanca/asgi-lifespan))) |
| DI resolution | Own `dep()` helper for generator deps, with a `solve_dependencies` fallback | Covers `get_db`/`get_redis`/`get_settings` without private APIs | `fastapi-injectable` as a hard dependency (pinned to FastAPI `<1.0`, hooks internals ([README](https://github.com/JasperSui/fastapi-injectable))). Offer it as an optional integration instead |
| Config | `[tool.devshell]` in `pyproject.toml`, plus `devshell.toml` | `tool.$NAME` is allowed only if you own `$NAME` on PyPI ([spec](https://packaging.python.org/en/latest/specifications/pyproject-toml/)) | YAML. Env-only configuration |
| Distribution | PyPI. `uv add --dev "devshell[fastapi]"` in the project, optional `uv tool install devshell` globally | Entry-point discovery only sees the venv where plugins are installed | Vendoring the runtime onto `PYTHONPATH` (community adapters still need installing) |
| Release | release-please + PyPI Trusted Publishing | Conventional commits → release PR → tag. OIDC tokens last 15 minutes ([release-please](https://github.com/googleapis/release-please), [PyPI](https://docs.pypi.org/trusted-publishers/)) | Manual twine uploads with long-lived tokens |
| Docs | MkDocs Material | Python-ecosystem norm, cheap to run | Sphinx (heavier for a small project) |

Two choices deserve a word of defence. **pluggy is deferred, not rejected.** It is pytest's battle-tested hook system, with `firstresult` and ordering semantics that fit "every adapter scores, highest wins" ([Bendersky](https://eli.thegreenplace.net/2026/plugins-case-study-pluggy/)). But a framework adapter is a stateful object that holds an exit stack across boot and teardown, and a class contract translates directly into a TypeScript interface and a Go interface, which stateless Python hooks do not. Add pluggy later for cross-cutting *integrations* (a Beanie or Celery helper that adds names to any adapter's namespace) once there is demand.

**The runtime must be installed in the project.** A globally installed front door lives in its own isolated venv and can't see the project's plugins, so it always spawns the project interpreter. If `devshell.runtime` isn't importable there, the front door prints the exact `uv add --dev` / `poetry add --group dev` command rather than guessing.

## A JSON launch spec separates the launcher from the runtimes

The architecture has three layers. The **launcher** (front door) does project discovery, config merging, interpreter selection, history paths, and environment classification, then writes a launch spec and `exec`s the runtime. The **runtime** (one per language) owns the TTY, the event loop, the REPL, the banner, the prompt, and the safety machinery. **Adapters** (one per framework, loaded by the runtime) know how to find, boot, introspect, sandbox, and tear down a specific framework's app. This copies the shape every precedent uses. LSP and DAP servers are separate processes that negotiate capabilities before work starts ([LSP](https://microsoft.github.io/language-server-protocol/overviews/lsp/overview/), [DAP](https://microsoft.github.io/debug-adapter-protocol/overview)). go-plugin bumps a protocol version so that stale plugins fail with "a human friendly error message" ([go-plugin](https://raw.githubusercontent.com/hashicorp/go-plugin/main/README.md)).

The launch spec is the real cross-language contract. Node and Go runtimes will read the same file:

```json
{
  "spec_version": 1,
  "project_root": "/home/me/src/orders-api",
  "language": "python",
  "interpreter": "/home/me/src/orders-api/.venv/bin/python",
  "framework": "fastapi",
  "adapter": "fastapi",
  "app": "app.main:app",
  "env": {"name": "development", "source": "APP_ENV", "is_production": false},
  "mode": {"sandbox": false, "read_only": false, "allow_writes": false},
  "history": {"enabled": true, "path": "~/.local/state/devshell/3f2a9c/history"},
  "audit_log": null,
  "startup_file": ".devshell_startup.py",
  "imports": {"include": [], "exclude": ["app.migrations"], "lazy": true},
  "adapter_settings": {"sql_echo": false}
}
```

Before handing over the TTY, the launcher runs `<python> -m devshell.runtime --describe`. This returns runtime version, supported `spec_version`s, installed adapters with their API versions, and their detection scores as JSON. The launcher then refuses a mismatch with a clear error, go-plugin style. The same call powers `devshell doctor` and `devshell adapters`.

**Interpreter discovery** copies ty's order, so it will feel familiar: `--python` or `[tool.devshell] python=`, then `VIRTUAL_ENV`, then a non-base Conda env, then `./.venv`, then `python3`/`python` on PATH with a warning ([ty docs](https://docs.astral.sh/ty/modules/)). Poetry and Pipenv keep envs outside the project ([VS Code](https://code.visualstudio.com/docs/python/environments)). For those, v1 adds an opt-in `--via uv|poetry|pdm` that wraps the runtime in `uv run`/`poetry run`. PEP 832 is still contested, with uv and Hatch opposed as of August 2026 ([discuss.python.org](https://discuss.python.org/t/pep-832-virtual-environment-discovery/106998/168)), so track it but don't depend on it.

**Framework detection** reads manifests first, because that is cheap and reliable. For Python that means `[project].dependencies`, optional-dependencies and `[dependency-groups]` ([spec](https://packaging.python.org/en/latest/specifications/pyproject-toml/)), plus `requirements*.txt` and lockfiles. Later the same step reads `package.json` deps for Node and `go.mod` `require` lines for Go. Each adapter's `detect()` then confirms and returns a score. Ties prompt the user once, and the answer is persisted to config. **Config precedence** is CLI flags, then `DEVSHELL_*` env vars, then `devshell.toml`, then `[tool.devshell]` / `package.json "devshell"`, then defaults.

## The adapter contract is five lifecycle hooks plus a version handshake

The contract has to work for a Python class today and a TypeScript or Go interface later. That means few hooks, explicit capabilities, and a context object that can gain fields without breaking anyone. Adapters declare `api_version = (major, minor)`. The runtime refuses a different major and warns when the adapter targets a newer minor. Through 0.x, minor bumps may break, and that is documented. Freeze to `1.0` only after the Node and Go adapters have validated the abstraction. New context fields go into `ctx.extras` or optional attributes, the same additive evolution pytest relies on for its plugin hooks ([pytest](https://docs.pytest.org/en/stable/how-to/writing_plugins.html)).

```python
# devshell/adapter.py  — the documented, versioned contract (API 0.1)
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Any, Protocol, ClassVar
from contextlib import AsyncExitStack

@dataclass
class Detection:
    score: int                 # 0-100; highest wins, ties prompt the user
    reason: str                # "fastapi in [project].dependencies; app/main.py:app"
    app_ref: str | None = None # "pkg.module:attr" or "pkg.module:factory()"

@dataclass
class Entry:
    value: Any
    group: str                 # "models" | "services" | "resources" | "settings" | "helpers"
    doc: str = ""

@dataclass
class ShellContext:
    spec: dict                 # parsed launch spec
    project_root: str
    stack: AsyncExitStack      # adapter registers cleanup here; runtime closes it
    run: Any                   # run(coro) -> result, on the shell loop, from sync code
    log: Any
    extras: dict = field(default_factory=dict)  # new fields land here: never breaks adapters

class Capabilities(Protocol):
    sandbox: bool              # can roll back all DB writes on exit
    read_only: bool            # can enforce read-only at the DB session level
    http_client: bool          # can call endpoints in-process
    sql_echo: bool

class Adapter(Protocol):
    name: ClassVar[str]                       # "fastapi"
    api_version: ClassVar[tuple[int, int]]    # (0, 1)
    language: ClassVar[str]                   # "python"

    def detect(self, project_root: str) -> Detection | None: ...
    def capabilities(self) -> Capabilities: ...
    async def boot(self, ctx: ShellContext) -> None: ...            # import app, enter lifespan; NO server
    def namespace(self, ctx: ShellContext) -> dict[str, Entry]: ... # what the user can call
    def environment(self, ctx: ShellContext) -> dict | None: ...    # app-level env hint (settings.environment)
    async def guard(self, ctx: ShellContext, mode: str) -> list[str]: ...  # "sandbox"|"read_only": apply, return guarded resources
    async def teardown(self, ctx: ShellContext) -> None: ...        # optional extra; ctx.stack is always closed
```

Registration is one entry point:

```toml
# devshell-fastapi/pyproject.toml
[project.entry-points."devshell.adapters"]
fastapi = "devshell_fastapi:FastAPIAdapter"
```

Five rules make the contract stable. **Boot must not bind a port.** The conformance kit checks this by asserting that no listening socket opens. **All async work runs on `ctx.run`'s loop.** **Every resource an adapter opens goes on `ctx.stack`**, which the runtime closes in a `finally` block and on `atexit`, on the same loop. **`guard()` returns the names of the resources it actually protected**, so the runtime can refuse production if an unguarded engine remains (see the safety section). **`namespace()` returns grouped entries**, not a flat dict. The runtime owns collision resolution (shell_plus's main power feature ([docs](https://django-extensions.readthedocs.io/en/latest/shell_plus.html))), aliases, include/exclude, lazy loading, and the startup banner. That keeps adapters small and the UX identical across frameworks.

Name collisions get a shell_plus-style default: last-in loses, `models.User` / `schemas.User` collisions are resolved with a module-prefix alias, and every resolution is printed in the banner. Lazy loading copies Laravel Tinker's auto-alias-on-first-use ([Laravel](https://laravel.com/docs/12.x/artisan)) through a namespace `__missing__` hook. This keeps startup fast on big codebases and avoids import side effects. An `--eager` flag restores eager imports.

## The FastAPI adapter rides on one persistent event loop

### App discovery copies fastapi-cli, then adds factories

The discovery order is: explicit `[tool.devshell] app = "pkg.main:app"` or `--app`. Then fastapi-cli's file order: `main.py`, `app.py`, `api.py`, `app/main.py`, `app/app.py`, `app/api.py`, checking the names `app`, then `api`, then the first `FastAPI` instance in the module. Module resolution also follows fastapi-cli: walk up through `__init__.py` parents and insert the top package's parent on `sys.path` ([fastapi-cli discover.py](https://raw.githubusercontent.com/fastapi/fastapi-cli/main/src/fastapi_cli/discover.py)). On top of that, the adapter accepts factory references (`pkg.main:create_app()`), which fastapi-cli does not. Detection scores 90 when an app object is confirmed and 50 when FastAPI is only a dependency.

### Lifespan boot enters `lifespan_context` directly

Starlette 1.0 removed `on_startup`/`on_shutdown`; lifespan is now the only path ([Simon Willison](https://simonwillison.net/2026/mar/22/starlette)). FastAPI keeps its own `_DefaultLifespan` copy so that deprecated `@app.on_event` handlers still run when no `lifespan=` is passed ([FastAPI routing.py](https://raw.githubusercontent.com/fastapi/fastapi/master/fastapi/routing.py)). Entering `app.router.lifespan_context(app)` therefore covers both styles, plus FastAPI's merged router lifespans. It also skips the ASGI `startup.complete` messaging, including the "server does not support state" error path ([Starlette routing.py](https://raw.githubusercontent.com/encode/starlette/master/starlette/routing.py)). Mounted sub-apps have their own lifespans that the main one does not run ([FastAPI docs](https://fastapi.tiangolo.com/advanced/lifespan/)), so the adapter walks `app.routes` for `Mount`s and enters theirs too, behind a `--boot-mounts` default of true.

```python
# devshell_fastapi/boot.py
async def boot(self, ctx):
    app = load_app(ctx.spec["app"])                       # module:attr or module:factory()
    state = await ctx.stack.enter_async_context(app.router.lifespan_context(app)) or {}
    for sub in mounted_apps(app):                         # Mount(...).app with its own router
        state |= await ctx.stack.enter_async_context(sub.router.lifespan_context(sub)) or {}
    self.app, self.state = app, state
    # in-process HTTP: inject lifespan state per request the way a server would
    self.asgi = StateInjector(app, state)                 # sets scope["state"] = dict(state)
```

The `StateInjector` wrapper is my own design. It reproduces what a server does by copying lifespan state into each request scope, so `request.state.db` works when the user calls `await client.get("/orders/1")` through `httpx.AsyncClient(transport=ASGITransport(app=self.asgi))`. That gives the Rails `app.get` experience with no server running ([Rails guides](https://guides.rubyonrails.org/command_line.html)).

One gap needs a test before release. FastAPI recently added `Depends(dep, scope="lifespan")`, which initializes at startup ([FastAPI docs](https://fastapi.tiangolo.com/advanced/lifespan/)). Whether entering `lifespan_context` alone triggers those dependencies, or whether they need the ASGI `Router.lifespan` path, is unverified. A fixture app in the conformance suite must answer it.

### One loop, owned by a thread, drives lifespan and every REPL cell

This is the design decision most likely to make or break the tool. SQLAlchemy says an `AsyncEngine` with the default pool must not be shared across event loops ([SQLAlchemy](https://docs.sqlalchemy.org/en/21/orm/extensions/asyncio.html)). The same holds for asyncpg and `redis.asyncio` pools. So the lifespan and every user `await` must run on the loop that created them. Using `asyncio.run()` for boot is fatal, because it closes its loop. IPython's terminal autoawait does not run the loop between cells; IPython calls that "an implementation detail" ([IPython](https://ipython.readthedocs.io/en/stable/interactive/autoawait.html)). Lifespan background tasks, such as Redis pub/sub listeners and schedulers, would freeze at every prompt.

The fix borrows CPython's own `python -m asyncio` architecture, where a loop runs forever and the console submits work to it with `call_soon_threadsafe` (stdlib `asyncio/__main__.py`, 3.13). It also uses IPython's documented custom-runner hook, "a sync function that runs a coroutine to completion" ([IPython](https://ipython.readthedocs.io/en/stable/interactive/autoawait.html)):

```python
# devshell/runtime/loop.py
import asyncio, threading, concurrent.futures

class ShellLoop:
    def __init__(self):
        self.loop = asyncio.new_event_loop()
        self.thread = threading.Thread(target=self.loop.run_forever, name="devshell-loop", daemon=True)
        self.thread.start()

    def run(self, coro, timeout=None):
        fut = asyncio.run_coroutine_threadsafe(coro, self.loop)
        try:
            return fut.result(timeout)
        except KeyboardInterrupt:              # Ctrl-C cancels the in-flight coroutine, keeps the loop
            fut.cancel()
            raise

    def close(self, stack):
        self.run(stack.aclose())               # teardown on the SAME loop
        self.loop.call_soon_threadsafe(self.loop.stop)
        self.thread.join(5)

# devshell/runtime/ipython.py
def start(ns, shell_loop, banner, ext="devshell.runtime.ipython_ext"):
    from traitlets.config import Config
    import IPython
    cfg = Config()
    cfg.InteractiveShell.loop_runner = shell_loop.run    # every top-level await lands on the shared loop
    cfg.InteractiveShell.autoawait = True
    cfg.TerminalInteractiveShell.banner1 = banner
    cfg.InteractiveShellApp.extensions = [ext]           # registers %sql, %echo, %models, %deps, %reload, %sandbox
    IPython.start_ipython(argv=[], user_ns=ns, config=cfg)
```

The background loop keeps running between prompts, so pools ping and background tasks run. Sync code can call `run(coro)`. The trade-offs are small and should be documented. `%timeit await …` raises a syntax error under autoawait ([IPython](https://ipython.readthedocs.io/en/stable/interactive/autoawait.html)), so ship an `%atimeit` magic. Code that touches thread-local state set during boot runs on a different thread from the REPL. The exact IPython 9 traitlet names (`banner1`, whether `loop_runner` accepts a callable or needs an import string, and `InteractiveShellApp.extensions`) were not verified in the research, so the first milestone starts with a spike to confirm them.

### Namespace: models, settings, resources, services, helpers

After boot, the adapter introspects the app rather than guessing paths. Models come from `DeclarativeBase` registries (`Base.registry.mappers`), `SQLModel` table subclasses, and Beanie/ODMantic `Document` subclasses. They register only once their modules are imported, so the adapter optionally walks `models` packages first. Settings are the first `pydantic_settings.BaseSettings` *instance* found in project modules. Resources come from the lifespan `state` dict, `app.state`, and module globals of type `AsyncEngine`/`Engine`/`sessionmaker`/`redis.asyncio.Redis`. Services are top-level callables from `services`/`crud`/`repositories` modules, the shell_plus `SUBCLASSES_IMPORT` idea applied to FastAPI layouts ([shell_plus](https://django-extensions.readthedocs.io/en/latest/shell_plus.html)). The banner prints the grouped result, the way Django 5.2's "N objects imported automatically" summary does ([Django](https://docs.djangoproject.com/en/5.2/howto/custom-shell)), with DSNs masked.

### `dep()` resolves dependencies without a request

FastAPI's `solve_dependencies` needs a `Request`, and current versions read generator-cleanup stacks from private scope keys (`fastapi_inner_astack`, `fastapi_function_astack`) ([dependencies/utils.py](https://raw.githubusercontent.com/fastapi/fastapi/master/fastapi/dependencies/utils.py)). That is too fragile to be the main path. The helper handles the common case with public Python only and falls back to the private path for nested `Depends`:

```python
async def dep(func, **overrides):
    func = app.dependency_overrides.get(func, func)          # honour overrides (sandbox uses this)
    if has_nested_depends(func):
        return await solve_via_fastapi(func, app, session_stack, state, **overrides)  # version-guarded
    if inspect.isasyncgenfunction(func):
        return await session_stack.enter_async_context(asynccontextmanager(func)(**overrides))
    if inspect.isgeneratorfunction(func):
        return session_stack.enter_context(contextmanager(func)(**overrides))
    res = func(**overrides)
    return await res if inspect.isawaitable(res) else res
```

So `db = await dep(get_db)` returns a live session whose cleanup runs at exit or on `%reset_deps`. `Annotated[Session, Depends(get_db)]` aliases are unwrapped with `typing.get_args`. Dependencies that need headers or OAuth tokens get a `as_user=`/`headers=` escape hatch that builds a synthetic request. The `solve_via_fastapi` path checks the FastAPI version and fails with a readable message on unknown internals, the same guard `fastapi-injectable` uses ([README](https://github.com/JasperSui/fastapi-injectable)).

### Sandbox mode joins the app's sessions into one rolled-back transaction

SQLAlchemy documents a "join a Session into an external transaction" recipe. Bind sessions to a connection with an open outer transaction and `join_transaction_mode="create_savepoint"`, and app code can `commit()` freely while everything rolls back at teardown ([SQLAlchemy](https://docs.sqlalchemy.org/en/20/orm/session_transaction.html)). The hard part is pointing *the app's* session factory at that connection, so the adapter does two things:

```python
async def guard(self, ctx, mode):
    guarded = []
    for name, engine in self.engines():                       # discovered AsyncEngine/Engine objects
        conn = await ctx.stack.enter_async_context(engine.connect())
        outer = await conn.begin()
        ctx.stack.push_async_callback(outer.rollback)         # rollback on exit, always
        if mode == "read_only" and conn.dialect.name == "postgresql":
            await conn.exec_driver_sql("SET TRANSACTION READ ONLY")
        Sandbox = async_sessionmaker(bind=conn, join_transaction_mode="create_savepoint",
                                     expire_on_commit=False)
        for get_db in self.session_deps(engine):              # 1) FastAPI DI path (incl. in-process HTTP)
            self.app.dependency_overrides[get_db] = sandbox_dep(Sandbox)
        for mod, attr in self.session_factories(engine):      # 2) direct imports of SessionLocal/async_session
            setattr(mod, attr, Sandbox)
        guarded.append(name)
    return guarded
```

Users must be told plainly what the sandbox does not cover. Everything shares one connection, so `asyncio.gather` over DB calls serializes or fails. Redis writes, queued jobs, emails and object storage are not rolled back. Code that calls `engine.connect()` itself escapes. MySQL DDL is not transactional. Long transactions hold locks, which is why Rails ships `config.disable_sandbox` to prevent the database "run[ning] out of memory" ([Rails](https://guides.rubyonrails.org/configuring.html)). v1 adds a default 30-minute sandbox timeout. Salsify found users confused when sandboxed changes vanished ([Salsify](https://www.salsify.com/blog/engineering/a-safer-rails-console)), so the prompt carries a `[sandbox]` tag and exit prints "N statements rolled back". v1 sandboxes SQLAlchemy and SQLModel (sync and async) only. Tortoise and Beanie adapters report `sandbox=False`.

### Reload restarts rather than reloads

`importlib.reload` leaves stale references in the namespace and in route closures, and re-declaring mapped classes clashes with the existing metadata. `%reload` therefore tears down the lifespan stack on the loop and `os.execv`s the runtime with the same spec, replaying the startup file and keeping history. That is the same choice `uvicorn --reload` makes. IPython's `%autoreload` stays available for service-only edits, with a warning about model modules. These reload limits come from background knowledge, not fetched sources, so they will be confirmed in testing.

## Production gets a red prompt and a read-only transaction, not a refusal

You asked for production to be refused. The evidence points the other way: **no mature console refuses production**. Rails 7.2 puts the app and environment in the prompt and colours production red ([railties changelog](https://gem.sh/gems/railties/v7.2.2.1/readme)). Rails adds `config.sandbox_by_default` with `--no-sandbox` as the opt-out ([Rails](https://guides.rubyonrails.org/configuring.html)). Salsify's safer_rails_console makes production sandboxed and `SET TRANSACTION READ ONLY` by default, with writes opt-in ([Salsify](https://www.salsify.com/blog/engineering/a-safer-rails-console)). Elixir documents `--remsh` into running production nodes as normal practice ([IEx](https://iex.hexdocs.pm/IEx.html)), and Laravel Vapor ships `vapor tinker` ([Laravel](https://laravel.com/blog/vapor-tinker-command)). A hard refusal also invites the worst workaround: `APP_ENV=development devshell` against a production DSN, which turns off every guard at once.

The trade-off is real. Aaron Saray's argument against production Tinker is that ad-hoc statements leave no history of "who did that?" and open "another avenue of code access" ([aaronsaray.com](https://aaronsaray.com/2021/do-not-use-tinker-in-production/)). Refusal makes accidental damage impossible. Warn-and-gate makes it require two deliberate acts. The design below keeps refusal wherever the tool cannot *enforce* safety, and makes it a one-line team policy:

| Layer | Behaviour in production |
|---|---|
| Classification | `[tool.devshell] env=` / `--env`, then `APP_ENV`, `ENV`, `ENVIRONMENT`, `FASTAPI_ENV`, `PYTHON_ENV`, then the adapter's `environment()` (e.g. `settings.environment`). Non-localhost or managed-cloud DB/Redis hosts only *raise a warning*; they never classify on their own |
| Prompt and banner | `orders-api(prod)>` in red, full-width warning banner, masked DSNs |
| Default mode | `read_only`: every discovered engine is wrapped in a sandbox transaction plus `SET TRANSACTION READ ONLY` (Postgres) |
| Unguardable resources | If `guard()` leaves any discovered engine unprotected (non-Postgres read-only, raw `engine.connect()` users) the shell **refuses** unless writes are explicitly allowed |
| Unlocking writes | `--allow-production-writes` **and** typing the app name at a confirmation prompt; the prompt changes to `orders-api(PROD-WRITE)>` |
| Policy override | `production = "refuse"` in config restores your original stance for teams that want it; `"read_only"` is the default; `"allow"` exists but is never default |
| History | Persistence off in production; elsewhere stored at `~/.local/state/devshell/<project-hash>/history` (0600), with lines matching secret patterns redacted |
| Audit log | Optional `audit_log = "path"`: timestamp, user, host, env, redacted input — answers the "who did that?" objection |
| Paste guard | Multi-line pastes in production require confirmation |
| Redis | Warning only in v1; no rollback is possible. A write-command-blocking client proxy is a v1.x candidate |

History is also a secrets leak in development. IEx keeps history off by default ([IEx](https://iex.hexdocs.pm/IEx.html)), and IPython's own SQLite history file (location and permissions unverified) needs redirecting into the tool's state directory. Banner and `repr` output wrap pydantic `SecretStr` values and DSN passwords. This matters more now that agents drive terminals; 2025–2026 incident write-ups describe agents wiping production databases ([O'Reilly Radar](https://www.oreilly.com/radar/when-an-agent-deletes-the-production-database/)). A non-TTY stdin in production should be refused unless `--allow-production-writes` is passed with `--non-interactive-confirm=<app-name>`.

## Version 0.1 ships one framework done well and defers the rest

| In v1 (0.1.0) | Explicitly out of v1 |
|---|---|
| `devshell` (shell), `devshell doctor`, `devshell adapters`, `devshell run script.py` (Rails `runner` equivalent) | Node and Go runtimes; Flask, Django, Litestar adapters (Django users already have shell_plus) |
| Interpreter discovery, config file, launch spec, `--describe` handshake | Native Go/Rust front door; Homebrew/npm binary distribution |
| IPython runtime with loop thread; stdlib fallback | Jupyter kernel mode (`devshell kernel install`), ptpython, bpython |
| FastAPI adapter: discovery incl. factories, lifespan + mounts, grouped namespace with lazy loading, collision aliases, include/exclude | Remote attach to a running process (`--remsh`-style); breakpoints/`pry` |
| `dep()`, `run()`, in-process `client`, `%sql`, `%echo` (SQL echo), `%models`, `%deps`, `%atimeit`, `%reload` (restart) | Reloading models in place; true Redis/queue rollback |
| Sandbox for SQLAlchemy/SQLModel (sync + async), production safety ladder, redacted history, optional audit log | Tortoise/Beanie sandbox (namespace only); MySQL read-only enforcement |
| Startup file (`.devshell_startup.py`), persistent per-project history | Editor integration, JSON-RPC control channel, AI-agent mode |
| `devshell.testing` conformance kit, adapter cookiecutter, docs incl. "Writing an adapter" and "Production safety" | pluggy integration hooks; adapter registry website |

## A conformance kit turns "official adapter" into a test result

Testing has three layers. **Unit tests** cover launcher logic and prompt behaviour in-process with prompt_toolkit's `create_pipe_input()` and `DummyOutput()`. They assert on return values and buffer state, not rendered bytes, which the docs say "can change any time" ([prompt_toolkit](https://python-prompt-toolkit.readthedocs.io/en/master/pages/advanced_topics/unit_testing.html)). **Integration tests** drive the runtime programmatically: boot the spec, evaluate cells through the loop runner, tear down. They run against real Postgres and Redis and are gated behind `DEVSHELL_ACC=1`, borrowing Terraform's `TF_ACC` convention, which exists to keep expensive tests from running by accident ([HashiCorp](https://developer.hashicorp.com/terraform/plugin/testing/acceptance-tests)). **Two or three pexpect smoke tests** spawn the real CLI in a pty. pty tests are flaky and Unix-only, so keep them few.

The conformance kit is a pytest plugin modelled on the Singer SDK's `get_tap_test_class`, which generates a standard test class from an implementation plus config and grows "as new errors are encountered by users" ([Meltano SDK](https://sdk.meltano.com/en/latest/testing.html)):

```python
# in a community adapter repo: tests/test_conformance.py
from devshell.testing import get_adapter_test_class
from devshell_litestar import LitestarAdapter

TestConformance = get_adapter_test_class(
    adapter_cls=LitestarAdapter,
    fixture_app="tests/fixtures/app_pg_redis",
    services={"postgres": True, "redis": True},
    expect={"models": ["User", "Order"], "resources": ["engine", "redis"]},
)
```

The generated suite checks the following. `detect()` scores the fixture and rejects a non-matching project. Boot binds no listening port. Lifespan state and resources are reachable. An `await` on a resource succeeds on the shell loop, and a background task advances between cells. The namespace contains the expected groups. Secrets are masked in the banner. Sandbox writes roll back, and `guard()` reports every engine. Production classification triggers read-only. Teardown closes every connection (Postgres `pg_stat_activity` returns to baseline) and exits the lifespan. A Go or Node adapter cannot be tested in pytest directly. Instead, the kit's assertions are written against the runtime's `--describe` output and a JSON transcript mode (`--script cells.json --emit-json`). The same suite then later drives any language's runtime, which makes it the cross-language conformance kit as well.

v1 fixture apps are: async SQLAlchemy + asyncpg; sync SQLAlchemy; SQLModel; Redis in lifespan; legacy `on_event`; the `create_app()` factory pattern; a mounted sub-app; and a `Depends(scope="lifespan")` app that answers the open boot question. CI runs nox sessions over Python 3.10–3.14 × FastAPI {minimum supported, latest}, with GitHub Actions `services:` for Postgres and Redis on Linux, and a lighter macOS/Windows job without pty tests.

## Open-source setup should avoid Jazzband's single-admin trap

**License: Apache-2.0** for core and official adapters. It adds an express patent grant from contributors that MIT lacks ([choosealicense](https://choosealicense.com/appendix/)), which matters once companies contribute adapters. The adapter template recommends Apache-2.0 or MIT and lets authors choose.

**Governance** should learn from Jazzband. It announced its sunset on 14 March 2026, citing open push access swamped by AI PRs ("only 1 in 10 AI-generated PRs meets project standards"), every permission change routing through one person, and infrastructure that couldn't support trusted publishing ([Jazzband](https://jazzband.co/news/2026/03/14/sunsetting-jazzband)). So: a GitHub org from day one with **at least two admins on the org and on PyPI**, even if the second is a trusted friend. Per-adapter CODEOWNERS. No blanket push access. A written AI-PR policy. Trusted Publishing on every repo. Official adapters (`devshell-fastapi`, later `devshell-express`, `devshell-fastify`, `devshell-gin`) live in the main repo as a monorepo. Community adapters live in their authors' repos under the `devshell-<framework>` naming convention. They are promoted into the org once they pass the conformance kit and have "happy users other than yourself", pytest-dev's bar ([pytest](https://docs.pytest.org/en/stable/how-to/writing_plugins.html)).

**Releases**: release-please over Conventional Commits, with a release PR per package, plus PyPI Trusted Publishing with attestations ([release-please](https://github.com/googleapis/release-please), [PyPI](https://docs.pypi.org/trusted-publishers/)). Core is SemVer at 0.x. The adapter API carries its own `(major, minor)`. Repo hygiene: CONTRIBUTING, Contributor Covenant, issue forms (bug / adapter request / new-adapter announcement), and a **SECURITY.md**, which is non-negotiable for a tool that connects to production databases.

**Naming** needs to be settled first, because `[tool.<name>]` is allowed only if you own the PyPI name ([spec](https://packaging.python.org/en/latest/specifications/pyproject-toml/)). `devshell` is a placeholder; availability on PyPI, npm, and GitHub was not checked and the name is generic. Avoid anything near `fastshell`, which is an unrelated FastAPI-style CLI framework on PyPI ([PyPI](https://pypi.org/project/fastshell/)). Also avoid FastAPI-specific names, because the tool is multi-framework. Reserve the name on PyPI and npm the same day, and register the Go module path under the GitHub org.

For launch, the research collected no evidence on what works. The plan is reasoned: a README that opens with a terminal recording (auto-imported models, `await` on a service, the red production prompt), a "shell_plus for FastAPI" pitch on r/FastAPI and Show HN, and a link back from FastAPI discussion #7621, the thread that never got an answer ([FastAPI #1049](https://github.com/tiangolo/fastapi/issues/1049)). NodeSH's single star despite a long feature list suggests polish and distribution matter more than breadth ([GitHub](https://github.com/eftech93/nodesh)).

## Four part-time months to 0.1, then Node and Go on the same spec

Durations assume roughly 8–10 focused hours a week.

| Milestone | Scope | Estimate | Exit criterion |
|---|---|---|---|
| M0 Foundations | Pick and reserve the name; org with 2 admins; monorepo; nox, CI services, release-please, Trusted Publishing to TestPyPI | 1–2 wks | Empty package publishes from CI |
| M1 Spike | Loop-thread + IPython `loop_runner` + full-stack-template-style app: boot lifespan, `await` an async session and Redis call, background task advances between prompts | 1–2 wks | Proves (or kills) the one-loop design; confirms traitlet names and the `scope="lifespan"` question |
| M2 Launcher | Typer CLI, interpreter discovery, config precedence, launch spec, `--describe`, `doctor`, history paths | 2–3 wks | `devshell` execs the runtime in the right venv on Linux/macOS |
| M3 Runtime | Adapter loading and version check, namespace merge, collisions, lazy loading, banner, magics, stdlib fallback, startup file, `run` command | 2–3 wks | Runtime works with a trivial test adapter |
| M4 FastAPI adapter | Discovery + factories, lifespan + mounts, introspection, `dep()`, in-process `client`, SQL echo, restart reload | 3–4 wks | All fixture apps boot and pass the integration tests |
| M5 Safety | Sandbox, env classification, read-only, refusal fallback, write unlock, redaction, audit log, paste guard | 2–3 wks | Safety conformance tests green on Postgres |
| M6 Kit, docs, launch | `devshell.testing`, adapter cookiecutter, MkDocs site, recording, 0.1.0 release | 2 wks | A second person writes a toy adapter using only the docs |

Total: **13–19 weeks**, about four months part-time. If time is short, M5's audit log and paste guard can slip to 0.1.x, but read-only-by-default cannot.

**Node (0.2, about 2–3 months).** The runtime is an npm package (`devshell-runtime`, a devDependency) built on Node's `repl` module. That module already underpins NestJS's REPL, which returns a `REPLServer`, supports top-level `await`, and persists history with `setupHistory` ([NestJS](https://docs.nestjs.com/recipes/repl)). Node has a single event loop, so the Python loop-thread problem does not exist there. Adapters are npm packages found through the project's `package.json`/`node_modules`. Booting without listening is the hard part, because Express apps commonly call `listen()` on import. The Fastify adapter uses `await app.ready()` without `listen()`. The Express adapter prefers an exported app or factory and falls back to intercepting `listen` during import. The sandbox targets Prisma, Knex, and TypeORM transactions in priority order. TypeScript loading (e.g. tsx) and monorepo workspaces need research that has not been done. NestJS is a later adapter that delegates to Nest's own `repl()` helpers rather than competing with them.

**Go (0.3, about 3 months).** Interpreters are a dead end for app-aware use. yaegi has no cgo and needs symbol extraction for compiled packages ([yaegi](https://github.com/traefik/yaegi)). gore runs `go run` on every input and is unmaintained ([gore](https://github.com/x-motemen/gore)). The agreed design is compile-in. The user adds a small registration file:

```go
//go:build devshell
package main

import ds "github.com/<org>/devshell-go"

func init() {
    ds.Boot(func(ctx context.Context) (*ds.App, error) {
        cfg := config.Load(); db := store.Open(cfg.DSN); rdb := cache.New(cfg.RedisURL)
        return &ds.App{Engine: router.New(db, rdb), Teardown: func() { db.Close(); rdb.Close() },
            DB: db}, nil                                  // DB enables sandbox via a Tx-wrapping provider
    })
    ds.Register("users.Create", users.NewService(db).Create)   // reflected: JSON args -> params
    ds.Register("orders.Get",   orders.Get)
}
```

`devshell` runs `go run -tags devshell .`. The runtime reads the same launch spec and offers a line-editing prompt where `users.Create {"email":"a@b.c"}` decodes JSON into the parameter types via `reflect`, calls the function, and pretty-prints the result or error. `ctx` is injected automatically. Gin engines are built but never `Run()`. `http users GET /v1/users/1` goes through `httptest`. Generic functions can't be registered uninstantiated. The sandbox works only when the app routes DB access through a provider the shell can swap for a `*sql.Tx`. An optional yaegi expression layer over registered symbols can come later. This is also the milestone where a native front door (Go with GoReleaser, which publishes to Homebrew, Scoop, Winget, and npm ([GoReleaser](https://goreleaser.com/))) should be reconsidered, since by then Go users won't want to install Python.

## Risks to watch and questions still open

The largest **technical risk** is the one-loop REPL. It rests on IPython's custom-runner hook and on behaviour IPython labels experimental. M1 is a deliberate spike, and the stdlib fallback console guarantees a working shell if IPython changes. The second risk is **FastAPI internals churn**. The `solve_dependencies` path relies on private scope keys that changed in 2025–26, and lifespan-scoped dependencies are new. Keep the private path behind a version guard and run CI against both FastAPI minimum and latest. The third is **sandbox leakage**. Any code path that opens its own connection escapes. The mitigation is honesty: `guard()` reports what it protected, and production refuses when anything is unguarded.

The **product risks** are adoption and scope. NodeSH shows that features alone don't attract users, and three languages is a lot for one part-time maintainer. Freezing Node and Go until FastAPI 0.1 has outside users is the main protection against burnout. The **governance risk** is the Jazzband pattern, addressed by two admins and Trusted Publishing from M0.

Open questions to resolve during the build: the final name and its availability; whether entering `lifespan_context` initializes `Depends(scope="lifespan")` resources; the exact IPython 9 config traitlets; whether to offer Redis isolation (separate DB index or key prefix) in v1.x; Windows support for the loop thread and Ctrl-C cancellation; whether `devshell run` should default to sandbox; how TypeScript projects load in the Node runtime; and whether the Go registration file can be generated rather than hand-written.

## Conclusion

The weight of the design is in the contract, not the CLI. The JSON launch spec, the `--describe` handshake, and a conformance kit that tests runtimes through transcripts rather than language-specific hooks are what will let Node and Go slot in later. They also let a future native front door replace the Python one without touching adapters. Building FastAPI first is the right stress test because it is the hardest dynamic case: async-only resources tied to one loop, no app registry, lifespan-bound state, and DI that assumes a request. An adapter contract that survives FastAPI will handle Express and Fastify easily.

The production stance has more effect on adoption than it might seem. Defaulting production to a read-only, rolled-back session, and refusing only when that guarantee can't be enforced, makes the tool something a team can approve rather than something individuals use quietly. Paired with the sandbox, which no FastAPI or Go tool offers today, it gives the project a better reason to exist than "IPython with auto-imports".
