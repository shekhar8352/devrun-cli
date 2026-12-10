# ADR-0001: Project name

- **Status:** Accepted (2026-12-10)
- **Date:** 2026-12-10
- **Resolves:** Roadmap Q1 (Phase 0.1)

## Context

The name is used for the PyPI package, the `[tool.<name>]` table in `pyproject.toml`, the env var prefix (`<NAME>_*`), the npm runtime package (Phase 9), and the GitHub org and Go module path (Phase 10). Per the pyproject spec, `[tool.<name>]` is allowed only if we own `<name>` on PyPI. The name must not be FastAPI-specific, and it must not be close to `fastshell`.

`devshell` was the working name. The checks below were run on 2026-12-10:
- PyPI JSON API: 404 means the name is free.
- npm registry: 404 means free.
- GitHub `/users/<name>`: 404 means the user/org namespace is free.

## Availability snapshot (2026-12-10)

A free result is not a reservation. A name is ours only once it has been uploaded or created.

| Name | PyPI | npm | GitHub org | Notes |
|---|---|---|---|---|
| devshell | **taken** ("Shell-like tool to make it easier to develop python code", v0.0.7) | **taken** | taken | Ruled out |
| devrun | free | **taken** (active npm script runner, updated Feb 2026) | taken (org, 9 repos) | Ruled out: npm clash, and an npm *script runner* would confuse users |
| **stackrepl** | free | free | **free** | "A REPL into your stack". Framework- and language-neutral |
| **bootrepl** | free | free | **free** | Says what's distinctive (boots the app without a server), but "Boot" suggests Spring Boot |
| **replkit** | free | free | **free** | Sounds like a library for *building* REPLs, which is misleading |
| **pokeshell** | free | free | **free** | Playful; less self-explanatory |
| appshell | free | free | taken (empty org, 2016) | "App shell" is a common PWA term, so searches would be noisy |
| apprepl / stackshell / bootshell / appsh / hotshell / stacksh / appdive | free | free | taken (empty, dormant) | Would need a suffixed org such as `<name>-dev` |
| shellkit, devconsole, wireshell, tinkr | taken on PyPI | — | — | Ruled out |

## Decision

**`devrun`**, chosen by the maintainer.

The project is currently solo and isn't being marketed, so name clashes outside PyPI matter less than having a short name now:
- PyPI `devrun` and `devrun-fastapi`: free (2026-12-10). Not reserved until first published.
- npm `devrun` is taken by an unrelated script runner. The Node runtime (Phase 9) will use `devrun-runtime` or `@devrun/runtime`; both were free on 2026-12-10.
- The GitHub `devrun` org is taken. No org is needed for now; the repo lives under the maintainer's account if and when it is pushed.

`stackrepl` (the earlier recommendation) stays the fallback if `devrun` is lost on PyPI before we publish, or if the project goes public and the npm clash becomes a problem.

## Consequences

- Package names: `<name>` (core) and `<name>-fastapi` (adapter). Python import names: `<name>` and `<name>_fastapi`.
- Entry-point group `<name>.adapters`. Env prefix `<NAME>_`. Acceptance-test gate `<NAME>_ACC=1`. Config files `<name>.toml` and `[tool.<name>]`. Startup file `.<name>_startup.py`. State dir `~/.local/state/<name>/`.
- The design doc keeps saying `devshell` as historical text. All new code and docs use the chosen name.
- PyPI reservation, npm and a GitHub org are deferred until the maintainer decides to publish (Roadmap 0.2, 0.3, 0.9).
