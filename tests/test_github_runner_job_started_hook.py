"""Every runner starts the shared job-started script, which masks the store's host."""

import subprocess
from pathlib import Path

import yaml


ROLES = Path(__file__).resolve().parents[1] / "roles"
SCRIPT = ROLES / "_shared" / "files" / "runner-job-started.sh"


def test_the_script_masks_the_host_and_never_fails():
    for address, expected in (("https://store.example.invalid", "::add-mask::store.example.invalid\n"), ("", "")):
        run = subprocess.run(["bash", "-e", str(SCRIPT)], env={"OPENBAO_ADDR": address},
                             capture_output=True, text=True, check=True)
        assert run.stdout == expected


def test_pods_start_the_script_from_the_config_map_they_mount():
    tasks = yaml.safe_load((ROLES / "github_runner_arc" / "tasks" / "arc.yml").read_text(encoding="utf-8"))
    pod = next(t["kubernetes.core.helm"]["values"]["template"]["spec"] for t in tasks
               if "template" in t.get("kubernetes.core.helm", {}).get("values", {}))
    runner = next(c for c in pod["containers"] if c["name"] == "runner")
    hook = Path(next(e["value"] for e in runner["env"] if e["name"] == "ACTIONS_RUNNER_HOOK_JOB_STARTED"))
    mount = next(m for m in runner["volumeMounts"] if m["mountPath"] == str(hook.parent))
    volume = next(v for v in pod["volumes"] if v["name"] == mount["name"])
    config = next(t["kubernetes.core.k8s"]["definition"] for t in tasks
                  if t.get("kubernetes.core.k8s", {}).get("definition", {}).get("kind") == "ConfigMap")
    assert config["metadata"]["name"] == volume["configMap"]["name"]
    assert SCRIPT.name in config["data"][hook.name]


def test_slots_start_the_script_from_the_file_they_mount():
    unit = (ROLES / "github_runner" / "templates" / "github-runner@.service.j2").read_text(encoding="utf-8")
    assert "--env ACTIONS_RUNNER_HOOK_JOB_STARTED={{ github_runner_job_started_mount }}" in unit
    assert "--volume {{ github_runner_job_started_file }}:{{ github_runner_job_started_mount }}:ro" in unit
