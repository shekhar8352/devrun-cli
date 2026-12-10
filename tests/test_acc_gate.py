from pathlib import Path

pytest_plugins = ["pytester"]

CONFTEST = (Path(__file__).resolve().parents[1] / "conftest.py").read_text()  # pytester chdirs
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


def test_gate_covers_package_tests(pytester, monkeypatch):
    """The gate must apply to tests under packages/, not only tests/."""
    monkeypatch.delenv("DEVRUN_ACC", raising=False)
    pytester.makeini("[pytest]\ntestpaths = tests packages\n")
    pytester.makeconftest(CONFTEST)
    pkg_tests = pytester.mkdir("packages") / "pkg" / "tests"
    pkg_tests.mkdir(parents=True)
    (pkg_tests / "test_pkg.py").write_text(SRC)
    pytester.runpytest().assert_outcomes(skipped=1)
