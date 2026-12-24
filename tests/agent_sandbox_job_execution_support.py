"""Shared sources fixture and bash helper for the agent-sandbox job tests.

Not a test module itself. Kept separate so each test file stays under the per-file token budget.
"""

import functools
import hashlib
import io
import json
import os
import re
import subprocess
import tarfile
import urllib.request
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
ROLE = ROOT / "roles/agent_sandbox"
DEFAULTS = yaml.safe_load((ROLE / "defaults/main/00-runtime.yml").read_text())
CHANGES = yaml.safe_load((ROLE / "vars/job_execution.yml").read_text())[
    "agent_sandbox_job_source_changes"
]


IMAGE = "jpe-nix/nix-agent-sandbox/agent"
DIGEST = re.search(r"sha256:[a-f0-9]{64}", DEFAULTS["agent_sandbox_zcode_web_image"])[0]


def registry(path, token=None):
    request = urllib.request.Request(f"https://ghcr.io/{path}")
    if token:
        request.add_unredirected_header("Authorization", f"Bearer {token}")
        request.add_header("Accept", "application/vnd.oci.image.index.v1+json, "
                           "application/vnd.oci.image.manifest.v1+json, "
                           "application/vnd.docker.distribution.manifest.list.v2+json, "
                           "application/vnd.docker.distribution.manifest.v2+json")
    with urllib.request.urlopen(request, timeout=60) as response:
        return response.read()


@functools.cache
def image_scripts():
    """The scripts of the pinned image, read from its two layers that hold them."""
    token = json.loads(registry(f"token?scope=repository:{IMAGE}:pull"))["token"]

    def blob(kind, digest):
        content = registry(f"v2/{IMAGE}/{kind}/{digest}", token)
        assert "sha256:" + hashlib.sha256(content).hexdigest() == digest
        return content

    index = json.loads(blob("manifests", DIGEST))
    amd64 = next(m for m in index["manifests"] if m["platform"]["architecture"] == "amd64")
    manifest = json.loads(blob("manifests", amd64["digest"]))
    history = json.loads(blob("blobs", manifest["config"]["digest"]))["history"]

    def layer(marker):
        found = next(
            layer for entry, layer in zip(history, manifest["layers"], strict=True)
            if marker in entry["comment"]
        )
        return tarfile.open(fileobj=io.BytesIO(blob("blobs", found["digest"])))

    with layer("-agent-customisation-layer") as files:
        link = next(m for m in files if m.name.endswith("etc/agent-sandbox-scripts")).linkname
    with layer(link) as files:
        return {
            Path(m.name).name: files.extractfile(m).read()
            for m in files if m.isfile() and m.name.lstrip("./").startswith(link.lstrip("/") + "/")
        }


@pytest.fixture(scope="module")
def sources():
    result = {}
    for kind, filename in (("dispatcher", "agent-dispatch.sh"), ("entrypoint", "entrypoint.sh")):
        raw = image_scripts()[filename]
        source = raw.decode()
        result[kind + "_original"] = source
        for change in CHANGES[kind]:
            assert source.count(change["before"]) == change.get("count", 1)
            source = source.replace(change["before"], change["after"])
        if kind == "entrypoint":
            source = source.replace(
                "{{ agent_sandbox_zcode_first_response_seconds | default(300) }}",
                str(DEFAULTS["agent_sandbox_zcode_first_response_seconds"]),
            )
        checked = subprocess.run(
            ["bash", "-n"], check=False, input=source, text=True, capture_output=True,
        )
        assert checked.returncode == 0, checked.stderr
        result[kind] = source
    return result


def bash(script, tmp_path, *, timeout=None, **values):
    # The dispatcher profile exports these role settings on the host; the tests stand in for it.
    env = {
        **os.environ,
        "AGENT_JOB_BACKSTOP_SECONDS": str(DEFAULTS["agent_sandbox_job_backstop_seconds"]),
        "AGENT_ZCODE_REFRESH_STALL_SECONDS": str(DEFAULTS["agent_sandbox_zcode_refresh_stall_seconds"]),
        **values,
    }
    env.update(GIT_CONFIG_GLOBAL="/dev/null", GIT_CONFIG_SYSTEM="/dev/null")
    return subprocess.run(
        ["bash", "-euo", "pipefail", "-c", script],
        check=False, cwd=tmp_path, env=env, text=True, capture_output=True, timeout=timeout,
    )
