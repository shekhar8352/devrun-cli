from pathlib import Path

pytest_plugins = ["pytester"]

CONFTEST = (Path(__file__).parent / "conftest.py").read_text()  # pytester chdirs, so resolve now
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
