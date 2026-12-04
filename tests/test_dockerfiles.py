"""Tests for the two custom images and the shared package list."""

from __future__ import annotations

import re

import pytest

from conftest import parse_requirements

# The union of what idea.md asked for. Losing one of these silently reintroduces
# the ModuleNotFoundError the shared requirements file exists to prevent.
REQUIRED_PACKAGES = {
    "numpy",
    "pandas",
    "scipy",
    "scikit-learn",
    "statsmodels",
    "matplotlib",
    "seaborn",
    "biopython",
    "rdkit",
    "scanpy",
    "anndata",
    "nbformat",
    "nbconvert",
    "jupytext",
    "papermill",
}


def instructions(text: str) -> list[tuple[str, str]]:
    """Return (instruction, argument) pairs with line continuations joined."""
    joined = re.sub(r"\\\s*\n\s*", " ", text)
    pairs = []
    for line in joined.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        instruction, _, arguments = line.partition(" ")
        pairs.append((instruction.upper(), arguments.strip()))
    return pairs


def test_requirements_file_covers_every_package_from_the_design_doc(requirements_text):
    installed = parse_requirements(requirements_text)
    assert REQUIRED_PACKAGES <= installed, sorted(REQUIRED_PACKAGES - installed)


def test_requirements_file_has_no_obvious_duplicates(requirements_text):
    names = [
        line.split("#", 1)[0].strip().lower()
        for line in requirements_text.splitlines()
        if line.split("#", 1)[0].strip()
    ]
    assert len(names) == len(set(names))


@pytest.mark.parametrize(
    "dockerfile_text",
    ["terminal_dockerfile_text", "jupyter_dockerfile_text"],
)
def test_both_images_install_the_same_shared_requirements(request, dockerfile_text):
    text = request.getfixturevalue(dockerfile_text)
    assert "requirements-science.txt" in text, "image does not use the shared list"
    assert "pip install" in text


def test_terminal_image_builds_on_open_terminal(terminal_dockerfile_text):
    assert "${BASE_IMAGE}" in terminal_dockerfile_text
    assert "ARG BASE_IMAGE=ghcr.io/open-webui/open-terminal" in terminal_dockerfile_text


def test_jupyter_image_builds_on_scipy_notebook(jupyter_dockerfile_text):
    assert "${BASE_IMAGE}" in jupyter_dockerfile_text
    assert "ARG BASE_IMAGE=quay.io/jupyter/scipy-notebook" in jupyter_dockerfile_text


def test_both_dockerfiles_accept_a_pinnable_base_image(
    terminal_dockerfile_text, jupyter_dockerfile_text
):
    for text in (terminal_dockerfile_text, jupyter_dockerfile_text):
        pairs = instructions(text)
        assert ("ARG", "BASE_IMAGE=ghcr.io/open-webui/open-terminal:latest") in pairs or (
            "ARG",
            "BASE_IMAGE=quay.io/jupyter/scipy-notebook:latest",
        ) in pairs, "base image must be overridable with a default"
        assert any(args.startswith("${BASE_IMAGE}") for i, args in pairs if i == "FROM")


def test_terminal_installs_packages_as_root_then_drops_privileges(terminal_dockerfile_text):
    """The server interpreter only sees system site-packages, which needs root."""
    pairs = instructions(terminal_dockerfile_text)
    users = [args for instruction, args in pairs if instruction == "USER"]
    assert users and users[0] == "root", "packages must be installed into system site-packages"
    assert users[-1] == "user", "the container must not end up running as root"


def test_terminal_creates_the_workspace_mount_point(terminal_dockerfile_text):
    assert "/home/user/workspace" in terminal_dockerfile_text


def test_jupyter_keeps_the_notebook_user_able_to_write(jupyter_dockerfile_text):
    """docker-stacks needs fix-permissions after touching the conda env."""
    assert "fix-permissions" in jupyter_dockerfile_text
    assert "NB_USER" in jupyter_dockerfile_text


def test_jupyter_does_not_downgrade_to_root(jupyter_dockerfile_text):
    users = [args for instruction, args in instructions(jupyter_dockerfile_text) if instruction == "USER"]
    assert all("root" not in user for user in users)


def test_neither_dockerfile_hardcodes_a_secret(terminal_dockerfile_text, jupyter_dockerfile_text):
    for text in (terminal_dockerfile_text, jupyter_dockerfile_text):
        assert "change-this" not in text
        assert "API_KEY=" not in text


def test_neither_dockerfile_uses_latest_as_a_literal_tag(
    terminal_dockerfile_text, jupyter_dockerfile_text
):
    """`:latest` belongs in .env, so a rebuild is reproducible from the config."""
    for text in (terminal_dockerfile_text, jupyter_dockerfile_text):
        for instruction, args in instructions(text):
            if instruction == "FROM":
                assert not args.endswith(":latest"), args
