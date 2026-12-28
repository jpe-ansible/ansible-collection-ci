"""Disk migrations keep the original tree until the data copy is complete."""

from pathlib import Path
import os
import shutil
import subprocess

import yaml


ROOT = Path(__file__).resolve().parents[1]
DATA_DISK = ROOT / "roles" / "github_runner" / "tasks" / "data_disk.yml"
MARKERS = {
    "docker": ".github-runner-docker-copied",
    "containerd": ".github-runner-containerd-copied",
}


def _command(task):
    return task.get("ansible.builtin.command") or task.get("ansible.builtin.shell")


def _migration(kind, source, destination, backup):
    defaults = {
        "docker": ("/var/lib/docker", "/mnt/docker-data", "/var/lib/docker.pre-datadisk"),
        "containerd": (
            "/var/lib/containerd",
            "/var/lib/docker/containerd",
            "/var/lib/containerd.pre-datadisk",
        ),
    }
    source_path, destination_path, backup_path = defaults[kind]
    copy_prefix = f"cp -a {source_path}/."
    tasks = yaml.safe_load(DATA_DISK.read_text(encoding="utf-8"))
    migration = next(
        task
        for task in tasks
        if any(
            action and action.get("cmd", "").startswith(copy_prefix)
            for action in (_command(child) for child in task.get("block", []))
        )
    )
    migration = {**migration, "block": [child for child in migration["block"] if _command(child)]}
    replacements = sorted(
        (
            (source_path, str(source)),
            (destination_path, str(destination)),
            (backup_path, str(backup)),
        ),
        key=lambda item: len(item[0]),
        reverse=True,
    )
    for task in migration["block"]:
        action = _command(task)
        for key in ("cmd", "creates", "removes"):
            if key in action:
                for old, new in replacements:
                    action[key] = action[key].replace(old, new)
    return migration


def _run(base, kind, source, destination, backup, *, mount_rc, mounted_source="/dev/root", cp_dir=None):
    playbook = base / "migration.yml"
    playbook.write_text(
        yaml.safe_dump(
            [
                {
                    "hosts": "localhost",
                    "gather_facts": False,
                    "vars": {
                        "github_runner_docker_mount": {"rc": mount_rc},
                        "github_runner_containerd_mount": {"rc": mount_rc, "stdout": mounted_source},
                        "github_runner_fs_root_source": "/dev/root",
                    },
                    "tasks": [_migration(kind, source, destination, backup)],
                }
            ],
            sort_keys=False,
        ),
        encoding="utf-8",
    )
    local_tmp = base / "ansible-local"
    local_tmp.mkdir(exist_ok=True)
    env = {
        **os.environ,
        "ANSIBLE_CACHE_PLUGIN": "memory",
        "ANSIBLE_LOCAL_TEMP": str(local_tmp),
    }
    if cp_dir is not None:
        env["PATH"] = f"{cp_dir}{os.pathsep}{env.get('PATH', '')}"
    return subprocess.run(
        ["ansible-playbook", str(playbook), "-i", "localhost,", "-c", "local"],
        cwd=base,
        env=env,
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )


def _populate(path):
    (path / "image").mkdir(parents=True)
    (path / "image" / "layer-one").write_text("layer one\n", encoding="utf-8")
    (path / "containers").mkdir()
    (path / "containers" / "config.json").write_text("{}\n", encoding="utf-8")
    (path / "containers" / "dangling").symlink_to("missing-target")


def _content(item):
    if item.is_symlink():
        return os.readlink(item)
    return None if item.is_dir() else item.read_bytes()


def _tree(path, *ignored):
    return {
        item.relative_to(path).as_posix(): _content(item)
        for item in path.rglob("*")
        if item.relative_to(path).as_posix() not in ignored
    }


def _partial_cp(directory):
    binary_dir = directory / "bin"
    binary_dir.mkdir()
    stub = binary_dir / "cp"
    stub.write_text(
        "#!/bin/sh\n"
        'destination="${3%/}"\n'
        'mkdir -p "$destination/image"\n'
        "printf 'layer one\\n' > \"$destination/image/layer-one\"\n"
        "exit 1\n",
        encoding="utf-8",
    )
    stub.chmod(0o755)
    return binary_dir


def test_disk_migrations_retry_until_the_copy_is_complete(tmp_path):
    for kind in ("docker", "containerd"):
        marker = MARKERS[kind]

        complete = tmp_path / kind / "complete"
        source = complete / "source"
        destination = complete / "destination"
        backup = complete / "backup"
        source.mkdir(parents=True)
        _populate(source)
        shutil.copytree(source, destination, symlinks=True)
        # A new ext4 filesystem carries this directory.
        (destination / "lost+found").mkdir()
        result = _run(complete, kind, source, destination, backup, mount_rc=1)
        assert result.returncode == 0, result.stdout + result.stderr
        assert not source.exists()
        assert _tree(destination, marker, "lost+found") == _tree(backup)
        assert (destination / marker).is_file()

        retry = tmp_path / kind / "retry"
        source = retry / "source"
        destination = retry / "destination"
        backup = retry / "backup"
        source.mkdir(parents=True)
        _populate(source)
        first = _run(
            retry,
            kind,
            source,
            destination,
            backup,
            mount_rc=1,
            cp_dir=_partial_cp(retry),
        )
        assert first.returncode != 0, first.stdout + first.stderr
        assert source.is_dir()
        assert not backup.exists()
        assert not (destination / marker).exists()

        second = _run(retry, kind, source, destination, backup, mount_rc=1)
        assert second.returncode == 0, second.stdout + second.stderr
        assert not source.exists()
        assert _tree(destination, marker, "lost+found") == _tree(backup)
        assert (destination / marker).is_file()

        moved = tmp_path / kind / "moved"
        source = moved / "source"
        destination = moved / "destination"
        backup = moved / "backup"
        source.mkdir(parents=True)
        destination.mkdir(parents=True)
        _populate(source)
        _populate(destination)
        before = _tree(destination)
        result = _run(
            moved,
            kind,
            source,
            destination,
            backup,
            mount_rc=0,
            mounted_source="/dev/data",
        )
        assert result.returncode == 0, result.stdout + result.stderr
        assert source.is_dir()
        assert not backup.exists()
        assert _tree(destination) == before
        assert not (destination / marker).exists()


def test_a_guest_without_a_containerd_tree_has_nothing_to_move(tmp_path):
    destination = tmp_path / "destination"
    destination.mkdir()
    backup = tmp_path / "backup"
    result = _run(tmp_path, "containerd", tmp_path / "source", destination, backup, mount_rc=1)
    assert result.returncode == 0, result.stdout + result.stderr
    assert not backup.exists()
    assert not any(destination.iterdir())
