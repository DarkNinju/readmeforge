from readmeforge.detectors.dotnet import DotnetDetector
from readmeforge.detectors.php import PhpDetector
from readmeforge.detectors.ruby import RubyDetector


def detect(detector, path):
    assert detector.matches(path)
    return detector.detect(path)


# --- PHP -------------------------------------------------------------------------


def test_php_cli(fixture_path):
    r = detect(PhpDetector(), fixture_path("php_cli"))
    assert (r.name, r.license, r.author) == ("phptool", "MIT OR Apache-2.0", "Jane Doe")
    assert r.language_version == "PHP ^8.1"
    assert r.repository == "https://github.com/acme/phptool"
    assert [(d.name, d.dev) for d in r.dependencies] == [
        ("symfony/console", False),
        ("phpunit/phpunit", True),
    ]  # "php" and "ext-*" are requirements, not dependencies
    assert r.project_type == "cli"
    assert r.usage_commands == ["php bin/phptool"]
    assert r.test_commands == ["composer test"]
    assert {s.name: s.command for s in r.scripts}["test"] == "phpunit && phpcs"


def test_php_laravel(fixture_path):
    r = detect(PhpDetector(), fixture_path("php_laravel"))
    assert r.project_type == "web" and r.usage_commands == ["php artisan serve"]
    assert r.install_commands == ["composer install"]


def test_php_malformed(tmp_path):
    (tmp_path / "composer.json").write_text("{nope")
    assert detect(PhpDetector(), tmp_path).warnings


# --- Ruby ------------------------------------------------------------------------


def test_ruby_gem(fixture_path):
    r = detect(RubyDetector(), fixture_path("ruby_gem"))
    assert (r.name, r.license) == ("mygem", "MIT")
    assert r.version == "0.0.0"
    assert r.author == "Jane Doe, John Roe"
    assert r.description == "A tiny gem."
    assert r.language_version == "Ruby >= 3.1"
    assert r.repository == "https://github.com/jane/mygem"
    deps = {d.name: d.dev for d in r.dependencies}
    assert deps["thor"] is False and deps["rake"] is False and deps["zeitwerk"] is False
    assert deps["rspec"] is True and deps["pry"] is True
    assert deps["jruby-openssl"] is False  # a platforms block is not a dev group
    assert r.project_type == "cli" and [e.name for e in r.entry_points] == ["mygem"]
    assert r.usage_commands == ["bundle exec mygem --help"]
    assert r.test_commands == ["bundle exec rspec"]


def test_ruby_version_read_from_version_file(tmp_path):
    (tmp_path / "x.gemspec").write_text('Gem::Specification.new { |s| s.name = "x" }')
    (tmp_path / "lib" / "x").mkdir(parents=True)
    (tmp_path / "lib" / "x" / "version.rb").write_text('VERSION = "9.9.9"')
    assert detect(RubyDetector(), tmp_path).version == "9.9.9"


def test_ruby_rails(fixture_path):
    r = detect(RubyDetector(), fixture_path("ruby_rails"))
    assert r.project_type == "web" and r.usage_commands == ["bin/rails server"]
    assert r.language_version == "Ruby 3.3.0"


# --- .NET ------------------------------------------------------------------------


def test_dotnet_cli(fixture_path):
    r = detect(DotnetDetector(), fixture_path("dotnet_cli"))
    assert (r.name, r.version, r.license) == ("dotnetcli", "2.1.0", "MIT")
    assert r.author == "Jane Doe, John Roe"
    assert r.language == "C#" and r.language_version == ".NET net8.0"
    assert r.repository == "https://github.com/jane/dotnetcli"
    assert {(d.name, d.version, d.dev) for d in r.dependencies} == {
        ("Newtonsoft.Json", "13.0.3", False),
        ("xunit", "2.6.0", True),
    }
    assert r.install_commands == ["dotnet restore", "dotnet build"]
    assert r.usage_commands == ["dotnet run"]
    assert r.test_commands == ["dotnet test"]


def test_dotnet_solution_with_projects_in_subfolders(fixture_path):
    r = detect(DotnetDetector(), fixture_path("dotnet_sln"))
    assert r.name == "MyApp"
    assert r.manifest_files == ["MyApp/MyApp.csproj"]
    assert r.usage_commands == ["dotnet run --project MyApp"]
    assert r.test_commands == ["dotnet test"]  # a *Tests project exists


def test_fsharp_project(tmp_path):
    (tmp_path / "a.fsproj").write_text("<Project />")
    assert detect(DotnetDetector(), tmp_path).language == "F#"


def test_dotnet_malformed_and_doctype(tmp_path):
    (tmp_path / "a.csproj").write_text("<Project>")
    assert detect(DotnetDetector(), tmp_path).warnings
    (tmp_path / "a.csproj").write_text('<!DOCTYPE x [<!ENTITY a "b">]><Project/>')
    assert "DOCTYPE" in detect(DotnetDetector(), tmp_path).warnings[0]


def test_dotnet_not_matching_plain_folder(tmp_path):
    assert not DotnetDetector().matches(tmp_path)


# --- Dart / Flutter / Elixir ----------------------------------------------------------------


def test_dart_cli(fixture_path):
    from readmeforge.analyzer import analyze

    info = analyze(fixture_path("dart_cli"))
    assert (info.name, info.language, info.version) == ("dartool", "Dart", "1.2.0")
    assert info.description == "A small command-line tool."
    assert info.repository == "https://github.com/example/dartool"
    assert info.language_version == "Dart ^3.3.0" and info.project_type == "cli"
    assert [d.name for d in info.runtime_dependencies] == ["args", "path"]
    assert [d.name for d in info.dev_dependencies] == ["test", "lints"]
    assert info.runtime_dependencies[1].version == "^1.9.0"
    assert [e.name for e in info.entry_points] == ["dartool"]
    assert info.install_commands == ["dart pub get"] and info.test_commands == ["dart test"]


def test_flutter_app(fixture_path):
    from readmeforge.analyzer import analyze

    info = analyze(fixture_path("flutter_app"))
    assert info.project_type == "application" and info.version == "0.3.0+4"
    assert info.install_commands == ["flutter pub get"] and info.usage_commands == ["flutter run"]
    assert [d.name for d in info.dependencies] == ["http"]  # the SDK pseudo-packages are hidden
    assert info.language_version == "Dart >=3.0.0 <4.0.0"


def test_elixir_phoenix(fixture_path):
    from readmeforge.analyzer import analyze

    info = analyze(fixture_path("elixir_phoenix"))
    assert (info.name, info.language, info.version) == ("blog", "Elixir", "0.4.1")
    assert info.language_version == "Elixir ~> 1.15" and info.project_type == "web"
    assert [d.name for d in info.runtime_dependencies] == ["phoenix", "ecto_sql"]
    assert [d.name for d in info.dev_dependencies] == ["floki", "credo"]
    assert info.usage_commands == ["mix phx.server"] and info.install_commands == ["mix deps.get"]


def test_elixir_library(fixture_path):
    from readmeforge.analyzer import analyze

    info = analyze(fixture_path("elixir_lib"))
    assert info.project_type == "library" and info.description == "Tiny helpers."
    assert info.repository == "https://github.com/example/tiny"


def test_broken_dart_and_elixir_manifests_only_warn(tmp_path):
    from readmeforge.analyzer import analyze

    (tmp_path / "pubspec.yaml").write_bytes(b"\xff\xfe\x00bad")
    (tmp_path / "mix.exs").write_text("this is not elixir at all")
    info = analyze(tmp_path)
    assert info.warnings or info.name


# --- Swift / CMake ----------------------------------------------------------------------------


def test_swift_package(fixture_path):
    from readmeforge.analyzer import analyze

    info = analyze(fixture_path("swift_cli"))
    assert (info.name, info.language, info.project_type) == ("swiftool", "Swift", "cli")
    assert info.language_version == "Swift 5.9"
    assert [(d.name, d.version) for d in info.dependencies] == [
        ("swift-argument-parser", "1.3.0"),
        ("Other", "2.0.0"),
    ]
    assert info.install_commands == ["swift build"] and info.usage_commands == [
        "swift run swiftool"
    ]


def test_cmake_executable(fixture_path):
    from readmeforge.analyzer import analyze

    info = analyze(fixture_path("cmake_app"))
    assert (info.name, info.language, info.version) == ("fastgrep", "C++", "2.1.0")
    assert info.description == "A fast grep." and info.language_version == "C++20"
    assert info.repository == "https://github.com/example/fastgrep"
    assert [d.name for d in info.dependencies] == ["fmt"]  # Threads is part of the platform
    assert info.test_commands == ["ctest --test-dir build"] and info.project_type == "cli"
    assert info.usage_commands == ["./build/fastgrep"]


def test_cmake_c_library(fixture_path):
    from readmeforge.analyzer import analyze

    info = analyze(fixture_path("cmake_c_lib"))
    assert (info.language, info.project_type) == ("C", "library") and info.test_commands == []
