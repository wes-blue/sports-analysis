"""Rule-based checks of the NBA code, without AI: the same files always give the same report.

    python check.py                  all findings
    python check.py --base DIR       also which of them are new, compared with the checkout of another commit in DIR

Five tools look at the files that git knows, and only at those of the NBA:

    gitleaks     passwords and keys, in all commits
    zizmor       the security of the workflows
    actionlint   the workflows, and with ShellCheck the shell code inside them
    ShellCheck   the shell scripts
    ruff         the Python code

"switched off" lists the comments and files that silence one of them, so that nobody can do that unnoticed.

The report goes to the screen, and on GitHub to the summary of the run. A finding never fails the run. A tool that does
not work does (exit code 1): otherwise a broken check would look like a clean one. Nothing is ever changed.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from typing import NamedTuple

HERE = Path(__file__).resolve().parent
NBA, WORKFLOWS = "NBA", ".github/workflows/nba-*.y*ml"
DATA = "NBA/20-Projects/nba-pipeline/data"          # published by the daily update, not written by anybody
SHOWN = 100                                         # findings in the summary: GitHub refuses very long ones
RULES = ("check.py", "requirements.txt", "ruff.toml")
# Written so that the search does not find itself
SILENCERS = r"#[ ]*(ruff:[ ]*|flake8:[ ]*)?no[q]a|shellcheck[ ]+disabl[e]|zizmor:[ ]*ignor[e]|gitleaks:allo[w]"
SILENCING_FILES = (".gitleaks.toml", ".gitleaksignore", ".github/actionlint.yaml", ".github/actionlint.yml")


class Finding(NamedTuple):
    tool: str
    file: str
    line: int
    rule: str
    text: str
    place: str      # what stays the same when lines above are added: the line itself, or the commit


class Broken(Exception):
    """A tool did not do its work."""


def run(root: Path, command: list[str], fine: tuple[int, ...], quiet: bool = False) -> str:
    """What the tool prints. It gets no token and no settings from outside, so that nothing else changes its answer.
    `quiet`: the tool reports trouble only as a message and ends as if all were well, so any message is trouble."""
    outside = {name: os.environ[name] for name in ("PATH", "HOME") if name in os.environ}
    try:
        done = subprocess.run(command, cwd=root, env=outside | {"LC_ALL": "C.UTF-8", "TZ": "UTC"}, capture_output=True, text=True, encoding="utf-8", timeout=600)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise Broken(f"{command[0]}: {error}") from error
    if done.returncode not in fine or (quiet and done.stderr.strip()):
        raise Broken(f"{command[0]} ended with code {done.returncode}: {(done.stderr or done.stdout).strip()[-600:]}")
    return done.stdout


def files(root: Path, *patterns: str) -> list[str]:
    return sorted(filter(None, run(root, ["git", "ls-files", "-z", "--", *patterns], (0,)).split("\0")))


def line_of(root: Path, file: str, line: int) -> str:
    lines = (root / file).read_text(encoding="utf-8", errors="replace").splitlines()
    return lines[line - 1].strip() if 0 < line <= len(lines) else ""


def ruff(root: Path) -> list[Finding]:
    if not (names := files(root, f"{NBA}/*.py")):
        return []
    out = run(root, ["ruff", "check", "--no-cache", "--no-fix", "--config", str(HERE / "ruff.toml"), "--output-format", "json", "--", *names], (0, 1))
    return [Finding("ruff", file := Path(f["filename"]).resolve().relative_to(root).as_posix(), line := f["location"]["row"], f["code"] or "syntax", f["message"], line_of(root, file, line))
            for f in json.loads(out)]


def shellcheck(root: Path) -> list[Finding]:
    if not (names := files(root, f"{NBA}/*.sh")):
        return []
    out = run(root, ["shellcheck", "--norc", "--format", "json1", "--", *names], (0, 1))
    return [Finding("ShellCheck", f["file"], f["line"], f"SC{f['code']}", f["message"], line_of(root, f["file"], f["line"])) for f in json.loads(out)["comments"]]


def actionlint(root: Path) -> list[Finding]:
    if not (names := files(root, WORKFLOWS)):
        return []
    out = run(root, ["actionlint", "-no-color", "-shellcheck", "shellcheck", "-pyflakes", "", "-format", "{{json .}}", *names], (0, 1))
    # For shell code it names the first line of the whole block, so the message has to tell two findings apart
    return [Finding("actionlint", f["filepath"], f["line"], f["kind"], f["message"], line_of(root, f["filepath"], f["line"]) + re.sub(r"\d+:\d+", "", f["message"])) for f in json.loads(out)]


def zizmor(root: Path) -> list[Finding]:
    if not (names := files(root, WORKFLOWS)):
        return []
    found = []
    for result in json.loads(run(root, ["zizmor", "--offline", "--no-config", "--no-exit-codes", "--strict-collection", "--quiet", "--format", "sarif", "--", *names], (0,)))["runs"][0]["results"]:
        where = result["locations"][0]["physicalLocation"]
        file, line = where["artifactLocation"]["uri"].removeprefix("file://"), where["region"]["startLine"]
        file = Path(root, file).resolve().relative_to(root).as_posix()
        found.append(Finding("zizmor", file, line, result["ruleId"].removeprefix("zizmor/"), result["message"]["text"], line_of(root, file, line)))
    return found


def gitleaks(root: Path) -> list[Finding]:
    """In the history, because a key that was committed once stays public. The report never holds the key or who made the commit.
    Side branches and the edits of a merge count too."""
    if run(root, ["git", "rev-parse", "--is-shallow-repository"], (0,)).strip() != "false":
        raise Broken("this checkout does not hold all commits")
    with tempfile.TemporaryDirectory() as folder:
        report = Path(folder, "report.json")
        run(root, ["gitleaks", "git", "--no-banner", "--no-color", "--log-level", "error", "--redact", "--ignore-gitleaks-allow", "--exit-code", "0", "--report-format", "json", "--report-path", str(report),
                   f"--log-opts=--full-history --diff-merges=remerge HEAD -- {NBA} {WORKFLOWS} :(exclude){DATA}", "."], (0,), quiet=True)
        found = json.loads(report.read_text(encoding="utf-8"))
    return [Finding("gitleaks", f["File"], f["StartLine"], f["RuleID"], f"{f['Description']} (commit {f['Commit'][:7]})", f["Commit"]) for f in found]


def switched_off(root: Path) -> list[Finding]:
    found = [Finding("switched off", name, 1, "file", "This file changes what a tool reports", "") for name in files(root, *SILENCING_FILES)]
    for hit in run(root, ["git", "grep", "-nIzE", "--ignore-case", SILENCERS, "--", NBA, WORKFLOWS, f":(exclude){DATA}"], (0, 1)).splitlines():
        file, line, text = hit.split("\0", 2)
        found.append(Finding("switched off", file, int(line), "comment", re.search(f"({SILENCERS}).*", text, re.IGNORECASE)[0], text.strip()))
    return found


# What matters most comes first, because a long list is cut
TOOLS: dict[str, tuple[Callable[[Path], list[Finding]], str]] = {
    "gitleaks": (gitleaks, "passwords and keys, in all commits"), "zizmor": (zizmor, "security of the workflows"), "actionlint": (actionlint, "workflows"),
    "switched off": (switched_off, "comments and files that silence a rule"), "ShellCheck": (shellcheck, "shell scripts"), "ruff": (ruff, "Python code")}


def look(root: Path) -> tuple[list[Finding], dict[str, str]]:
    """All findings in a fixed order, and the tools that did not work."""
    found, broken = [], {}
    for name, (tool, _) in TOOLS.items():
        try:
            found += sorted(tool(root))
        except (Broken, ValueError, KeyError, IndexError, TypeError, OSError) as error:
            broken[name] = f"{type(error).__name__}: {error}" if not isinstance(error, Broken) else str(error)
    return found, broken


def new_ones(found: list[Finding], before: list[Finding]) -> list[Finding]:
    """Those that were not there before. A finding that only moved to another line is not new."""
    known, new = Counter((f.tool, f.file, f.rule, f.place) for f in before), []
    for f in found:
        key = (f.tool, f.file, f.rule, f.place)
        if known[key]:
            known[key] -= 1
        else:
            new.append(f)
    return new


def cell(text: str) -> str:
    """Text from a tool, harmless in a table: no links, no pictures, no page code."""
    return re.sub(r"[&|`<>\[\]*_@#\\]", lambda sign: f"&#{ord(sign[0])};", " ".join(text.split())[:300])


def table(found: list[Finding]) -> list[str]:
    rows = [f"| {f.tool} | {cell(f.file)}:{f.line} | {cell(f.rule)} | {cell(f.text)} |" for f in found[:SHOWN]]
    more = [f"\n{len(found) - SHOWN} more are not shown."] if len(found) > SHOWN else []
    return ["", "| Tool | Place | Rule | What it says |", "|---|---|---|---|", *rows, *more, ""]


def report(found: list[Finding], new: list[Finding] | None, broken: dict[str, str], notes: list[str]) -> str:
    if broken:
        top = f"**{len(broken)} of {len(TOOLS)} checks did not work:** {', '.join(broken)}. Their results are missing below."
    elif new is None:
        top = f"**{len(found)} findings.** There is no earlier state to compare with."
    else:
        top = "**Nothing new.** This pull request adds no finding." if not new else f"**{len(new)} new.** This pull request adds {'this finding' if len(new) == 1 else 'these findings'}."
    lines = ["# Code checks", "", top, *(f"\n{note}" for note in notes), "", "| Tool | Looks at | Findings | New |", "|---|---|---|---|"]
    for name, (_, about) in TOOLS.items():
        count = "did not work" if name in broken else sum(f.tool == name for f in found)
        lines.append(f"| {name} | {about} | {count} | {'–' if new is None or name in broken else sum(f.tool == name for f in new)} |")
    lines += [f"\n{name}: {cell(why)}" for name, why in broken.items()]
    if new:
        lines += ["", "## New", *table(new)]
    if found:
        lines += ["", f"<details><summary>All {len(found)} findings</summary>", "", *table(found), "</details>"]
    return "\n".join([*lines, "", "A finding is a hint from a fixed rule, not always a mistake. It blocks nothing. Guide: `NBA/20-Projects/nba-checks/README.md`", ""])


def contents(file: Path) -> bytes | None:
    return file.read_bytes() if file.is_file() else None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Rule-based checks of the NBA code")
    parser.add_argument("--root", type=Path, default=HERE.parents[2], help="the checkout to look at (default: this one)")
    parser.add_argument("--base", type=Path, help="a checkout of the commit to compare with")
    args = parser.parse_args(argv)

    found, broken = look(args.root.resolve())
    new, notes = None, []
    if args.base:
        before, broken_before = look(args.base.resolve())
        new = new_ones(found, before)
        # Not a failure: otherwise the pull request that repairs the earlier state could never be green
        notes += [f"{name} did not work on the earlier state, so all its findings count as new." for name in broken_before if name not in broken]
        if changed := [name for name in RULES if contents(args.base / HERE.relative_to(HERE.parents[2]) / name) != contents(HERE / name)]:
            notes.append(f"**This pull request changes the checks themselves** ({', '.join(changed)}). Both sides were compared with the new ones, so look at that change too.")
    text = report(found, new, broken, notes)
    print(text)
    if summary := os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(summary, "a", encoding="utf-8") as out:
            out.write(text)
    return 1 if broken else 0


if __name__ == "__main__":
    sys.exit(main())
