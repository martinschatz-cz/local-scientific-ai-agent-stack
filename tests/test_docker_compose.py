"""Structural tests for docker-compose.yml and its override files."""

from __future__ import annotations

import json

import pytest
import yaml

from conftest import (
    EXPECTED_SERVICES,
    env_mapping,
    published_ports,
    volume_targets,
)

# Container paths the agent's system prompt tells it to use. Changing one of
# these without updating the model profile silently breaks every skill run.
TERMINAL_WORKSPACE = "/home/user/workspace"
TERMINAL_SKILLS = "/home/user/scientific-agent-skills"
JUPYTER_WORKSPACE = "/home/jovyan/work"
JUPYTER_SKILLS = "/home/jovyan/scientific-agent-skills"


def test_compose_has_exactly_the_documented_services(services):
    assert set(services) == EXPECTED_SERVICES


def test_compose_project_name_is_set(compose):
    assert compose.get("name")


def test_compose_has_no_duplicate_keys(compose_file_text):
    """PyYAML silently keeps the last of duplicate keys; catch that here."""
    duplicates: list[str] = []

    class StrictLoader(yaml.SafeLoader):
        pass

    def no_duplicates(loader, node, deep=False):
        mapping = {}
        for key_node, value_node in node.value:
            key = loader.construct_object(key_node, deep=deep)
            if key in mapping:
                duplicates.append(str(key))
            mapping[key] = loader.construct_object(value_node, deep=deep)
        return mapping

    StrictLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, no_duplicates)
    assert yaml.load(compose_file_text, Loader=StrictLoader) is not None
    assert not duplicates, f"duplicate YAML keys: {sorted(set(duplicates))}"


def test_named_network_exists_and_every_service_joins_it(compose, services):
    assert "scientific" in compose["networks"]
    for name, service in services.items():
        assert "scientific" in service.get("networks", []), name


def test_named_volumes_declared_for_stateful_services(compose, services):
    declared = set(compose.get("volumes") or {})
    assert {"ollama_data", "open_webui_data"} <= declared
    for service_name, volume in (
        ("ollama", "ollama_data"),
        ("open-webui", "open_webui_data"),
    ):
        sources = [source for source, _, _ in volume_targets(services[service_name])]
        assert volume in sources


@pytest.mark.parametrize("service_name", sorted(EXPECTED_SERVICES))
def test_every_service_is_resilient_and_has_a_healthcheck(services, service_name):
    service = services[service_name]
    assert service.get("restart") == "unless-stopped"
    healthcheck = service.get("healthcheck")
    assert healthcheck, f"{service_name} has no healthcheck"
    assert healthcheck.get("test"), f"{service_name} healthcheck has no test"


def test_open_webui_waits_for_all_backends_to_be_healthy(services):
    depends = services["open-webui"]["depends_on"]
    assert set(depends) == {"ollama", "open-terminal", "jupyter"}
    for name, condition in depends.items():
        assert condition == {"condition": "service_healthy"}, name


def test_ollama_is_not_published_by_default(services):
    assert not published_ports(services["ollama"])


def test_open_terminal_is_not_published_by_default(services):
    assert not published_ports(services["open-terminal"])


def test_user_facing_ports_are_configurable(services):
    webui = published_ports(services["open-webui"])
    jupyter = published_ports(services["jupyter"])
    assert any("${OPEN_WEBUI_PORT" in p for p in webui)
    assert any("${JUPYTER_PORT" in p for p in jupyter)
    assert any(p.endswith(":8080") for p in webui)
    assert any(p.endswith(":8888") for p in jupyter)


def test_workspace_is_shared_between_terminal_and_jupyter(services):
    terminal_sources = {
        source: target for source, target, _ in volume_targets(services["open-terminal"])
    }
    jupyter_sources = {
        source: target for source, target, _ in volume_targets(services["jupyter"])
    }
    assert TERMINAL_WORKSPACE in terminal_sources.values()
    assert JUPYTER_WORKSPACE in jupyter_sources.values()

    workspace_source = next(
        source for source, target in terminal_sources.items() if target == TERMINAL_WORKSPACE
    )
    assert jupyter_sources.get(workspace_source) == JUPYTER_WORKSPACE, (
        "the agent's workspace and JupyterLab's /home/jovyan/work must be one directory"
    )


def test_skills_are_mounted_read_only_into_both_containers(services):
    for service_name, expected_target in (
        ("open-terminal", TERMINAL_SKILLS),
        ("jupyter", JUPYTER_SKILLS),
    ):
        targets = {
            target: read_only
            for _, target, read_only in volume_targets(services[service_name])
        }
        assert expected_target in targets, service_name
        assert targets[expected_target] is True, f"{service_name} skills mount is writable"


def test_skills_mount_is_the_same_host_directory_for_both(services):
    def skills_source(service_name: str, expected_target: str) -> str:
        for source, target, _ in volume_targets(services[service_name]):
            if target == expected_target:
                return source
        raise AssertionError(f"{service_name} does not mount {expected_target}")

    assert (
        skills_source("open-terminal", TERMINAL_SKILLS)
        == skills_source("jupyter", JUPYTER_SKILLS)
    )


def test_open_terminal_requires_its_api_key(services):
    env = env_mapping(services["open-terminal"])
    assert ":?" in env["OPEN_TERMINAL_API_KEY"], "API key must be a required variable"


def test_jupyter_requires_its_token(services):
    env = env_mapping(services["jupyter"])
    assert ":?" in env["JUPYTER_TOKEN"]


def test_open_webui_seeds_the_terminal_machine_connection(services):
    env = env_mapping(services["open-webui"])
    assert "MACHINE_CONNECTIONS" in env
    raw = env["MACHINE_CONNECTIONS"]
    # The API key is interpolated by compose, so substitute a placeholder before
    # parsing to prove the seeded payload is really valid JSON.
    payload = json.loads(_substitute_env(raw))
    assert isinstance(payload, list) and len(payload) == 1
    connection = payload[0]
    assert connection["url"] == "http://open-terminal:8000"
    assert connection["path"] == "/openapi.json"
    assert connection["auth_type"] == "bearer"
    assert connection["enabled"] is True
    assert connection["key"] == "placeholder"


def test_machine_connection_points_at_a_real_service(services):
    env = env_mapping(services["open-webui"])
    raw = _substitute_env(env["MACHINE_CONNECTIONS"])
    host = json.loads(raw)[0]["url"].split("//", 1)[1].split(":")[0]
    assert host in services


def test_code_interpreter_is_off_by_default_but_wired(services):
    env = env_mapping(services["open-webui"])
    assert env["ENABLE_CODE_INTERPRETER"] == "${ENABLE_CODE_INTERPRETER:-False}"
    assert env["CODE_INTERPRETER_ENGINE"] == "jupyter"
    assert env["CODE_INTERPRETER_JUPYTER_URL"] == "http://jupyter:8888"
    assert env["CODE_INTERPRETER_JUPYTER_AUTH"] == "token"
    assert ":?" in env["CODE_INTERPRETER_JUPYTER_AUTH_TOKEN"]


def test_code_interpreter_url_points_at_a_real_service(services):
    env = env_mapping(services["open-webui"])
    host = env["CODE_INTERPRETER_JUPYTER_URL"].split("//", 1)[1].split(":")[0]
    assert host in services


def test_open_webui_targets_ollama_over_the_internal_network(services):
    env = env_mapping(services["open-webui"])
    assert env["OLLAMA_BASE_URL"] == "http://ollama:11434"
    assert "11434" in env_mapping(services["ollama"])["OLLAMA_HOST"]


def test_build_services_pin_local_image_names(services):
    for name in ("open-terminal", "jupyter"):
        assert "build" in services[name]
        assert services[name].get("image"), f"{name} needs a local image tag"
        assert services[name]["build"]["context"] == "."


def test_build_args_forward_pinned_base_images(services):
    assert "OPEN_TERMINAL_IMAGE" in services["open-terminal"]["build"]["args"]["BASE_IMAGE"]
    assert "JUPYTER_IMAGE" in services["jupyter"]["build"]["args"]["BASE_IMAGE"]


def test_gpu_override_only_touches_ollama(gpu_override):
    assert set(gpu_override["services"]) == {"ollama"}
    devices = gpu_override["services"]["ollama"]["deploy"]["resources"]["reservations"]["devices"]
    assert devices == [
        {"driver": "nvidia", "count": "all", "capabilities": ["gpu"]}
    ]


def test_gpu_override_is_additive(compose, gpu_override):
    """Merging the override must not drop or rename any default service."""
    merged = {**compose["services"], **gpu_override["services"]}
    assert set(merged) == EXPECTED_SERVICES


def test_expose_override_publishes_loopback_only(expose_override):
    for name, service in expose_override["services"].items():
        for mapping in published_ports(service):
            assert mapping.startswith("127.0.0.1:"), f"{name} publishes {mapping}"
    assert set(expose_override["services"]) == {"ollama", "open-terminal"}


def test_no_service_uses_host_network_mode(services):
    for name, service in services.items():
        assert service.get("network_mode") != "host", name


def _substitute_env(text: str) -> str:
    """Replace every ``${VAR...}`` reference with the literal ``placeholder``."""
    from conftest import INTERPOLATION_RE

    return INTERPOLATION_RE.sub("placeholder", text)
