# Contributing to devrun

Thanks for your interest. devrun is a small, part-time project, so these rules keep review manageable.

## Getting started

```bash
uv sync
uv run pytest                                  # unit tests
docker compose up -d --wait
DEVRUN_ACC=1 uv run pytest -m acc              # acceptance tests (Postgres + Redis)
uvx nox                                        # everything CI runs
```

## Commit messages

Use [Conventional Commits](https://www.conventionalcommits.org/): `feat:`, `fix:`, `docs:`, `test:`, `build:`, `ci:`, `chore:`, `refactor:`. Releases and changelogs are generated from them.

## Pull requests

- One logical change per PR, with tests. New behaviour needs a test that failed before the change.
- Changes to the launch spec or the adapter API need an ADR in `docs/adr/`.

## AI-assisted contributions

AI tools are welcome, on these conditions:

- Say in the PR description that AI was used, and for what.
- You have run the tests yourself, and you can explain every line you submit.
- Maintainers may close low-effort or unreviewed AI-generated PRs without a detailed review.

## Adapters

Community adapters live in their own repositories, named `devrun-<framework>`, and register through the `devrun.adapters` entry-point group. An adapter can be proposed for the main repository once it passes the conformance kit and has users other than its author.

## Security

Never report vulnerabilities in public issues. See [SECURITY.md](SECURITY.md).
