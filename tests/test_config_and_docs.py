"""Cross-cutting checks: env contract, secret hygiene and documentation."""

from __future__ import annotations

import re

import pytest

from conftest import (
    EXPECTED_SERVICES,
    INTERPOLATION_RE,
    interpolated_vars,
    required_vars,
)

COMPOSE_FILES = [
    "docker-compose.yml",
    "docker-compose.gpu.yml",
    "docker-compose.expose.yml",
]

# Variables the user must supply; .env.example ships them with an empty value.
SECRET_VARS = {"OPEN_TERMINAL_API_KEY", "JUPYTER_TOKEN"}


def read(root, name: str) -> str:
    return (root / name).read_text(encoding="utf-8")


@pytest.fixture(scope="session")
def all_compose_text(root) -> str:
    return "\n".join(read(root, name) for name in COMPOSE_FILES)


def test_every_compose_variable_is_documented_in_env_example(all_compose_text, env_example_keys):
    referenced = interpolated_vars(all_compose_text)
    missing = referenced - set(env_example_keys)
    assert not missing, f"undocumented variables: {sorted(missing)}"


def test_env_example_has_no_dead_entries(env_example_keys, all_compose_text):
    """A variable nobody reads is documentation rot, not configuration."""
    used = interpolated_vars(all_compose_text)
    unused = set(env_example_keys) - used
    assert not unused, f"unused .env.example keys: {sorted(unused)}"


def test_secrets_have_no_committed_values(env_example_keys):
    for name in SECRET_VARS:
        assert name in env_example_keys
        assert env_example_keys[name] == "", f"{name} must ship empty"


def test_required_vars_are_exactly_the_secrets(all_compose_text):
    """:? guards fail fast; they should cover the secrets and nothing else."""
    assert required_vars(all_compose_text) == SECRET_VARS


PLACEHOLDER_PATTERNS = (
    "change-this",
    "changeme",
    "your-api-key",
    r"sk-[A-Za-z0-9]{8,}",  # an OpenAI-style key would be a real leak
)


def test_no_placeholder_or_leaked_secrets_anywhere_in_the_stack(root):
    offenders = []
    for name in [*COMPOSE_FILES, ".env.example", "Dockerfile.terminal", "Dockerfile.jupyter", "README.md"]:
        text = read(root, name).lower()
        for pattern in PLACEHOLDER_PATTERNS:
            if re.search(pattern, text):
                offenders.append(f"{name}: {pattern}")
    assert not offenders


def test_gitignore_protects_the_secret_and_the_bulk_dirs(root):
    gitignore = read(root, ".gitignore")
    lines = [line.strip() for line in gitignore.splitlines()]
    assert ".env" in lines
    assert "!.env.example" in lines, "the template must stay committable"
    assert "workspace/" in lines
    assert "scientific-agent-skills/" in lines
    assert ".pytest_cache/" in lines


def test_env_example_is_tracked_but_a_filled_in_env_is_not(root):
    """`git check-ignore` is the ground truth for what would be committed."""
    import subprocess

    def ignored(name: str) -> bool:
        return (
            subprocess.run(
                ["git", "check-ignore", "--quiet", name],
                cwd=root,
                capture_output=True,
            ).returncode
            == 0
        )

    assert not ignored(".env.example")
    assert ignored(".env")


def test_readme_documents_every_service(readme_text):
    for service in sorted(EXPECTED_SERVICES):
        assert service in readme_text, f"README never mentions {service}"


def test_readme_documents_the_user_facing_urls(readme_text):
    for url in ("http://localhost:3000", "http://localhost:8888"):
        assert url in readme_text


def test_readme_documents_the_container_paths(readme_text):
    for path in (
        "/home/user/workspace",
        "/home/user/scientific-agent-skills",
        "/home/jovyan/work",
        "/home/jovyan/scientific-agent-skills",
    ):
        assert path in readme_text


def test_readme_documents_the_internal_urls(readme_text):
    for url in ("http://ollama:11434", "http://open-terminal:8000", "http://jupyter:8888"):
        assert url in readme_text


def test_readme_carries_the_system_prompt_block(readme_text):
    assert "Scientific Research Agent" in readme_text
    assert "SKILL.md" in readme_text
    assert "num_ctx" in readme_text
    assert "32768" in readme_text
    assert "nbconvert --to notebook --execute --inplace" in readme_text


def test_readme_documents_the_gpu_and_expose_overrides(readme_text):
    assert "docker-compose.gpu.yml" in readme_text
    assert "docker-compose.expose.yml" in readme_text
    assert "NVIDIA" in readme_text


def test_readme_documents_the_test_command(readme_text):
    assert "pytest" in readme_text


def test_readme_troubleshooting_covers_the_known_failure_modes(readme_text):
    section = readme_text.split("Troubleshooting", 1)
    assert len(section) == 2, "README lost its Troubleshooting section"
    body = section[1]
    for symptom in ("ModuleNotFoundError", "Function Calling", "num_ctx", "Permission denied"):
        assert symptom in body, f"troubleshooting no longer covers {symptom}"


def test_readme_explains_that_env_vars_only_seed_first_start(readme_text):
    """The single most common support question for this stack."""
    assert re.search(r"first\s+(start|run|boot)", readme_text, re.IGNORECASE)
    assert "Admin Panel" in readme_text


def test_readme_links_the_upstream_projects(readme_text):
    for owner_repo in (
        "open-webui/open-webui",
        "open-webui/open-terminal",
        "K-Dense-AI/scientific-agent-skills",
        "jupyter/docker-stacks",
        "ollama/ollama",
    ):
        assert owner_repo in readme_text


def test_every_compose_file_is_referenced_by_readme(readme_text):
    for name in COMPOSE_FILES:
        assert name in readme_text


def test_env_example_documents_the_model_choices(env_example_text):
    assert "qwen3" in env_example_text
    assert "num_ctx" in env_example_text.lower() or "NUM_CTX" in env_example_text


def test_no_compose_service_is_missing_from_the_readme_architecture_table(readme_text):
    table = readme_text.split("## Architecture", 1)[1].split("\n##", 1)[0]
    for service in sorted(EXPECTED_SERVICES):
        assert f"`{service}`" in table


def test_interpolation_syntax_is_consistent(all_compose_text):
    """Bare $VAR is a common typo; ${VAR} is what compose documents."""
    bare = [
        match.group(0)
        for match in re.finditer(r"(?<!\$)\$(?!\{)[A-Za-z_][A-Za-z0-9_]*", all_compose_text)
    ]
    assert not bare, f"use ${{VAR}} instead of {bare}"


def test_no_compose_variable_lacks_a_default_or_a_guard(all_compose_text):
    unguarded = []
    for match in INTERPOLATION_RE.finditer(all_compose_text):
        if match.group("op") is None:
            unguarded.append(match.group(0))
    assert not unguarded, f"variables without a default or :? guard: {sorted(unguarded)}"
