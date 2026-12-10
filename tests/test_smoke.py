from importlib.metadata import version


def test_core_version_matches_metadata():
    import devrun

    assert devrun.__version__ == version("devrun") == "0.0.0"


def test_adapter_package_imports_alongside_core():
    import devrun_fastapi

    assert devrun_fastapi.__version__ == version("devrun-fastapi") == "0.0.0"
