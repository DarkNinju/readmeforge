# readmeforge

![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)
![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)
[![CI](https://github.com/DarkNinju/readmeforge/actions/workflows/ci.yml/badge.svg)](https://github.com/DarkNinju/readmeforge/actions/workflows/ci.yml)

Point `readmeforge` at a project folder and get a clean, complete `README.md`.
It reads what your project already says about itself (`pyproject.toml`, `package.json`,
`Cargo.toml`, `go.mod`, `pom.xml`, your `LICENSE`, your Git remote...) and writes the
boring parts for you, in English, French, Spanish or German. **No network, no account, no API key.**

<!-- TODO: add a demo GIF here (e.g. recorded with VHS or asciinema), then uncomment:
![readmeforge demo](docs/demo.gif)
-->

## Features

- **Detects the project**: Python, Node.js / TypeScript, Rust, Go, Java (Maven, Gradle), PHP
  (Composer), Ruby (Bundler, gemspec), .NET (C#, F#), Dart / Flutter, Elixir, Swift
  and C / C++ (CMake), including mixed projects
  (the language with the most source files wins).
- **Monorepos**: reads npm / pnpm / yarn workspaces, Cargo workspaces, `go.work` and uv
  workspaces, and adds a Packages table (name, path, description).
- **Extracts the facts**: name, description, version, author, license, repository,
  dependencies, scripts and entry points.
- **Docker and environment variables**: reads your `Dockerfile`, Compose file and `.env.example`
  and writes the Docker and Configuration sections (variable table with the comments you
  already wrote). The real `.env` is never read, and secret-looking values are never copied.
- **CI status badges**: finds GitHub Actions workflows and `.gitlab-ci.yml` (also notices
  CircleCI, Travis, Azure Pipelines and Jenkins) and adds the badge when the repository is on
  GitHub or GitLab.
- **Reads your LICENSE file** and recognises MIT, Apache-2.0, GPL, LGPL, AGPL, BSD, ISC, MPL, Unlicense.
- **Draws the project tree**, skipping `node_modules`, `.git`, `venv`, `dist`... and honouring your
  `.gitignore` files (root and sub-folders).
- **Three templates** (`minimal`, `standard`, `detailed`) in **English, French, Spanish and German**, or bring
  [your own template](#your-own-template).
- **Keeps your README up to date** with `readmeforge update`, which refreshes the generated
  parts and never touches what you wrote yourself.
- **Optional AI help** (`--ai`): Claude writes a short description and the feature list when
  your project has none. Off by default; see [AI help](#ai-help---ai).
- **Safe by default**: asks before overwriting a README, has a `--dry-run` mode, and never
  prints credentials found in a Git remote URL.
- **Extensible**: one small class per ecosystem, see [CONTRIBUTING.md](CONTRIBUTING.md).

## Installation

Requires Python 3.10 or newer.

```bash
git clone https://github.com/DarkNinju/readmeforge.git
cd readmeforge
pipx install .        # or: pip install .
```

## Usage

```bash
# See what readmeforge detects, without writing anything
readmeforge analyze path/to/project

# Preview the README in the terminal
readmeforge generate path/to/project --dry-run

# Write path/to/project/README.md (asks before overwriting an existing one)
readmeforge generate path/to/project

# French README, detailed template, custom output file, no confirmation
readmeforge generate . --lang fr --template detailed -o docs/LISEZMOI.md --force
```

### `generate [PATH]`

| Option | Description |
| --- | --- |
| `-o, --output FILE` | File to write. Default: `<PATH>/README.md`. |
| `--force` | Overwrite without asking. |
| `--dry-run` | Print the result instead of writing a file. |
| `--lang en\|fr\|es\|de` | Language of the README. Default: `en`. |
| `--no-markers` | Do not add the invisible comments that `update` relies on. |
| `--template NAME_OR_FILE` | `minimal`, `standard` (default), `detailed`, or the path of your own template. |
| `--ai` | Let Claude write the description and the features. See [AI help](#ai-help---ai). |
| `--ai-model MODEL` | Claude model for `--ai` (or set `READMEFORGE_AI_MODEL`). Default: `claude-opus-5-5`. |
| `--show-prompt` | Print exactly what `--ai` would send, then stop. Sends nothing. |

### `update [PATH]`

Your project changes (new version, new dependency, new files...) and your README should follow,
without losing the paragraphs you wrote. `generate` wraps every section built from detected
facts (title and badges, description, installation, usage, tree, license...) in invisible
comments:

```markdown
<!-- readmeforge:start installation -->
## Installation
...
<!-- readmeforge:end installation -->
```

`update` rewrites **only** those blocks and leaves the rest of the file byte for byte as it is:
the Features and Contributing sections, any section you add, your own intro...

```bash
readmeforge update            # shows the diff, then asks before writing
readmeforge update --dry-run  # shows the diff only
readmeforge update -y         # no question (scripts, CI)
readmeforge update --check    # writes nothing, exit code 1 if out of date (CI)
```

| Option | Description |
| --- | --- |
| `-o, --output FILE` | README to update. Default: `<PATH>/README.md`. |
| `--add-missing` | Also insert generated sections your README does not have, after the section that precedes them. |
| `-y, --yes` | Apply without asking. |
| `--dry-run` | Show what would change, write nothing. |
| `--check` | Write nothing and exit with code 1 if the README is out of date. Handy in CI. |
| `--lang`, `--template` | Default to what the README was generated with (stored in its first marker). |

Good to know:

- **Take a section over**: delete the two marker lines around it. From then on `update` keeps
  your version (it shows up as `kept`).
- **Hand-written README** (no markers): `update` changes nothing by itself. A section you
  already have, under any recognised title (`Installation`, `## 📦 Install`, `Licence`...), is
  kept as is; `--add-missing` appends the ones you lack, with markers, so they stay in sync later.
- Windows line endings are preserved, and the file is written atomically.

### AI help (`--ai`)

By default readmeforge never leaves your machine. `--ai` is the only exception, and only when
you type it (`generate` and `update` both accept it):

```bash
pip install "readmeforge[ai]"   # installs the official Anthropic SDK
ant auth login                  # or: export ANTHROPIC_API_KEY=...
readmeforge generate . --ai
```

What it does: it asks Claude for a one-or-two sentence description (only if your manifest has
none) and a short feature list, then writes them with a `<!-- AI-written: please review -->`
comment. Read them before you publish.

**What is sent**: the project name, language, manifest description and keywords, command and
script names, dependency names, environment variable *names*, and the file tree. Credentials
that look like credentials are masked first. **Never sent**: the content of your files, the
value of any environment variable, your real `.env`. Run `readmeforge generate . --show-prompt`
to see the exact request without sending anything.

Good to know:

- Your own text always wins: a description from your manifest is never replaced, and a
  `## Features` section you wrote is never touched.
- If the call fails (no network, no credentials, a refusal), you get a warning and the normal
  offline README, never a half-written file.
- The AI sections are marked, so a plain `readmeforge update` keeps them as they are and
  `readmeforge update --ai` rewrites them. Delete the two marker comments to make a section
  yours for good.
- The answer is checked before use (valid JSON, size limits, no HTML comments that could break
  the markers). The `minimal` template only uses the description.

### `analyze [PATH]`

Shows what was detected. Add `--json` to get the result as JSON for your own scripts.

### What each template contains

| Section | minimal | standard | detailed |
| --- | :---: | :---: | :---: |
| Title, badges, description | ✔ | ✔ | ✔ |
| Table of contents | | | ✔ |
| Features | | ✔ | ✔ |
| Requirements | | | ✔ |
| Installation | ✔ | ✔ | ✔ |
| Usage | | ✔ | ✔ |
| Configuration (`.env.example`), Docker | | ✔ | ✔ |
| Scripts, tests, dependencies | | | ✔ |
| Project structure | | ✔ | ✔ |
| Contributing | | ✔ | ✔ |
| License | ✔ | ✔ | ✔ |

Whatever cannot be detected (features, usage examples...) is left as an
`<!-- TODO: ... -->` comment for you to fill in.

### Your own template

`--template` also accepts the path of a Jinja2 file. Your template can reuse the built-in
sections and gets the project as `p` (name, description, version, license, dependencies,
`install_commands`, `usage_commands`, `tree`...), the translated texts as `t`, and `badges`.
Run `readmeforge analyze --json` to see every field of `p`.

```jinja
{# my-template.md.j2 #}
# {{ p.name }} {{ p.version or "" }}

{{ p.description }}

{% include "sections/installation.md.j2" %}
{% include "sections/license.md.j2" %}
```

```bash
readmeforge generate . --template my-template.md.j2
```

Templates run in a sandbox, so one downloaded from the internet cannot run code on your machine.

> The badges are plain `img.shields.io` links: readmeforge itself never goes online,
> your browser fetches them when it displays the README.

## Project structure

```text
readmeforge/
├── src/readmeforge/
│   ├── cli.py            # Typer commands: generate, analyze
│   ├── analyzer.py       # runs the detectors, merges results into ProjectInfo
│   ├── renderer.py       # Jinja2 -> Markdown
│   ├── models.py         # ProjectInfo and friends (dataclasses)
│   ├── detectors/        # one module per ecosystem
│   └── templates/        # Jinja2 templates + en, fr, es, de strings
└── tests/                # pytest, with fake projects in tests/fixtures/
```

## Contributing

Contributions are welcome, especially new ecosystem detectors. Adding one is a single
small file plus a fixture: [CONTRIBUTING.md](CONTRIBUTING.md) walks you through it.
Ideas for the next versions live in [ROADMAP.md](ROADMAP.md).

## License

Distributed under the MIT license. See the [LICENSE](LICENSE) file.
