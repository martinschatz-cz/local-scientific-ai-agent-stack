"""Shared fixtures for the static validation suite.

The tests never build images or contact Docker: they parse the compose file,
the Dockerfiles and the docs, so a broken stack fails in CI rather than on
somebody's laptop.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent

COMPOSE_FILE = ROOT / "docker-compose.yml"
GPU_OVERRIDE = ROOT / "docker-compose.gpu.yml"
EXPOSE_OVERRIDE = ROOT / "docker-compose.expose.yml"
ENV_EXAMPLE = ROOT / ".env.example"
TERMINAL_DOCKERFILE = ROOT / "Dockerfile.terminal"
JUPYTER_DOCKERFILE = ROOT / "Dockerfile.jupyter"
REQUIREMENTS = ROOT / "requirements-science.txt"
README = ROOT / "README.md"

EXPECTED_SERVICES = {"ollama", "open-webui", "open-terminal", "jupyter"}


def _load_yaml(path: Path) -> dict:
    with path.open(encoding="utf-8") as handle:
        return yaml.safe_load(handle)


@pytest.fixture(scope="session")
def root() -> Path:
    return ROOT


@pytest.fixture(scope="session")
def compose_file_text() -> str:
    return COMPOSE_FILE.read_text(encoding="utf-8")


@pytest.fixture(scope="session")
def compose() -> dict:
    return _load_yaml(COMPOSE_FILE)


@pytest.fixture(scope="session")
def services(compose: dict) -> dict:
    return compose["services"]


@pytest.fixture(scope="session")
def gpu_override() -> dict:
    return _load_yaml(GPU_OVERRIDE)


@pytest.fixture(scope="session")
def expose_override() -> dict:
    return _load_yaml(EXPOSE_OVERRIDE)


@pytest.fixture(scope="session")
def env_example_text() -> str:
    return ENV_EXAMPLE.read_text(encoding="utf-8")


@pytest.fixture(scope="session")
def env_example_keys(env_example_text: str) -> dict[str, str]:
    """KEY=value pairs from .env.example, comments and blanks dropped."""
    pairs: dict[str, str] = {}
    for line in env_example_text.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        pairs[key.strip()] = value.strip()
    return pairs


@pytest.fixture(scope="session")
def requirements_text() -> str:
    return REQUIREMENTS.read_text(encoding="utf-8")


@pytest.fixture(scope="session")
def terminal_dockerfile_text() -> str:
    return TERMINAL_DOCKERFILE.read_text(encoding="utf-8")


@pytest.fixture(scope="session")
def jupyter_dockerfile_text() -> str:
    return JUPYTER_DOCKERFILE.read_text(encoding="utf-8")


@pytest.fixture(scope="session")
def readme_text() -> str:
    return README.read_text(encoding="utf-8")


def env_mapping(service: dict) -> dict[str, str]:
    """Return a service's `environment` block as a flat dict.

    Compose allows both the mapping form and the ``KEY=VALUE`` list form; the
    stack uses the mapping form, but accept both so a future rewrite does not
    silently disable the assertions.
    """
    env = service.get("environment") or {}
    if isinstance(env, dict):
        return {str(k): "" if v is None else str(v) for k, v in env.items()}
    flat: dict[str, str] = {}
    for entry in env:
        key, _, value = str(entry).partition("=")
        flat[key] = value
    return flat


def split_short_syntax(entry: str) -> list[str]:
    """Split ``a:b:c`` on colons that are not inside ``${...}``.

    Needed because a default such as ``${WORKSPACE_DIR:-./workspace}`` contains
    a colon that is part of the variable syntax, not a field separator.
    """
    placeholders: list[str] = []

    def hide(match: re.Match[str]) -> str:
        placeholders.append(match.group(0))
        return f"\x00{len(placeholders) - 1}\x00"

    masked = re.sub(r"\$\{[^}]*\}", hide, entry)
    parts = [
        re.sub(r"\x00(\d+)\x00", lambda m: placeholders[int(m.group(1))], part)
        for part in masked.split(":")
    ]
    return parts


def volume_targets(service: dict) -> list[tuple[str, str, bool]]:
    """Return (source, container path, read-only) triples for a service."""
    out: list[tuple[str, str, bool]] = []
    for entry in service.get("volumes") or []:
        if isinstance(entry, str):
            parts = split_short_syntax(entry)
            source, target = parts[0], parts[1]
            read_only = len(parts) > 2 and parts[2].strip() == "ro"
        else:
            source = entry.get("source", "")
            target = entry.get("target", "")
            read_only = bool(entry.get("read_only", False))
        out.append((source, target, read_only))
    return out


def published_ports(service: dict) -> list[str]:
    """Return every published mapping as one ``host_ip:host:container`` string."""
    ports = []
    for entry in service.get("ports") or []:
        if isinstance(entry, str):
            mapping = entry
        else:
            mapping = ":".join(
                str(entry.get(key, ""))
                for key in ("host_ip", "published", "target")
                if entry.get(key) is not None
            )
        ports.append(mapping.strip('"'))
    return ports


INTERPOLATION_RE = re.compile(
    r"\$\{(?P<name>[A-Za-z_][A-Za-z0-9_]*)(?P<op>:-|:\?|\?\?|-)?[^}]*\}"
)


def interpolated_vars(*texts: str) -> set[str]:
    """Every ``${VAR}`` name referenced in the given texts."""
    names: set[str] = set()
    for text in texts:
        names.update(match.group("name") for match in INTERPOLATION_RE.finditer(text))
    return names


def required_vars(*texts: str) -> set[str]:
    """``${VAR:?...}`` names, i.e. the ones compose must refuse to render without."""
    return {
        match.group("name")
        for text in texts
        for match in INTERPOLATION_RE.finditer(text)
        if match.group("op") == ":?"
    }


def parse_requirements(text: str) -> set[str]:
    """Normalised PyPI distribution names from a requirements file."""
    names = set()
    for line in text.splitlines():
        line = line.split("#", 1)[0].strip()
        if not line or line.startswith(("-r", "--", "git+")):
            continue
        name = re.split(r"[<>=!~;\[ ]", line, maxsplit=1)[0].strip()
        if name:
            names.add(name.lower().replace("_", "-"))
    return names
