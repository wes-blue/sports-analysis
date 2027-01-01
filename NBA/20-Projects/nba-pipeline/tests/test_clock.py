"""The clock of the daily update, with stand-ins for gh, curl, sleep and the month."""

import json
import os
import shutil
import subprocess
import time
from email.utils import formatdate
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parents[1]
WORKFLOW = HERE.parents[2] / ".github" / "workflows" / "nba-clock.yml"
pytestmark = pytest.mark.skipif(not shutil.which("jq"), reason="needs jq")
CLOCK, UPDATE = "nba-clock.yml", "nba-daily.yml"

GH = r'''#!/usr/bin/env python3
"""Answers from a JSON file, writes down what was started, and fails as often as the file says.
Like the real gh, it prints an answer also when it fails."""
import json, os, subprocess, sys
path, a = os.environ["STATE"], sys.argv[1:]
s = json.load(open(path))
value = lambda name: a[a.index(name) + 1]
def show(data):
    print(subprocess.run(["jq", "-r", value("--jq")], input=json.dumps(data), text=True, capture_output=True,
                         check=True).stdout.strip())
def save():
    json.dump(s, open(path, "w"))
assert os.environ["GH_REPO"] == "someone/somewhere"
what = " ".join(a[:3]) if a[:2] == ["workflow", "run"] else f"runs {value('--workflow')}" if a[:2] == ["run", "list"] else " ".join(a[:2]) if a[0] != "api" else "api"
if s["failures"].get(what, 0):
    s["failures"][what] -= 1
    save()
    print('{"message": "Server Error", "status": "502"}')
    sys.exit("gh: Server Error (HTTP 502)")
if what == "api":
    assert a[1] == "repos/someone/somewhere/actions/runs/123"
    show({"run_started_at": s["began"]})
elif a[:2] == ["run", "list"]:
    assert value("--branch") == "main" and value("--limit") == "50"
    data = s["clocks"] if CLOCK_NAME in what else s["updates"].pop(0) if len(s["updates"]) > 1 else s["updates"][0]
    show([{name: run[name] for name in value("--json").split(",")} for run in data])
elif a[:2] == ["workflow", "run"]:
    assert a[3:] == ["--ref", "main"]
    s["started"].append(a[2])
elif what == "issue list":
    assert value("--author") == "app/github-actions" and value("--label") == "nba-clock-alert" and value("--state") == "open"
    show([{"number": 7}] if s["open"] else [])
elif what == "issue create":
    s.update(open=True, issues=s["issues"] + 1, body=value("--body"))
elif what == "issue close":
    assert a[2] == "7"
    s["open"] = False
elif what != "label create":
    sys.exit("unexpected: " + " ".join(a))
save()
'''.replace("CLOCK_NAME", repr(CLOCK))
CURL = r'''#!/usr/bin/env python3
"""The time at which the source changed the file, from the same JSON file. None: the source has no such file."""
import json, os, sys
*flags, url = sys.argv[1:]
assert flags == ["-fsSIL", "--retry", "3", "--max-time", "60", "-o", "/dev/null", "-w", "%header{last-modified}"], flags
changed = json.load(open(os.environ["STATE"]))["source"].get(url.removeprefix("https://source.invalid/"))
print(changed or "", end="")
sys.exit(22 if changed is None else 0)
'''
SLEEP = r'''#!/usr/bin/env python3
"""Nobody waits. What the source does meanwhile happens now."""
import json, os, sys
s = json.load(open(os.environ["STATE"]))
s["slept"].append(int(sys.argv[1]))
s["source"] = s["meanwhile"] or s["source"]
json.dump(s, open(os.environ["STATE"], "w"))
'''
DATE = '#!/usr/bin/env bash\n[[ "$*" == "-u +%m" ]] && echo "$MONTH" || exec /usr/bin/date "$@"\n'


def ago(minutes: float) -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - minutes * 60))


def files(box: float, rosters: float) -> dict[str, str | None]:
    """The files of the source, changed so many minutes ago. The one of last season must not count."""
    return {name: formatdate(time.time() - minutes * 60, usegmt=True) for name, minutes in (("box_2027.csv", box), ("rosters_2027.csv", rosters), ("box_2026.csv", 6))}


def updates(*minutes: float, event: str = "schedule") -> list[dict]:
    return [{"createdAt": ago(m), "event": event} for m in minutes]


@pytest.fixture
def tick(tmp_path):
    (tmp_path / "bin").mkdir()
    for name, text in {"gh": GH, "curl": CURL, "sleep": SLEEP, "date": DATE}.items():
        (tmp_path / "bin" / name).write_text(text)
        (tmp_path / "bin" / name).chmod(0o755)
    (tmp_path / "scripts").mkdir()
    shutil.copy(HERE / "scripts" / "clock.sh", tmp_path / "scripts")
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "sources.csv").write_text("season,kind,url,last_modified,bytes,sha256\n" + "".join(
        f'{season},x,https://source.invalid/{name}_{season}.csv,"Thu, 31 Dec 2026 12:26:11 GMT",1,a\n' for season, name in ((2027, "box"), (2027, "rosters"), (2026, "box"))))
    state = tmp_path / "state.json"

    def run(month="01", code=0, **now) -> dict:
        s = {"began": ago(31), "clocks": [{"number": 40, "status": "in_progress"}], "updates": [updates(600)], "source": files(900, 900), "meanwhile": None,
             "failures": {}, "open": False, "issues": 0, "body": "", "started": [], "slept": []} | now
        state.write_text(json.dumps(s))
        done = subprocess.run(["bash", tmp_path / "scripts" / "clock.sh"], text=True, capture_output=True,
                              env={"PATH": f"{tmp_path / 'bin'}:{os.environ['PATH']}", "STATE": str(state), "GH_REPO": "someone/somewhere", "GITHUB_RUN_ID": "123",
                                   "GITHUB_RUN_NUMBER": "40", "SETTINGS_URL": "https://settings", "MONTH": month, "GITHUB_STEP_SUMMARY": str(tmp_path / "summary")})
        assert done.returncode == code, done.stdout + done.stderr
        return json.loads(state.read_text()) | {"out": done.stdout, "summary": (tmp_path / "summary").read_text() if (tmp_path / "summary").exists() else ""}

    return run


NEW = files(box=20, rosters=16)


def test_without_new_files_only_the_next_clock_starts(tick):
    s = tick()
    assert s["started"] == [CLOCK] and not s["slept"] and "Waited 31 minutes" in s["summary"]


def test_new_files_start_the_update(tick):
    assert tick(source=NEW)["started"] == [CLOCK, UPDATE]
    assert tick(source=files(box=20, rosters=900))["started"] == [CLOCK, UPDATE]


def test_the_same_files_start_no_second_update(tick):
    """Also when that update was held or failed: its timer repeats it, not the clock."""
    assert tick(source=NEW, updates=[updates(10)])["started"] == [CLOCK]
    assert tick(source=files(1, 1), updates=[updates(0.5)])["slept"] == []
    assert tick(source=files(20, 8), updates=[updates(10)])["started"] == [CLOCK, UPDATE]       # it came too early
    assert tick(source=NEW, updates=[[]])["started"] == [CLOCK, UPDATE]


def test_it_waits_until_the_source_has_finished(tick):
    s = tick(source=files(box=4.8, rosters=900), meanwhile=files(box=9, rosters=5.1))
    assert s["slept"] == [60] and s["started"] == [CLOCK, UPDATE]
    s = tick(source=files(1, 1), meanwhile=files(1, 1))         # never longer than ten minutes
    assert s["slept"] == [60] * 10 and s["started"] == [CLOCK, UPDATE]


def test_an_update_that_its_timer_started_meanwhile_is_enough(tick):
    assert tick(source=files(1, 1), meanwhile=files(6, 6), updates=[updates(600), updates(3, 600)])["started"] == [CLOCK]


def test_a_source_that_never_rests_does_not_start_updates_without_end(tick):
    assert tick(source=NEW, updates=[updates(*range(30, 270, 30), event="workflow_dispatch")])["started"] == [CLOCK]
    assert tick(source=NEW, updates=[updates(*range(30, 240, 30), event="workflow_dispatch")])["started"] == [CLOCK, UPDATE]
    assert tick(source=NEW, updates=[updates(*range(30, 270, 30))])["started"] == [CLOCK, UPDATE]                           # by its timer
    assert tick(source=NEW, updates=[updates(*range(1500, 1740, 30), event="workflow_dispatch")])["started"] == [CLOCK, UPDATE]      # yesterday


def test_without_the_wait_nothing_starts_and_one_issue_says_what_to_do(tick):
    """Otherwise the clock would start itself again every few seconds."""
    for waited in (0.2, 19):
        s = tick(code=1, began=ago(waited), source=NEW)
        assert s["started"] == [] and s["issues"] == 1 and "https://settings" in s["body"] and "Wait timer" in s["body"]
    s = tick(code=1, began=ago(0.2), open=True)
    assert s["started"] == [] and s["issues"] == 0
    for missing in (None, ""):
        assert tick(code=1, began=missing, source=NEW)["started"] == []
    for failures, issues in (({"label create": 1, "issue create": 1, "issue list": 1}, 1), ({"issue list": 99}, 0)):      # never a second one
        s = tick(code=1, began=ago(0.2), failures=failures)
        assert s["started"] == [] and s["issues"] == issues
    assert tick(began=ago(29.5))["started"] == [CLOCK]
    assert not tick(open=True)["open"]


def test_of_several_clocks_the_latest_goes_on(tick):
    """Each looks at the others at the same time, so they must not all end or all go on."""
    def others(*runs):
        return [{"number": n, "status": status} for n, status in runs]
    for status in ("waiting", "queued", "in_progress", "pending", "requested"):
        assert tick(clocks=others((41, status), (40, "in_progress")))["started"] == [], status
        assert tick(clocks=others((40, "in_progress"), (39, status)))["started"] == [CLOCK], status
    assert tick(clocks=others((41, "completed"), (40, "in_progress")))["started"] == [CLOCK]
    assert tick(clocks=others((41, "waiting")), source=NEW)["started"] == [UPDATE]


@pytest.mark.parametrize("month, rests", [("01", False), ("06", False), ("07", True), ("08", True), ("09", True), ("10", False), ("12", False)])
def test_it_rests_in_summer(tick, month, rests):
    assert tick(month=month)["started"] == ([] if rests else [CLOCK])


@pytest.mark.parametrize("what", ["api", f"runs {CLOCK}", f"workflow run {CLOCK}", f"runs {UPDATE}", f"workflow run {UPDATE}", "issue list"])
def test_three_failures_of_github_in_a_row_change_nothing(tick, what):
    s = tick(source=NEW, open=True, failures={what: 3})
    assert s["started"] == [CLOCK, UPDATE] and s["slept"] == [10, 30, 60] and not s["open"]


def test_what_fails_for_good_stops_as_little_as_possible(tick):
    assert tick(code=1, source=NEW, failures={"api": 99})["started"] == []
    assert tick(code=1, source=NEW, failures={f"runs {UPDATE}": 99})["started"] == [CLOCK]
    assert tick(code=1, source=NEW, failures={"issue list": 99})["started"] == [CLOCK, UPDATE]


def test_a_missing_file_does_not_hide_the_others(tick):
    for missing in (None, "", "yesterday"):
        assert tick(source=NEW | {"rosters_2027.csv": missing})["started"] == [CLOCK, UPDATE]
    s = tick(code=1, source={})
    assert s["started"] == [CLOCK] and "::error::The source does not answer" in s["out"]


def test_the_workflow_fits_the_script():
    lines = [line.split("  #")[0].rstrip() for line in WORKFLOW.read_text(encoding="utf-8").splitlines()]
    for wanted in ("name: nba-clock", '    - cron: "23 * * 1-6,10-12 *"', "  workflow_dispatch:", "    branches: [main]", "    if: github.ref == 'refs/heads/main'", "      name: nba-clock",
                   "      contents: read", "      actions: write", "      issues: write", "          GH_TOKEN: ${{ github.token }}", "          GH_REPO: ${{ github.repository }}",
                   "        run: NBA/20-Projects/nba-pipeline/scripts/clock.sh", *(f"            /NBA/20-Projects/nba-pipeline/{name}" for name in ("scripts/clock.sh", "data/sources.csv"))):
        assert lines.count(wanted) == 1, wanted
    assert os.access(HERE / "scripts" / "clock.sh", os.X_OK) and (HERE / "data" / "sources.csv").is_file()
