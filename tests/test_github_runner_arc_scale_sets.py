"""ARC defaults and tasks support organization and enterprise scale sets."""

from pathlib import Path

import yaml

from app_agent_helpers import _render


ROOT = Path(__file__).resolve().parents[1]
ROLE = ROOT / "roles" / "github_runner_arc"
DEFAULTS = yaml.safe_load((ROLE / "defaults" / "main.yml").read_text(encoding="utf-8"))
TASKS = yaml.safe_load((ROLE / "tasks" / "arc.yml").read_text(encoding="utf-8"))


def _render_default(name, **extra):
    return _render_value(DEFAULTS[name], **extra)


def _render_value(value, **extra):
    return _render(value, {**DEFAULTS, "github_runner_arc_org": "example", **extra})


def test_a_host_without_the_switch_runs_no_task():
    main = yaml.safe_load((ROLE / "tasks" / "main.yml").read_text(encoding="utf-8"))

    assert DEFAULTS["github_runner_arc_enabled"] is False
    assert [task["when"] for task in main] == ["github_runner_arc_enabled | bool"]


def test_organization_defaults_render_the_url_and_single_default_scale_set():
    url = _render_default("github_runner_arc_config_url", github_runner_arc_enterprise_name="")
    scale_sets = DEFAULTS["github_runner_arc_scale_sets"]

    assert url == "https://github.com/example"
    assert len(scale_sets) == 1
    assert _render_value(scale_sets[0]["name"]) == "arc-runner-set"
    assert _render_value(scale_sets[0]["release_name"]) == "arc-runner-set"


def test_enterprise_defaults_render_the_enterprise_url():
    assert (
        _render_default(
            "github_runner_arc_config_url",
            github_runner_arc_enterprise_name="example-enterprise",
        )
        == "https://github.com/enterprises/example-enterprise"
    )


def _pod_spec():
    scale_set_task = next(
        task
        for task in TASKS
        if str(task.get("kubernetes.core.helm", {}).get("chart_ref", "")).endswith(
            "gha-runner-scale-set"
        )
    )
    return scale_set_task["kubernetes.core.helm"]["values"]["template"]["spec"]


def test_docker_networks_use_the_packet_size_of_the_pod_network():
    dind = next(c for c in _pod_spec()["initContainers"] if c["name"] == "dind")
    args = _render_value(dind["args"], github_runner_arc_registry_mirror="")
    assert args[-2:] == ["--mtu=1450", "--default-network-opt=bridge=com.docker.network.driver.mtu=1450"]


def test_the_caches_reach_docker_pip_and_k3s_and_none_is_named_without_one():
    dind = next(c for c in _pod_spec()["initContainers"] if c["name"] == "dind")
    runner = _pod_spec()["containers"][0]
    env = {entry["name"]: entry["value"] for entry in runner["env"]}
    k3s = yaml.safe_load((ROLE / "tasks" / "k3s.yml").read_text(encoding="utf-8"))
    registries = next(t for t in k3s if t["name"].startswith("Install k3s"))["vars"]["k3s_registries"]
    registry = "registry-1.example.com:5000"
    index = "http://pypi.example.com:3141/root/pypi/+simple/"

    args = _render_value(dind["args"], github_runner_arc_registry_mirror=registry)
    assert args[-2:] == [f"--registry-mirror=http://{registry}", f"--insecure-registry={registry}"]
    assert _render_value(registries, github_runner_arc_registry_mirror=registry) == {
        "mirrors": {"docker.io": {"endpoint": [f"http://{registry}"]}}
    }
    assert _render_value(env["PIP_INDEX_URL"], github_runner_arc_pypi_index_url=index) == index
    assert _render_value(env["PIP_TRUSTED_HOST"], github_runner_arc_pypi_index_url=index) == "pypi.example.com"
    assert env["PIP_QUIET"] == "1"

    assert "mirror" not in str(_render_value(dind["args"], github_runner_arc_registry_mirror=""))
    assert _render_value(registries, github_runner_arc_registry_mirror="") == {}
    assert not _render_value(env["PIP_INDEX_URL"], github_runner_arc_pypi_index_url="")
    assert not _render_value(env["PIP_TRUSTED_HOST"], github_runner_arc_pypi_index_url="")


def test_runner_container_names_its_image_command_and_environment():
    runner = next(container for container in _pod_spec()["containers"] if container["name"] == "runner")

    assert _render_value(runner["image"]) == DEFAULTS["github_runner_arc_runner_image"]
    assert DEFAULTS["github_runner_arc_runner_image"] == "ghcr.io/actions/actions-runner:latest"
    assert runner["command"] == ["/home/runner/run.sh"]
    env = {entry["name"]: entry["value"] for entry in runner["env"]}
    cache = "http://cache.example.com:3142"
    assert _render_value(env["APT_PROXY_URL"], github_runner_apt_proxy_url=cache) == cache
    assert not _render_value(env["APT_PROXY_URL"], github_runner_apt_proxy_url=None)
    address = "https://openbao.example.com"
    assert _render_value(env["OPENBAO_ADDR"], github_runner_bao_addr=address) == address


def test_listener_pods_and_their_metrics_service_use_the_controller_namespace():
    listener_label = "app.kubernetes.io/component=runner-scale-set-listener"
    wait = next(
        task
        for task in TASKS
        if listener_label in task.get("kubernetes.core.k8s_info", {}).get("label_selectors", [])
    )
    service = next(
        task
        for task in TASKS
        if task.get("kubernetes.core.k8s", {}).get("definition", {}).get("kind") == "Service"
    )
    stale_service = next(
        task
        for task in TASKS
        if task.get("kubernetes.core.k8s", {}).get("kind") == "Service"
        and task["kubernetes.core.k8s"].get("state") == "absent"
    )

    controller_namespace = "{{ github_runner_arc_controller_namespace }}"
    assert wait["kubernetes.core.k8s_info"]["namespace"] == controller_namespace
    assert service["kubernetes.core.k8s"]["definition"]["metadata"]["namespace"] == controller_namespace
    assert (
        stale_service["kubernetes.core.k8s"]["namespace"]
        == "{{ github_runner_arc_scale_set_namespace }}"
    )
    assert TASKS.index(stale_service) < TASKS.index(service)


def test_scale_set_chart_loops_and_token_references_are_hidden():
    matching = [
        task
        for task in TASKS
        if str(task.get("kubernetes.core.helm", {}).get("chart_ref", "")).endswith(
            "gha-runner-scale-set"
        )
    ]

    assert len(matching) == 1
    assert matching[0]["loop"] == "{{ github_runner_arc_scale_sets }}"

    for task in TASKS:
        serialized = yaml.safe_dump(task)
        if "github_token" in serialized or "ACCESS_TOKEN" in serialized:
            assert task.get("no_log") is True


def test_each_runner_group_keeps_its_own_providers_between_jobs():
    spec = _pod_spec()
    runner = next(container for container in spec["containers"] if container["name"] == "runner")
    env = {entry["name"]: entry["value"] for entry in runner["env"]}
    mounts = {mount["name"]: mount["mountPath"] for mount in runner["volumeMounts"]}
    volume = next(entry for entry in spec["volumes"] if entry["name"] == "tofu-plugins")

    assert mounts["tofu-plugins"] == env["TF_PLUGIN_CACHE_DIR"]
    assert _render_value(volume["hostPath"]["path"], item={"group": "runners-public"}) == (
        f"{DEFAULTS['github_runner_arc_tofu_plugin_cache_path']}/runners-public"
    )
