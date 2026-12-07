"""Java projects: Maven (pom.xml) and Gradle (build.gradle[.kts])."""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from pathlib import Path

from readmeforge.detectors.base import Detector, register
from readmeforge.errors import ParseError
from readmeforge.fileutils import read_text
from readmeforge.models import Dependency, DetectionResult
from readmeforge.textutils import join_people, normalize_repo_url

_GRADLE_FILES = ("build.gradle", "build.gradle.kts")
_GRADLE_DEP = re.compile(
    r"\b(implementation|api|compileOnly|runtimeOnly|testImplementation|testRuntimeOnly)"
    r"\s*\(?\s*['\"]([^'\"]+)['\"]"
)


@register
class JavaDetector(Detector):
    ecosystem = "java"
    language = "Java"
    markers = ("pom.xml", *_GRADLE_FILES)
    extensions = (".java", ".kt")

    def detect(self, root: Path) -> DetectionResult:
        result = self.new_result()
        try:
            if (root / "pom.xml").is_file():
                result.manifest_files.append("pom.xml")
                self._maven(root, result)
            else:
                gradle = next(f for f in _GRADLE_FILES if (root / f).is_file())
                result.manifest_files.append(gradle)
                self._gradle(root, gradle, result)
        except ParseError as exc:
            result.warnings.append(str(exc))
        return result

    # --- Maven -------------------------------------------------------------------

    def _maven(self, root: Path, r: DetectionResult) -> None:
        text = read_text(root / "pom.xml")
        if "<!DOCTYPE" in text or "<!ENTITY" in text:
            raise ParseError("pom.xml uses a DOCTYPE/ENTITY declaration, skipped for safety")
        try:
            tree = ET.fromstring(text)
        except ET.ParseError as exc:
            raise ParseError(f"Invalid XML in pom.xml: {exc}") from exc
        for element in tree.iter():  # drop the XML namespace so paths stay simple
            element.tag = element.tag.rpartition("}")[2]

        def get(path: str) -> str | None:
            node = tree.find(path)
            return node.text.strip() if node is not None and node.text else None

        artifact = get("artifactId")
        r.name = artifact
        r.description = get("description")
        r.version = get("version") or get("parent/version")
        r.license = get("licenses/license/name")
        r.repository = normalize_repo_url(get("scm/url"))
        r.author = join_people([n.text or "" for n in tree.findall("developers/developer/name")])
        r.author = r.author or get("organization/name")

        java = get("properties/maven.compiler.release") or get("properties/java.version")
        java = java or get("properties/maven.compiler.source")
        if java and "${" not in java:
            r.language_version = f"Java {java}"

        for dep in tree.findall("dependencies/dependency"):
            group, name = dep.findtext("groupId"), dep.findtext("artifactId")
            if not (group and name):
                continue
            version = (dep.findtext("version") or "").strip()
            r.dependencies.append(
                Dependency(
                    f"{group.strip()}:{name.strip()}",
                    version if version and "${" not in version else None,
                    dev=(dep.findtext("scope") or "").strip() == "test",
                )
            )

        wrapper = "./mvnw" if (root / "mvnw").is_file() else "mvn"
        r.install_commands = [f"{wrapper} clean install"]
        r.test_commands = [f"{wrapper} test"]
        packaging = get("packaging") or "jar"
        if packaging == "jar" and artifact:
            jar = f"{artifact}-{r.version}.jar" if r.version else f"{artifact}*.jar"
            r.usage_commands = [f"java -jar target/{jar}"]
            r.project_type = "application"
        else:
            r.project_type = "web" if packaging == "war" else "library"

    # --- Gradle ------------------------------------------------------------------

    def _gradle(self, root: Path, filename: str, r: DetectionResult) -> None:
        text = read_text(root / filename)
        settings = next((root / f for f in ("settings.gradle", "settings.gradle.kts")
                         if (root / f).is_file()), None)  # fmt: skip
        if settings:
            match = re.search(r"rootProject\.name\s*=\s*['\"]([^'\"]+)['\"]", read_text(settings))
            r.name = match.group(1) if match else None
        if version := re.search(r"^version\s*=\s*['\"]([^'\"]+)['\"]", text, re.MULTILINE):
            r.version = version.group(1)
        java = re.search(r"JavaLanguageVersion\.of\((\d+)\)|JavaVersion\.VERSION_(\d+)", text)
        if java:
            r.language_version = f"Java {java.group(1) or java.group(2)}"

        for scope, coordinate in _GRADLE_DEP.findall(text):
            parts = coordinate.split(":")
            if len(parts) >= 2:
                version = parts[2] if len(parts) > 2 else None
                r.dependencies.append(
                    Dependency(":".join(parts[:2]), version, dev=scope.startswith("test"))
                )

        wrapper = "./gradlew" if (root / "gradlew").is_file() else "gradle"
        r.install_commands = [f"{wrapper} build"]
        r.test_commands = [f"{wrapper} test"]
        if re.search(
            r"""id\s*\(?\s*['"]application['"]|apply plugin:\s*['"]application['"]""", text
        ):
            r.project_type = "application"
            r.usage_commands = [f"{wrapper} run"]
        else:
            r.project_type = "library"
