"""Rule-based code checks for the NFL project: the same input and the same rules always give the same result.

    python checks/run.py install                    install the pinned tools in NFL/.work/checks/ (git ignores that folder)
    python checks/run.py                            run every check that needs no GitHub service
    python checks/run.py ruff mypy                  run only these
    python checks/run.py --update-baseline ruff     accept what this check finds now
    python checks/run.py selftest                   plant one mistake per rule set in a copy; every check must turn red

A finding is known by its file, its rule and the text of its line, not by the line number. ``baseline.json`` holds the findings
that existed when the checks were introduced; only a finding that is not in it makes a check fail. See ``README.md``.
"""

from __future__ import annotations

import argparse
import cProfile
import hashlib
import importlib
import json
import os
import pstats
import re
import shutil
import subprocess
import sys
import tempfile
from collections import Counter
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, NamedTuple

HERE = Path(__file__).resolve().parent
REPOSITORY = HERE.parents[2]
KIT = REPOSITORY / "NFL" / ".work" / "checks"
BASELINE = HERE / "baseline.json"
BIN = "Scripts" if os.name == "nt" else "bin"
PYTHON = KIT / "py" / BIN / "python"
GO_TOOLS = ("github.com/rhysd/actionlint/cmd/actionlint@v1.7.12", "github.com/zricethezav/gitleaks/v8@v8.30.1")
PIPELINE = "NFL/03-pipeline"
HEADROOM = 1.10                                  # the call count may grow by a tenth before the check fails
NEW_FILE = 80                                    # percent of its lines that the tests must reach in a file without a baseline


class CheckError(Exception):
    """A tool could not do its work. That is never the same as "nothing found"."""


class Finding(NamedTuple):
    path: str                                    # from the top of the repository, with /
    line: int
    rule: str
    message: str
    key: str = ""                                # instead of the text of the line, where a tool has a better one


def tool(name: str) -> str:
    folder = KIT / "go" if name in ("actionlint", "gitleaks") else KIT / "py" / BIN
    found = shutil.which(name, path=str(folder))
    if not found:
        raise CheckError(f"{name} is not installed; run: python checks/run.py install")
    return found


def call(command: list[str], folder: Path, good: tuple[int, ...] = (0, 1), **env: str) -> str:
    settings = {**os.environ, "PYTHONHASHSEED": "0", "PYTHONDONTWRITEBYTECODE": "1", "NO_COLOR": "1", **env}
    done = subprocess.run(command, cwd=folder, env=settings, capture_output=True, text=True, encoding="utf-8", check=False)
    if done.returncode not in good:
        raise CheckError(f"{Path(command[0]).name} ended with code {done.returncode}:\n{(done.stderr or done.stdout)[-1500:]}")
    return done.stdout


def inside(root: Path, path: str, start: Path) -> str:
    return (start / path).resolve().relative_to(root.resolve()).as_posix()


def workflows(root: Path) -> list[str]:
    return sorted(p.relative_to(root).as_posix() for p in (root / ".github" / "workflows").glob("nfl-*.yml"))


# ---- the checks: each returns what its tool finds -------------------------------------------------

def ruff(root: Path) -> list[Finding]:
    text = call([tool("ruff"), "check", "--no-cache", "--config", str(HERE / "ruff.toml"), "--output-format", "json",
                 PIPELINE, "NFL/maintainer/plan"], root)
    return [Finding(inside(root, f["filename"], root), f["location"]["row"], f["code"] or "syntax", f["message"]) for f in json.loads(text)]


def mypy(root: Path) -> list[Finding]:
    folder = root / PIPELINE
    text = call([tool("mypy"), "--config-file", str(HERE / "mypy.ini"), "--cache-dir", os.devnull, "--output", "json", "nflpipe", "tools", "checks/run.py"],
                folder, good=(0, 1, 2))
    lines = [json.loads(line) for line in text.splitlines() if line.startswith("{")]
    if not lines and "Success" not in text:
        raise CheckError(f"mypy gave no result: {text[-500:]}")
    return [Finding(inside(root, f["file"], folder), f["line"], f["code"] or "error", f["message"]) for f in lines if f["severity"] == "error"]


def actionlint(root: Path) -> list[Finding]:
    text = call([tool("actionlint"), "-shellcheck", tool("shellcheck"), "-pyflakes=", "-format", "{{json .}}", *workflows(root)], root)
    found = []
    for f in json.loads(text) or []:
        code = re.search(r"\bSC\d+", f["message"])
        found.append(Finding(f["filepath"].replace("\\", "/"), f["line"], code[0] if code else f["kind"], f["message"]))
    return found


def zizmor(root: Path) -> list[Finding]:
    text = call([tool("zizmor"), "--offline", "--no-config", "--no-exit-codes", "--format", "json", *workflows(root)], root)
    found = []
    for f in json.loads(text):
        spot = next(s for s in f["locations"] if s["symbolic"]["kind"] == "Primary")
        path = next(iter(spot["symbolic"]["key"].values()))["verbatim_path"]
        found.append(Finding(inside(root, path, root), spot["concrete"]["location"]["start_point"]["row"] + 1, f["ident"], f["desc"]))
    return found


def node(script: str) -> str:
    path = KIT / "node" / "node_modules" / script
    if not path.is_file():
        raise CheckError("the Node tools are not installed; run: python checks/run.py install")
    return str(path)


def eslint(root: Path) -> list[Finding]:
    scripts = sorted(p.relative_to(root / PIPELINE).as_posix() for p in (root / PIPELINE / "nflpipe").glob("*.gs"))
    if not scripts:
        return []
    text = call(["node", node("eslint/bin/eslint.js"), "--config", str(HERE / "eslint.config.mjs"), "--no-inline-config", "--format", "json",
                 *scripts], root / PIPELINE)
    return [Finding(inside(root, f["filePath"], root), m["line"], m["ruleId"] or "syntax", m["message"]) for f in json.loads(text) for m in f["messages"]]


def powerquery(root: Path) -> list[Finding]:
    files = sorted(p.relative_to(root).as_posix() for p in (root / PIPELINE / "nflpipe" / "pq").rglob("*.m"))
    parser = Path(node("@microsoft/powerquery-parser/package.json")).parent
    text = call(["node", str(HERE / "parse_m.js"), str(parser), *files], root)
    result = json.loads(text)
    if result["files"] != len(files) or not files:
        raise CheckError(f"read {result['files']} of {len(files)} Power Query files")
    return [Finding(f["path"], f["line"], "not-valid-m", f["message"]) for f in result["errors"]]


def gitleaks(root: Path) -> list[Finding]:
    with tempfile.TemporaryDirectory() as folder:
        report = Path(folder) / "report.json"
        call([tool("gitleaks"), "git", "--no-banner", "--redact=100", "--config", str(HERE / "gitleaks.toml"), "--report-format", "json",
              "--report-path", str(report), "--log-opts=HEAD -- NFL .github README.md .claude", str(root)], root)
        found = json.loads(report.read_text(encoding="utf-8"))
    return [Finding(f["File"], f["StartLine"], f["RuleID"], f"{f['Description']} In commit {f['Commit'][:7]}.", f["Fingerprint"]) for f in found]


def semgrep(root: Path) -> list[Finding]:
    text = call([tool("semgrep"), "scan", "--config", str(HERE / "semgrep.yml"), "--metrics=off", "--disable-version-check", "--no-git-ignore",
                 "--disable-nosem", "--json", "--quiet", f"{PIPELINE}/nflpipe", f"{PIPELINE}/tools"], root, PATH=os.pathsep.join([str(KIT / "py" / BIN), os.environ["PATH"]]))
    result = json.loads(text)
    if result["errors"]:
        raise CheckError(f"semgrep: {json.dumps(result['errors'])[:1500]}")
    return [Finding(inside(root, f["path"], root), f["start"]["line"], f["check_id"].rsplit(".", 1)[-1], f["extra"]["message"]) for f in result["results"]]


def codeql(root: Path) -> list[Finding]:
    """GitHub runs CodeQL (see the workflow); this reads the files it leaves in NFL/.work/codeql/."""
    files = sorted((root / "NFL" / ".work" / "codeql").glob("*.sarif"))
    if not files:
        raise CheckError("no CodeQL result: only the GitHub workflow makes one")
    return [f for file in files for f in read_sarif(json.loads(file.read_text(encoding="utf-8")))]


def read_sarif(report: dict[str, Any]) -> list[Finding]:
    found = []
    for run in report["runs"]:
        for f in run.get("results", []):
            spot = f["locations"][0]["physicalLocation"]
            found.append(Finding(spot["artifactLocation"]["uri"], spot.get("region", {}).get("startLine", 1), f["ruleId"], f["message"]["text"]))
    return found


LISTS: dict[str, Callable[[Path], list[Finding]]] = {f.__name__: f for f in (ruff, mypy, actionlint, zizmor, eslint, powerquery, gitleaks, semgrep, codeql)}


# ---- comparing with the baseline ------------------------------------------------------------------

def name_of(finding: Finding, root: Path) -> str:
    text = finding.key
    if not text:
        path = root / finding.path
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines() if path.is_file() else []
        text = lines[finding.line - 1].strip() if 0 < finding.line <= len(lines) else ""
    return f"{finding.rule} {hashlib.sha256(text.encode()).hexdigest()[:12]}"


def compare(findings: list[Finding], known: dict[str, dict[str, int]], root: Path) -> tuple[list[Finding], int]:
    """The findings that the baseline does not hold, and the number that the baseline holds but that are gone."""
    left = Counter({(path, name): n for path, names in known.items() for name, n in names.items()})
    new = []
    for f in sorted(findings):
        place = (f.path, name_of(f, root))
        if left[place] > 0:
            left[place] -= 1
        else:
            new.append(f)
    return new, sum(left.values())


def as_baseline(findings: list[Finding], root: Path) -> dict[str, dict[str, int]]:
    table: dict[str, Counter[str]] = {}
    for f in findings:
        table.setdefault(f.path, Counter())[name_of(f, root)] += 1
    return {path: dict(sorted(names.items())) for path, names in sorted(table.items())}


# ---- the two checks that measure ------------------------------------------------------------------

def test_groups(root: Path) -> list[str]:
    """The groups of the test workflow, so that there is one list. Without groups there, every test file."""
    text = (root / ".github" / "workflows" / "nfl-pipeline-ci.yml").read_text(encoding="utf-8")
    return re.findall(r'- \{ group: [^,]+, files: "([^"]+)" \}', text) or ["tests/test_*.py"]


def portions(groups: list[str], folder: Path) -> list[list[str]]:
    """What one process tests at a time: one file where a group names several. The slow groups stand last in the list, so they go first."""
    result = []
    for group in reversed(groups):
        first, *others = group.split()
        files = sorted(p.relative_to(folder).as_posix() for p in folder.glob(first)) if "*" in first and not first.startswith("--") else []
        left_out = {w.removeprefix("--deselect=") for w in others}
        result += [[file] for file in files if file not in left_out] or [[first, *others]]
    return result


def coverage(root: Path) -> dict[str, int]:
    """For each file, the percentage of its lines that the tests reach, without the decimals."""
    folder, data = root / PIPELINE, KIT / "coverage"
    shutil.rmtree(data, ignore_errors=True)
    data.mkdir(parents=True)
    env = {"COVERAGE_FILE": str(data / "data"), "COVERAGE_RCFILE": str(HERE / "coverage.ini"), "COVERAGE_CORE": "sysmon",
           "PYTHONPATH": str(HERE)}
    program = [str(PYTHON), "-m", "coverage"]

    def one(words: list[str]) -> None:
        call([*program, "run", "-m", "pytest", "-q", "-p", "no:cacheprovider", "-p", "without_office", *words], folder, good=(0,), **env)

    with ThreadPoolExecutor(max_workers=min(4, os.cpu_count() or 1)) as pool:
        list(pool.map(one, portions(test_groups(root), folder)))
    call([*program, "combine"], folder, good=(0,), **env)
    report = json.loads(call([*program, "json", "-q", "-o", "-"], folder, good=(0,), **env))
    return {inside(root, path, folder): int(f["summary"]["percent_covered"]) for path, f in sorted(report["files"].items())}


def judge_coverage(now: dict[str, int], known: dict[str, int]) -> list[str]:
    return [f"{path}: the tests reach {percent}% of the lines; at least {known.get(path, NEW_FILE)}% is needed"
            for path, percent in now.items() if percent < known.get(path, NEW_FILE)]


def calls(root: Path) -> int:
    """How many function calls it takes to build the workbook without data. Unlike a time, this is the same on every computer."""
    return int(call([str(PYTHON), str(HERE / "run.py"), "count-calls", str(root / PIPELINE)], root / PIPELINE, good=(0,)).split()[-1])


def count_calls(folder: Path) -> int:
    sys.path.insert(0, str(folder))
    from nflpipe import refresh_workbook
    build: Callable[[Path], Any] = refresh_workbook.build
    if (folder / "nflpipe" / "one_workbook.py").is_file():
        one = importlib.import_module("nflpipe.one_workbook")

        def build(out: Path) -> Any:
            return one.build(out, None, folder.parent / "02-config")
    with tempfile.TemporaryDirectory() as out:
        profile = cProfile.Profile()
        profile.runcall(build, Path(out) / "x.xlsx")
    stats: Any = pstats.Stats(profile)
    return stats.total_calls


def judge_calls(now: int, known: int) -> list[str]:
    if now <= known * HEADROOM:
        return []
    return [f"building the workbook takes {now / known:.0%} of the function calls in the baseline; at most {HEADROOM:.0%} is allowed"]


# ---- running --------------------------------------------------------------------------------------

MEASURES = ("coverage", "calls")
LOCAL = [n for n in LISTS if n != "codeql"] + ["calls", "coverage"]


def check(name: str, root: Path, baseline: dict[str, Any], update: bool) -> tuple[bool, list[str]]:
    """Whether the check passes, and the lines to print."""
    if name in LISTS:
        findings = LISTS[name](root)
        if update:
            baseline[name] = as_baseline(findings, root)
            return True, [f"baseline: {len(findings)} findings"]
        new, gone = compare(findings, baseline.get(name, {}), root)
        lines = [f"{f.path}:{f.line}: {f.rule}: {f.message}" for f in new]
        return not new, [*lines, f"{len(new)} new, {len(findings) - len(new)} known, {gone} of the baseline gone"]
    now: Any = coverage(root) if name == "coverage" else calls(root)
    if update:
        baseline[name] = now
        return True, ["baseline: written"]
    if name not in baseline:
        raise CheckError(f"no baseline for {name}")
    lines = judge_coverage(now, baseline[name]) if name == "coverage" else judge_calls(now, baseline[name])
    return not lines, [*lines, f"{len(now)} files" if name == "coverage" else f"{now / baseline[name]:.0%} of the calls in the baseline"]


def install(kits: list[str]) -> None:
    KIT.mkdir(parents=True, exist_ok=True)
    if "py" in kits:
        subprocess.run([sys.executable, "-m", "venv", str(KIT / "py")], check=True)
        pip = [str(PYTHON), "-m", "pip", "install", "--quiet", "--disable-pip-version-check"]
        subprocess.run([*pip, "--require-hashes", "-r", str(HERE / "requirements.txt")], check=True)
        subprocess.run([*pip, "-r", str(HERE.parent / "requirements-dev.txt")], check=True)
    if "node" in kits:
        (KIT / "node").mkdir(exist_ok=True)
        for name in ("package.json", "package-lock.json"):
            shutil.copy(HERE / name, KIT / "node" / name)
        subprocess.run([shutil.which("npm") or "npm", "ci", "--ignore-scripts", "--no-audit", "--no-fund", "--silent"], cwd=KIT / "node", check=True)
    if "go" in kits:
        for address in GO_TOOLS:
            subprocess.run(["go", "install", address], env={**os.environ, "GOBIN": str(KIT / "go")}, check=True)


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Rule-based code checks for the NFL project.")
    parser.add_argument("names", nargs="*", help=f"install [py node go], selftest, or any of: {' '.join([*LISTS, *MEASURES])}")
    parser.add_argument("--update-baseline", action="store_true", help="accept what these checks find now")
    args = parser.parse_args(argv)
    names = args.names or LOCAL
    if names[0] == "install":
        install(names[1:] or ["py", "node", "go"])
        return 0
    if names[0] == "count-calls":
        print(count_calls(Path(names[1])))
        return 0
    if names[0] == "selftest":
        from selftest import selftest
        return selftest()
    unknown = [n for n in names if n not in LISTS and n not in MEASURES]
    if unknown:
        parser.error(f"unknown check: {' '.join(unknown)}")
    baseline = json.loads(BASELINE.read_text(encoding="utf-8")) if BASELINE.is_file() else {}
    passed = True
    for name in names:
        try:
            good, lines = check(name, REPOSITORY, baseline, args.update_baseline)
        except CheckError as problem:
            good, lines = False, [f"could not run: {problem}"]
        passed = passed and good
        print(f"{'PASS' if good else 'FAIL'}  {name}", *[f"      {line}" for line in lines], sep="\n", flush=True)
    if args.update_baseline and passed:
        BASELINE.write_text(json.dumps(baseline, indent=1, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
