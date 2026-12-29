"""The two scripts of the daily workflow, with a local git server and a stand-in for gh."""

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
DATA = "NBA/20-Projects/nba-pipeline/data"
pytestmark = pytest.mark.skipif(not shutil.which("jq"), reason="needs jq")


def sh(*args, cwd=None, check=True, **env) -> str:
    full = {**os.environ, "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_SYSTEM": "/dev/null",
            "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid", "GIT_COMMITTER_NAME": "t",
            "GIT_COMMITTER_EMAIL": "t@example.invalid", "RETRY_SECONDS": "0", **env}
    done = subprocess.run([str(a) for a in args], cwd=cwd, env=full, text=True, capture_output=True)
    assert not check or done.returncode == 0, done.stdout + done.stderr
    return done.stdout.strip()


# -- publish.sh ----------------------------------------------------------------------------------


@pytest.fixture
def repo(tmp_path):
    """A server with one commit, the workflow's checkout, and a second clone of somebody else."""
    first = tmp_path / "first"
    (first / DATA).mkdir(parents=True)
    (first / DATA / "status.csv").write_text("updated_utc,data_through\nx,2026-12-23\n")
    (first / DATA / "old.csv").write_text("a\n")
    (first / DATA / "README.md").write_text("read me\n")
    (first / "other.txt").write_text("one\n")
    sh("git", "init", "-q", "-b", "main", cwd=first)
    sh("git", "add", ".", cwd=first)
    sh("git", "commit", "-qm", "start", cwd=first)
    sh("git", "clone", "-q", "--bare", first, tmp_path / "server.git")
    for name in ("work", "else"):
        sh("git", "clone", "-q", "--depth=1", f"file://{tmp_path}/server.git", tmp_path / name)
    return tmp_path


def publish(repo, code=0, check=True, **env) -> str:
    return sh("bash", SCRIPTS / "publish.sh", cwd=repo / "work", check=check, CODE=str(code), **env)


def server(repo, *args) -> str:
    return sh("git", "--git-dir", repo / "server.git", *args)


def new_data(repo):
    data = repo / "work" / DATA
    (data / "status.csv").write_text("updated_utc,data_through\ny,2026-12-24\n")
    (data / "player_months").mkdir()
    (data / "player_months" / "new.csv").write_text("b\n")
    (data / "player_games").mkdir()
    (data / "player_games" / "player_games_2027.csv").write_text("c\n")
    (data / "old.csv").unlink()
    (repo / "work" / "raw.bin").write_text("never commit this\n")
    (data / "README.md").write_text("changed by accident\n")


def test_new_data_is_committed_and_nothing_else(repo):
    new_data(repo)
    assert "Pushed" in publish(repo)
    assert server(repo, "log", "-1", "--format=%s|%an", "main") == "NBA data through 2026-12-24|github-actions[bot]"
    assert server(repo, "show", "--name-status", "--format=", "main").split("\n") == [
        f"D\t{DATA}/old.csv", f"A\t{DATA}/player_games/player_games_2027.csv",
        f"A\t{DATA}/player_months/new.csv", f"M\t{DATA}/status.csv"]


def test_commits_made_meanwhile_are_kept(repo):
    new_data(repo)
    (repo / "else" / "other.txt").write_text("two\n")
    sh("git", "commit", "-qam", "someone else", cwd=repo / "else")
    sh("git", "push", "-q", cwd=repo / "else")
    publish(repo)
    assert server(repo, "show", "main:other.txt") == "two"
    assert server(repo, "show", f"main:{DATA}/status.csv").endswith("2026-12-24")
    assert server(repo, "rev-list", "--count", "main") == "3"


def test_a_refused_push_is_tried_again(repo):
    new_data(repo)
    hook = repo / "server.git" / "hooks" / "pre-receive"
    hook.parent.mkdir(exist_ok=True)
    hook.write_text(f"#!/bin/sh\necho x >> {repo}/tries\n[ $(wc -l < {repo}/tries) -ge 3 ]\n")
    hook.chmod(0o755)
    assert "Pushed" in publish(repo)
    assert server(repo, "rev-list", "--count", "main") == "2"
    hook.write_text("#!/bin/sh\nexit 1\n")
    (repo / "work" / DATA / "status.csv").write_text("updated_utc,data_through\nz,2026-12-25\n")
    assert "::error::" in publish(repo, check=False)


def test_an_older_run_does_not_undo_a_newer_change_of_the_nba_files(repo):
    new_data(repo)
    (repo / "else" / DATA / "new_table.csv").write_text("c\n")
    sh("git", "add", ".", cwd=repo / "else")
    sh("git", "commit", "-qm", "a new table", cwd=repo / "else")
    sh("git", "push", "-q", cwd=repo / "else")
    assert "The next run publishes" in publish(repo)
    assert server(repo, "log", "-1", "--format=%s", "main") == "a new table"


@pytest.mark.parametrize("code", [1, 3, 4])
def test_files_of_an_update_without_a_result_are_not_committed(repo, code):
    new_data(repo)
    assert "Nothing to commit" in publish(repo, code)
    assert server(repo, "rev-list", "--count", "main") == "1"


def test_a_quiet_repository_gets_an_empty_commit(repo):
    assert "Nothing to commit" in publish(repo, 3)
    assert "Pushed" in publish(repo, 3, QUIET_DAYS="0")
    assert server(repo, "show", "--name-status", "--format=%s", "main").startswith("NBA: keep the daily update")
    assert server(repo, "diff", "main~1", "main") == ""


def test_the_token_is_not_stored(repo):
    new_data(repo)
    publish(repo, GH_TOKEN="secret-token")
    assert "extraheader" not in (repo / "work" / ".git" / "config").read_text().lower()


# -- alert.sh ------------------------------------------------------------------------------------

GH = r'''#!/usr/bin/env python3
"""Keeps one issue in a JSON file."""
import json, os, subprocess, sys
path, a = os.environ["STATE"], sys.argv[1:]
s = json.load(open(path))
value = lambda name: a[a.index(name) + 1]
def show(data):
    print(subprocess.run(["jq", "-r", value("--jq")], input=json.dumps(data), text=True, capture_output=True,
                         check=True).stdout.strip())
if a[:2] == ["issue", "list"]:
    assert value("--author") == "app/github-actions"
    show([{"number": 7}] if s["open"] else [])
elif a[:2] == ["issue", "view"]:
    show({"body": s["body"], "comments": s["comments"]})
elif a[:2] == ["issue", "create"]:
    s.update(open=True, body=value("--body"), comments=[])
elif a[:2] == ["issue", "comment"]:
    s["comments"].append({"author": {"login": "github-actions"}, "body": value("--body")})
elif a[:2] == ["issue", "close"]:
    s["open"] = False
elif a[:2] != ["label", "create"]:
    sys.exit("unexpected: " + " ".join(a))
json.dump(s, open(path, "w"))
'''


@pytest.fixture
def alert(tmp_path):
    (tmp_path / "bin").mkdir()
    (tmp_path / "bin" / "gh").write_text(GH)
    (tmp_path / "bin" / "gh").chmod(0o755)
    state = tmp_path / "state.json"
    state.write_text(json.dumps({"open": False, "body": "", "comments": []}))

    def run(code, log="", status="success", person_says=None) -> dict:
        if person_says:
            s = json.loads(state.read_text())
            s["comments"].append({"author": {"login": "someone"}, "body": person_says})
            state.write_text(json.dumps(s))
        (tmp_path / "log").write_text(log)
        sh("bash", SCRIPTS / "alert.sh", CODE=str(code), JOB_STATUS=status, LOG=str(tmp_path / "log"),
           RUN_URL="https://run", GUIDE_URL="https://guide", STATE=str(state),
           PATH=f"{tmp_path / 'bin'}:{os.environ['PATH']}")
        return json.loads(state.read_text())

    return run


HELD = "FAIL  Points add up\n      2027 game 1 on 2026-12-24, CHI: points mismatch\nPASS  Sources\n"


def test_a_good_run_opens_nothing(alert):
    assert not alert(0, "PASS  Sources\nPublished data through 2026-12-24.\n")["open"]
    assert not alert(3, "PASS  Sources\nNothing new since the last update.\n")["open"]


def test_a_held_update_is_reported_once_and_closed_when_solved(alert):
    s = alert(4, HELD)
    assert s["open"] and "The update was held" in s["body"] and "CHI: points mismatch" in s["body"]
    assert "PASS" not in s["body"] and "https://guide" in s["body"]
    assert alert(4, HELD)["comments"] == []
    assert len(alert(4, HELD, person_says="Looking at it")["comments"]) == 1
    assert len(alert(4, HELD.replace("CHI", "ATL"))["comments"]) == 2
    s = alert(3, "PASS  Sources\n")
    assert not s["open"]


def test_an_alert_line_opens_the_issue_although_the_update_went_through(alert):
    log = "PASS  Sources\nALERT 3 games since 2026-12-20 still have no result\nPublished data through 2026-12-20.\n"
    s = alert(0, log)
    assert s["open"] and "went through" in s["body"] and "3 games since" in s["body"]
    assert alert(0, log.replace("through 2026-12-20", "through 2026-12-21"))["comments"] == []


@pytest.mark.parametrize("code, status, words", [
    (1, "success", "The update failed"), ("", "failure", "The update failed"), (0, "failure", "a later step failed")])
def test_a_failure_is_reported(alert, code, status, words):
    assert words in alert(code, "Traceback\nValueError: x\n", status)["body"]


def test_a_settings_mistake_is_named(alert):
    assert "A settings file has a mistake" in alert(4, "SETTINGS  fantasy_scoring.csv: 'x' is not a number\n")["body"]


def test_a_start_that_stopped_early_closes_nothing(alert):
    alert(4, HELD)
    assert alert(3, "Nothing new at the source since the last update.\n")["open"]
    assert not alert(3, "PASS  Sources\nNothing new since the last update.\n")["open"]


@pytest.mark.parametrize("issues, runs, may", [
    ("[]", '[{"conclusion": "success"}]', True), ('[{"number": 7}]', '[{"conclusion": "success"}]', False),
    ("[]", '[{"conclusion": "failure"}]', False), ("[]", '[{"conclusion": "cancelled"}]', False), ("[]", "[]", False),
    ("", '[{"conclusion": "success"}]', False), ("[]", "", False)])
def test_when_a_start_may_stop_early(tmp_path, issues, runs, may):
    """Only without an open alert and after a run that succeeded. An empty answer stands for a gh that fails."""
    gh = tmp_path / "gh"
    gh.write_text('#!/usr/bin/env bash\n[[ "$1" == issue ]] && answer="$ISSUES" || answer="$RUNS"\n'
                  '[[ -n "$answer" ]] && jq -r "${@: -1}" <<< "$answer"\n')
    gh.chmod(0o755)
    out = sh("bash", SCRIPTS / "if_new.sh", ISSUES=issues, RUNS=runs, PATH=f"{tmp_path}:{os.environ['PATH']}")
    assert out == f"if_new={str(may).lower()}"


def test_a_second_problem_is_not_hidden_by_a_long_list(alert):
    alerts = "".join(f"ALERT number {i}\n" for i in range(200))
    s = alert(4, "FAIL  Sources\n      one\n" + alerts)
    assert "FAIL  Sources" in s["body"]
    assert len(alert(4, "FAIL  Sources\n      one\n" + alerts + "ALERT one more\n")["comments"]) == 1


def test_a_temporary_folder_does_not_repeat_the_report(alert):
    alert(1, "Traceback\nOSError: /tmp/nba-abc_12/raw/x.csv\n")
    assert alert(1, "Traceback\nOSError: /tmp/nba-zzz9/raw/x.csv\n")["comments"] == []


def test_text_cannot_leave_the_block(alert):
    body = alert(4, "FAIL  Sources\n      x ``` @someone\n")["body"]
    assert body.count("```") == 2
