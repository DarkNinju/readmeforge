from readmeforge.detectors.node import NodeDetector


def detect(path):
    detector = NodeDetector()
    assert detector.matches(path)
    return detector.detect(path)


def test_cli_package(fixture_path):
    r = detect(fixture_path("node_cli"))
    assert (r.name, r.version, r.license) == ("node-cli", "2.0.1", "ISC")
    assert r.author == "Jane Doe"
    assert r.repository == "https://github.com/jane/node-cli"
    assert r.language == "JavaScript"
    assert r.language_version == "Node.js >=18"
    assert r.project_type == "cli"
    assert [(e.name, e.target) for e in r.entry_points] == [("nodecli", "./bin/cli.js")]
    assert r.usage_commands == ["node ./bin/cli.js --help"]
    assert r.test_commands == ["npm test"]
    assert r.install_commands == ["npm install"]


def test_dependencies_split(fixture_path):
    r = detect(fixture_path("node_cli"))
    assert [(d.name, d.dev) for d in r.dependencies] == [("commander", False), ("jest", True)]
    assert [s.name for s in r.scripts] == ["test", "build"]


def test_typescript_pnpm_web_app(fixture_path):
    r = detect(fixture_path("node_ts_pnpm"))
    assert r.language == "TypeScript"
    assert r.license == "MIT"  # object form {"type": "MIT"}
    assert r.repository == "https://github.com/jane/web-app"  # "user/repo" shorthand
    assert r.install_commands == ["pnpm install"]
    assert r.usage_commands == ["pnpm run dev", "pnpm run build"]
    assert r.project_type == "web"
    assert r.test_commands == []  # npm's default "no test specified" is not a test


def test_malformed_json_gives_warning(fixture_path):
    r = detect(fixture_path("node_broken"))
    assert r.warnings and "package.json" in r.warnings[0]


def test_package_manager_field_wins(tmp_path):
    (tmp_path / "package.json").write_text('{"name": "x", "packageManager": "yarn@4.0.0"}')
    (tmp_path / "package-lock.json").write_text("{}")
    r = detect(tmp_path)
    assert r.install_commands == ["yarn install"]
