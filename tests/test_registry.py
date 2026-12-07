import pytest

from readmeforge.detectors import Detector, register, registered_detectors


def test_all_builtin_detectors_registered():
    ecosystems = {d.ecosystem for d in registered_detectors()}
    assert ecosystems == {
        "python",
        "node",
        "rust",
        "go",
        "java",
        "php",
        "ruby",
        "dotnet",
        "dart",
        "elixir",
        "swift",
        "cpp",
    }


def test_duplicate_ecosystem_is_refused():
    class Again(Detector):
        ecosystem = "python"
        language = "Python"

        def detect(self, root):  # pragma: no cover
            return self.new_result()

    with pytest.raises(ValueError):
        register(Again)
