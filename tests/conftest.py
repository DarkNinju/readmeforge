from pathlib import Path

import pytest

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def fixture_path():
    """Return the path of a fake project in tests/fixtures/."""

    def _get(name: str) -> Path:
        path = FIXTURES / name
        assert path.is_dir(), f"missing fixture {name}"
        return path

    return _get
