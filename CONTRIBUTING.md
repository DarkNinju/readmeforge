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

The tests never touch the network. The `--ai` code (`src/readmeforge/ai.py`) is tested with a
stand-in for the model and a fake `anthropic` module, so the SDK is not needed to run them.

## How it works

1. `analyzer.analyze(path)` asks every registered **detector** whether it recognises the folder
   (`Detector.matches`), then runs those that do (`Detector.detect`).
2. Each detector returns a `DetectionResult`. The analyzer merges them into one `ProjectInfo`
   (the ecosystem with the most source files comes first), adds the LICENSE file, the Git remote
   and the file tree.
3. `renderer.render(info, template, lang)` turns the `ProjectInfo` into Markdown.

## Adding a detector for a new ecosystem

Say we want to support Deno projects, described by a `deno.json` file.

**1. Create `src/readmeforge/detectors/deno.py`:**

```python
"""Deno projects: deno.json."""

from __future__ import annotations

from pathlib import Path

from readmeforge.detectors.base import Detector, register
from readmeforge.errors import ParseError
from readmeforge.fileutils import load_json
from readmeforge.models import DetectionResult, Script


@register
class DenoDetector(Detector):
    ecosystem = "deno"  # unique machine name
    language = "TypeScript"  # shown in the README
    markers = ("deno.json",)  # files whose presence means "this is a Deno project"
    extensions = (".ts", ".tsx")  # used to pick the main language of mixed projects

    def detect(self, root: Path) -> DetectionResult:
        result = self.new_result()
        result.manifest_files.append("deno.json")
        try:
            data = load_json(root / "deno.json")
        except ParseError as exc:
            result.warnings.append(str(exc))  # never raise on a broken file
            return result

        result.name = data.get("name")
        result.version = data.get("version")
        tasks = data.get("tasks") if isinstance(data.get("tasks"), dict) else {}
        result.scripts = [Script(name, str(command)) for name, command in tasks.items()]
        result.install_commands = ["deno install"]
        result.usage_commands = [f"deno task {name}" for name in ("start", "dev") if name in tasks]
        result.test_commands = ["deno test"]
        return result
```

Rules of thumb:

- **Fill only what you find.** Every `DetectionResult` field except `ecosystem` and `language` is optional.
- **Never raise on malformed input.** Catch `ParseError` and add a warning instead.
- **Never execute project code** (no `setup.py` execution, no shelling out). Detection reads files only.
- **Stay offline.**
- If your ecosystem has no single marker file (like `*.csproj`), override `matches()`; see `detectors/dotnet.py`.
- `language_version` is a display string, e.g. `"Deno >=1.40"`.
- `project_type` is one of `cli`, `library`, `web`, `application`.
- Commands (`install_commands`, `usage_commands`, `test_commands`) are plain shell lines, shown as-is in the README.

**2. Register it** by adding the module to the import line in
`src/readmeforge/detectors/__init__.py`:

```python
from readmeforge.detectors import deno, dotnet, go, java, node, php, python, ruby, rust  # noqa: F401
```

**3. Add a fixture**: a tiny fake project in `tests/fixtures/deno_basic/` (a `deno.json`
and one source file is enough).

**4. Add tests** in `tests/test_detectors_deno.py`, using the `fixture_path` fixture:

```python
from readmeforge.detectors.deno import DenoDetector


def test_deno_project(fixture_path):
    detector = DenoDetector()
    root = fixture_path("deno_basic")
    assert detector.matches(root)
    result = detector.detect(root)
    assert result.name == "demo"
    assert result.usage_commands == ["deno task start"]
```

Also cover a malformed manifest (it must produce a warning, not an exception), and add the new
ecosystem name to `tests/test_registry.py`.

**5. Mention it** in the README feature list.

## Changing the README templates

Templates live in `src/readmeforge/templates/`: `minimal`, `standard` and `detailed` assemble
partials from `sections/`. All visible text is in `templates/i18n/en.toml` and `fr.toml`
(a test checks that both files have the same keys).

Sections built from detected facts carry the `readmeforge:start/end` markers used by
`readmeforge update` (see the top of each file in `sections/`). Sections people are expected to
write or edit by hand (features, contributing) must stay unmarked, and a section that only shows
a `TODO` placeholder must not be marked either (`{% set mark = ... %}`). To add a language, add a new `xx.toml`
and list it in `LANGUAGES` in `renderer.py`.

## Pull requests

- Keep them focused; one feature or fix per PR.
- Add or update tests.
- Describe what changed and why.
