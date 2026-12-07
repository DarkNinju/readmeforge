from readmeforge.detectors.go import GoDetector
from readmeforge.detectors.java import JavaDetector
from readmeforge.detectors.rust import RustDetector


def detect(detector, path):
    assert detector.matches(path)
    return detector.detect(path)


# --- Rust ------------------------------------------------------------------------


def test_rust_cli(fixture_path):
    r = detect(RustDetector(), fixture_path("rust_cli"))
    assert (r.name, r.version, r.license) == ("rusty", "0.3.0", "MIT OR Apache-2.0")
    assert r.author == "Jane Doe"
    assert r.language_version == "Rust 1.74"
    assert r.project_type == "cli"
    assert [e.name for e in r.entry_points] == ["rusty"]
    assert r.install_commands == ["cargo install --path ."]
    assert r.usage_commands == ["cargo run --release"]
    assert r.test_commands == ["cargo test"]
    assert [(d.name, d.version, d.dev) for d in r.dependencies] == [
        ("clap", "4.5", False),
        ("serde", "1.0", False),
        ("tempfile", "3", True),
    ]


def test_rust_library(fixture_path):
    r = detect(RustDetector(), fixture_path("rust_lib"))
    assert r.project_type == "library"
    assert r.entry_points == []
    assert r.install_commands == ["cargo build --release"]


def test_rust_malformed(tmp_path):
    (tmp_path / "Cargo.toml").write_text("[package\n")
    r = detect(RustDetector(), tmp_path)
    assert r.warnings


# --- Go --------------------------------------------------------------------------


def test_go_module(fixture_path):
    r = detect(GoDetector(), fixture_path("go_cli"))
    assert r.name == "gotool"  # "/v2" suffix is skipped
    assert r.repository == "https://github.com/jane/gotool"
    assert r.language_version == "Go 1.22"
    assert {d.name for d in r.dependencies} == {"github.com/spf13/cobra", "github.com/fatih/color"}
    assert not any("isatty" in d.name for d in r.dependencies)  # indirect dependency
    assert [e.name for e in r.entry_points] == ["tool"]
    assert r.usage_commands == ["go run ./cmd/tool"]
    assert r.test_commands == ["go test ./..."]


def test_go_library_without_main(tmp_path):
    (tmp_path / "go.mod").write_text("module example.com/lib\n\ngo 1.21\n")
    r = detect(GoDetector(), tmp_path)
    assert r.project_type == "library"
    assert r.repository is None


# --- Java ------------------------------------------------------------------------


def test_maven(fixture_path):
    r = detect(JavaDetector(), fixture_path("java_maven"))
    assert (r.name, r.version, r.license) == ("javademo", "1.0.0", "Apache-2.0")
    assert r.author == "Jane Doe"
    assert r.language_version == "Java 17"
    assert r.repository == "https://github.com/jane/javademo"
    deps = {d.name: d for d in r.dependencies}
    assert deps["com.google.guava:guava"].version == "33.0.0-jre"
    junit = deps["org.junit.jupiter:junit-jupiter"]
    assert junit.dev and junit.version is None  # ${property} versions are not resolved
    assert r.install_commands == ["mvn clean install"]
    assert r.usage_commands == ["java -jar target/javademo-1.0.0.jar"]


def test_gradle(fixture_path):
    r = detect(JavaDetector(), fixture_path("java_gradle"))
    assert (r.name, r.version, r.language_version) == ("gradledemo", "0.5.0", "Java 21")
    assert {(d.name, d.dev) for d in r.dependencies} == {
        ("org.apache.commons:commons-lang3", False),
        ("org.junit.jupiter:junit-jupiter", True),
    }
    assert r.usage_commands == ["gradle run"]
    assert r.install_commands == ["gradle build"]


def test_maven_with_doctype_is_refused(tmp_path):
    (tmp_path / "pom.xml").write_text('<!DOCTYPE x [<!ENTITY a "b">]><project/>')
    r = detect(JavaDetector(), tmp_path)
    assert r.warnings and "DOCTYPE" in r.warnings[0]


def test_maven_malformed(tmp_path):
    (tmp_path / "pom.xml").write_text("<project>")
    assert detect(JavaDetector(), tmp_path).warnings
