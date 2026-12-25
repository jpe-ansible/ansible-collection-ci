"""Each approved repository gets its own token secret, and only its own profile and dispatch comment reach it."""

import re
from pathlib import Path

import yaml
from ansible.parsing.dataloader import DataLoader
from ansible.template import Templar, trust_as_template

ROLE = Path(__file__).resolve().parents[1] / "roles/openhands"
DEFAULTS = yaml.safe_load((ROLE / "defaults/main.yml").read_text(encoding="utf-8"))
ONE, TWO = "GITHUB_TOKEN_EXAMPLE_ORG_ONE", "GITHUB_TOKEN_EXAMPLE_ORG_ONE_TWO"


def _render(value, **variables):
    templar = Templar(loader=DataLoader())
    templar.available_variables = {
        "openhands_vikunja_task_repo_allowlist": "example-org/one, Example-Org/one-two,",
        "openhands_vikunja_task_profile": "vikunja-task",
        "_openhands_vikunja_task_repos": trust_as_template(DEFAULTS["_openhands_vikunja_task_repos"]),
        "_openhands_vikunja_task_secret_names": DEFAULTS["_openhands_vikunja_task_secret_names"],
        "_openhands_ci_fix": {"profile_public": "ci-public", "profile_private": "ci-private"},
        **variables,
    }
    return templar.template(trust_as_template(value))


def _task(file, name):
    return next(t for t in yaml.safe_load((ROLE / "tasks" / file).read_text(encoding="utf-8")) if t.get("name") == name)


def test_each_profile_reads_only_the_token_of_its_repository():
    scopes = _render(_task("vikunja_task.yml", "Save each configured agent profile with its secret scope")["vars"]["_scopes"])
    tokens = {name: [ref for ref in refs if ref.startswith("GITHUB_TOKEN")] for name, refs in scopes.items()}
    assert tokens == {
        "ci-public": [], "ci-private": [], "vikunja-task": [],
        "vikunja-task-example-org-one": [ONE], "vikunja-task-example-org-one-two": [TWO],
    }


def test_the_key_agent_stores_each_token_from_its_own_set():
    text = (ROLE / "templates/openhands-secrets-agent.hcl.j2").read_text(encoding="utf-8")
    block = text[text.index("{% for item in _openhands_vikunja_task_repos %}"):text.rindex("{% endif %}")]
    rendered = _render(
        block, openhands_vikunja_task_name="n", openhands_backend_key_file="/k", _openhands_agent_api="http://a",
        **{key: DEFAULTS[key] for key in DEFAULTS if key.startswith("openhands_vikunja_task_github")},
    )
    assert re.findall(r'name\\":\\"(\w+).*?secret \\"([^\\]+)', rendered) == [
        (ONE, "github-openhands/token/openhands-pilot-example-org-one"),
        (TWO, "github-openhands/token/openhands-pilot-example-org-one-two"),
    ]


def test_only_the_plan_right_after_the_dispatch_line_picks_the_repository():
    pattern = _task("ci_fix_bodies.yml", "Add one Vikunja task automation request body for each approved repository")[
        "vars"]["_plan"].replace("REPO", re.escape("example-org/one"))
    line, plan = "openhands:dispatch task=7 attempt=a", "dev-job plan:\nrepo: {}\nsteps"
    own, other = plan.format("example-org/one"), plan.format("example-org/one-two")
    assert re.search(pattern, f"<pre>{line}\n{own}")
    for comment in (line, f"{line}\n{other}", f"{line}\n{other}\n{own}", f"{line}\nEarlier comments\n{line}\n{own}", own):
        assert not re.search(pattern, comment), comment


def test_a_bad_repository_name_stops_the_run_before_the_first_write():
    first = yaml.safe_load((ROLE / "tasks/services.yml").read_text(encoding="utf-8"))[0]
    assert first["ansible.builtin.include_tasks"] == "assert_service_inputs.yml" and "when" not in first
    check = _task("assert_service_inputs.yml", "Require the Vikunja task inputs")
    assert check["when"] == ["openhands_service_enabled | bool", "openhands_vikunja_task_enabled | bool"]

    def accepts(allowlist, profile="vikunja-task"):
        given = {"openhands_vikunja_task_project_id": 1, "openhands_vikunja_task_repo_allowlist": allowlist,
                 "openhands_vikunja_task_profile": profile}
        names = {key: _render(value, **given) for key, value in check["vars"].items()}
        return all(_render("{{ " + item + " }}", **given, **names) for item in check["ansible.builtin.assert"]["that"])

    assert accepts("example-org/one, example-org/one-two")
    assert not any(accepts(bad) for bad in ("", "one", "example-org/one;id", "example-org/$(id)", "example-org/a-b,example-org/a_b"))
    longest = "example-org/" + "a" * 39
    assert accepts(longest) and not accepts(longest, "vikunja-coder"), "a profile name has at most 64 characters"
