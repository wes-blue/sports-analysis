"""The runner of the code checks (``checks/run.py``) without its tools: what is new, what is known, and that nothing is loose."""

from __future__ import annotations

import importlib.util
import json
import os
import re
import subprocess
import sys
from fnmatch import fnmatch
from pathlib import Path

import pytest

CHECKS = Path(__file__).resolve().parents[1] / "checks"
REPOSITORY = CHECKS.parents[2]
_spec = importlib.util.spec_from_file_location("code_checks_run", CHECKS / "run.py")
run = importlib.util.module_from_spec(_spec)
sys.modules["code_checks_run"] = run             # dataclasses and NamedTuple look their module up
_spec.loader.exec_module(run)


@pytest.fixture
def root(tmp_path):
    (tmp_path / "a.py").write_text("one\nbad line\nthree\n")
    return tmp_path


def finding(line, rule="R1", path="a.py", key=""):
    return run.Finding(path, line, rule, "message", key)


def test_a_known_finding_may_move_to_another_line(root):
    known = run.as_baseline([finding(2)], root)
    (root / "a.py").write_text("one\nnew\nnew\n    bad line\nthree\n")
    assert run.compare([finding(4)], known, root) == ([], 0)


def test_a_new_finding_is_reported(root):
    known = run.as_baseline([finding(2)], root)
    for new in (finding(1), finding(2, rule="R2"), finding(2, path="b.py")):
        assert run.compare([finding(2), new], known, root) == ([new], 0)


def test_the_same_mistake_once_more_is_new(root):
    known = run.as_baseline([finding(2)], root)
    (root / "a.py").write_text("one\nbad line\nbad line\n")
    assert run.compare([finding(2), finding(3)], known, root) == ([finding(3)], 0)


def test_a_changed_line_has_to_be_corrected(root):
    known = run.as_baseline([finding(2)], root)
    (root / "a.py").write_text("one\nbad line, changed\n")
    assert run.compare([finding(2)], known, root) == ([finding(2)], 1)


def test_a_corrected_finding_is_only_counted(root):
    assert run.compare([], run.as_baseline([finding(2)], root), root) == ([], 1)


def test_the_baseline_does_not_depend_on_the_order(root):
    some = [finding(1), finding(2), finding(2, rule="R2")]
    assert json.dumps(run.as_baseline(some, root)) == json.dumps(run.as_baseline(some[::-1], root))


def test_a_tool_that_cannot_run_is_red(monkeypatch, capsys):
    def broken(_root):
        raise run.CheckError("no such tool")
    monkeypatch.setitem(run.LISTS, "ruff", broken)
    assert run.main(["ruff"]) == 1
    assert "could not run: no such tool" in capsys.readouterr().out


def test_an_update_after_a_failure_does_not_write(monkeypatch, tmp_path):
    def broken(_root):
        raise run.CheckError("no such tool")
    monkeypatch.setitem(run.LISTS, "ruff", broken)
    monkeypatch.setattr(run, "BASELINE", tmp_path / "baseline.json")
    assert run.main(["--update-baseline", "ruff"]) == 1
    assert not (tmp_path / "baseline.json").exists()


def test_coverage_limits():
    known = {"old.py": 60}
    assert run.judge_coverage({"old.py": 60, "new.py": 80}, known) == []
    assert len(run.judge_coverage({"old.py": 59, "new.py": 79}, known)) == 2


def test_call_limits():
    assert run.judge_calls(1099, 1000) == []
    assert len(run.judge_calls(1101, 1000)) == 1


def test_codeql_results_are_read():
    place = {"physicalLocation": {"artifactLocation": {"uri": "a.py"}, "region": {"startLine": 2}}}
    report = {"runs": [{"results": [{"ruleId": "py/x", "message": {"text": "message"}, "locations": [place]}]}]}
    assert run.read_sarif(report) == [finding(2, rule="py/x")]


def test_without_groups_in_the_test_workflow_every_file_is_tested(tmp_path):
    flow = tmp_path / ".github" / "workflows" / "nfl-pipeline-ci.yml"
    flow.parent.mkdir(parents=True)
    flow.write_text("jobs: {}\n")
    assert run.test_groups(tmp_path) == ["tests/test_*.py"]
    flow.write_text('          - { group: a b, files: "tests/test_a*.py --deselect=x" }\n')
    assert run.test_groups(tmp_path) == ["tests/test_a*.py --deselect=x"]


def test_coverage_runs_every_test_file():
    """A file may be in two portions only when one of them names single tests and the other leaves those out."""
    folder = CHECKS.parent
    portions = run.portions(run.test_groups(REPOSITORY), folder)
    for path in sorted(p.relative_to(folder).as_posix() for p in folder.glob("tests/test_*.py")):
        whole = [p for p in portions if p == [path]]
        rest = [p for p in portions if p[0].startswith("--") and not any(fnmatch(path, w.removeprefix("--ignore-glob=")) for w in p)]
        named = {w for p in portions for w in p if w.startswith(path + "::")}
        others = [p for p in portions if p[0] == path and {w.removeprefix("--deselect=") for w in p[1:]} == named and named]
        assert len(whole) + len(rest) + len(others) == 1, path


def test_coverage_does_not_depend_on_libreoffice(tmp_path):
    """With a soffice on the path, the plugin hides it from the tests and hides nothing else."""
    for name in ("soffice", "another"):
        (tmp_path / name).write_text("#!/bin/sh\n")
        (tmp_path / name).chmod(0o755)
    code = "import shutil; before = shutil.which('soffice'); import without_office; print(bool(before), shutil.which('soffice'), bool(shutil.which('another')))"
    done = subprocess.run([sys.executable, "-c", code], env={**os.environ, "PATH": str(tmp_path), "PYTHONPATH": str(CHECKS)}, capture_output=True, text=True, check=True)
    assert done.stdout.split() == ["True", "None", "True"]
    assert '"-p", "without_office"' in (CHECKS / "run.py").read_text()


def test_every_version_is_exact():
    lines = [ln for ln in (CHECKS / "requirements.txt").read_text().splitlines() if ln and not ln.startswith(("#", " "))]
    assert lines and all(re.match(r"[\w.-]+(\[[\w,-]+\])?==\d", ln) for ln in lines), [ln for ln in lines if "==" not in ln]
    packages = json.loads((CHECKS / "package.json").read_text())["dependencies"]
    assert all(re.fullmatch(r"\d+\.\d+\.\d+", v) for v in packages.values())
    assert all(re.search(r"@v\d+\.\d+\.\d+$", address) for address in run.GO_TOOLS)


def test_the_baseline_holds_every_check_and_only_files_that_exist():
    baseline = json.loads((CHECKS / "baseline.json").read_text())
    assert set(baseline) == {*run.LISTS, *run.MEASURES}
    for name, files in baseline.items():
        if name != "calls":
            assert all(path.startswith(("NFL/", ".github/workflows/nfl-")) for path in files), name


def test_the_workflow_runs_every_check():
    text = (REPOSITORY / ".github" / "workflows" / "nfl-code-checks.yml").read_text()
    named = set(" ".join(re.findall(r"names: ([\w ]+)", text)).split()) | set(re.findall(r"checks/run\.py (\w+)$", text, re.M))
    assert named - {"selftest"} == {*run.LISTS, *run.MEASURES}
    assert "selftest" in named
