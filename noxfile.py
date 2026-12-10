"""Developer and CI task runner. Every session shells out to `uv run`.

Run `uvx nox -l` to list sessions, `uvx nox` to run them all.
"""

import nox

nox.options.default_venv_backend = "none"

PYTHONS = ["3.10", "3.11", "3.12", "3.13", "3.14"]
nox.options.sessions = ["lint", "typecheck", *[f"tests-{p}" for p in PYTHONS], "acc", "docs"]

FASTAPI_MIN = "0.115.0"  # provisional; revisit in roadmap Phase 5
ADAPTER_TESTS = "packages/devrun-fastapi"


def uv_run(session: nox.Session, *args: str, python: str | None = None, **kwargs) -> None:
    """Run a command with `uv run` in a per-session environment under .nox/."""
    env = {"UV_PROJECT_ENVIRONMENT": f".nox/{session.name}", **kwargs.pop("env", {})}
    cmd = ["uv", "run"]
    if python:
        cmd += ["--python", python]
    session.run(*cmd, *args, env=env, external=True, **kwargs)


@nox.session
def lint(session: nox.Session) -> None:
    uv_run(session, "ruff", "check", ".")
    uv_run(session, "ruff", "format", "--check", ".")


@nox.session
def typecheck(session: nox.Session) -> None:
    uv_run(session, "pyright")


def _make_tests_session(python: str) -> None:
    # One named session per interpreter (tests-3.10 ...). nox drops `python=`
    # parametrization when venv_backend is "none", so we generate them instead.
    @nox.session(name=f"tests-{python}", tags=["tests"])
    def _tests(session: nox.Session) -> None:
        uv_run(session, "pytest", "-m", "not acc", *session.posargs, python=python)


for _py in PYTHONS:
    _make_tests_session(_py)


@nox.session(name="fastapi-min")
def fastapi_min(session: nox.Session) -> None:
    uv_run(
        session,
        "--with",
        f"fastapi=={FASTAPI_MIN}",
        "pytest",
        ADAPTER_TESTS,
        "-m",
        "not acc",
        success_codes=[0, 5],  # 5 = no tests collected (adapter has none yet)
    )


@nox.session(name="fastapi-latest")
def fastapi_latest(session: nox.Session) -> None:
    uv_run(
        session,
        "--with",
        "fastapi",
        "pytest",
        ADAPTER_TESTS,
        "-m",
        "not acc",
        success_codes=[0, 5],
    )


@nox.session
def acc(session: nox.Session) -> None:
    """Acceptance tests. Needs `docker compose up -d --wait` first."""
    uv_run(session, "pytest", "-m", "acc", *session.posargs, env={"DEVRUN_ACC": "1"})


@nox.session
def docs(session: nox.Session) -> None:
    uv_run(session, "--group", "docs", "mkdocs", "build", "--strict")
