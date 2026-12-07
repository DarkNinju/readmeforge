# Contributing to readmeforge

Thanks for your interest! Bug reports, new detectors, translations and docs fixes are all welcome.

## Development setup

```bash
git clone https://github.com/DarkNinju/readmeforge.git
cd readmeforge
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
```

Before opening a pull request, run:

```bash
ruff check .
ruff format .
pytest
```

CI runs the same checks on Python 3.10 to 3.13.

## How it works

1. `analyzer.analyze(path)` asks every registered **detector** whether it recognises the folder
   (`Detector.matches`), then runs those that do (`Detector.detect`).
2. Each detector returns a `DetectionResult`. The analyzer merges them into one `ProjectInfo`
   (the ecosystem with the most source files comes first), adds the LICENSE file, the Git remote
   and the file tree.
3. `renderer.render(info, template, lang)` turns the `ProjectInfo` into Markdown.

## Adding a detector for a new ecosystem

Say we want to support PHP projects with a `composer.json`.

**1. Create `src/readmeforge/detectors/php.py`:**

```python
"""PHP projects: composer.json."""

from __future__ import annotations

from pathlib import Path

from readmeforge.detectors.base import Detector, register
from readmeforge.errors import ParseError
from readmeforge.fileutils import load_json
from readmeforge.models import Dependency, DetectionResult


@register
class PhpDetector(Detector):
    ecosystem = "php"  # unique machine name
    language = "PHP"  # shown in the README
    markers = ("composer.json",)  # files whose presence means "this is a PHP project"
    extensions = (".php",)  # used to pick the main language of mixed projects

    def detect(self, root: Path) -> DetectionResult:
        result = self.new_result()
        result.manifest_files.append("composer.json")
        try:
            data = load_json(root / "composer.json")
        except ParseError as exc:
            result.warnings.append(str(exc))  # never raise on a broken file
            return result

        result.name = data.get("name")
        result.description = data.get("description")
        result.license = data.get("license") if isinstance(data.get("license"), str) else None
        result.dependencies = [
            Dependency(name, version, dev=False)
            for name, version in data.get("require", {}).items()
            if name != "php"
        ]
        result.install_commands = ["composer install"]
        result.test_commands = ["composer test"] if "test" in data.get("scripts", {}) else []
        return result
```

Rules of thumb:

- **Fill only what you find.** Every `DetectionResult` field except `ecosystem` and `language` is optional.
- **Never raise on malformed input.** Catch `ParseError` and add a warning instead.
- **Never execute project code** (no `setup.py` execution, no shelling out). Detection reads files only.
- **Stay offline.**
- `language_version` is a display string, e.g. `"PHP >=8.1"`.
- `project_type` is one of `cli`, `library`, `web`, `application`.
- Commands (`install_commands`, `usage_commands`, `test_commands`) are plain shell lines, shown as-is in the README.

**2. Register it** by adding the module to the import line in
`src/readmeforge/detectors/__init__.py`:

```python
from readmeforge.detectors import go, java, node, php, python, rust  # noqa: F401
```

**3. Add a fixture**: a tiny fake project in `tests/fixtures/php_basic/` (a `composer.json`
and one source file is enough).

**4. Add tests** in `tests/test_detectors_php.py`, using the `fixture_path` fixture:

```python
from readmeforge.detectors.php import PhpDetector


def test_composer_project(fixture_path):
    detector = PhpDetector()
    root = fixture_path("php_basic")
    assert detector.matches(root)
    result = detector.detect(root)
    assert result.name == "acme/demo"
    assert result.install_commands == ["composer install"]
```

Also cover a malformed manifest (it must produce a warning, not an exception), and add the new
ecosystem name to `tests/test_registry.py`.

**5. Mention it** in the README feature list.

## Changing the README templates

Templates live in `src/readmeforge/templates/`: `minimal`, `standard` and `detailed` assemble
partials from `sections/`. All visible text is in `templates/i18n/en.toml` and `fr.toml`
(a test checks that both files have the same keys). To add a language, add a new `xx.toml`
and list it in `LANGUAGES` in `renderer.py`.

## Pull requests

- Keep them focused; one feature or fix per PR.
- Add or update tests.
- Describe what changed and why.
