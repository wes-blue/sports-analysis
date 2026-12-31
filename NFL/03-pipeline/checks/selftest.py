"""Proof that the checks work: ``python checks/run.py selftest``.

Copies the code to a temporary folder and compares each check there with a baseline of that copy. Unchanged, every check must
pass, twice with the same findings. Then one mistake at a time is planted, and the check that is responsible must report it.
"""

from __future__ import annotations

import shutil
import subprocess
import tempfile
from collections.abc import Callable
from pathlib import Path
from typing import NamedTuple

import run

CODE = f"{run.PIPELINE}/nflpipe/planted_mistake.py"
FLOW = ".github/workflows/nfl-planted.yml"
HEAD = "name: planted\non: push\npermissions: {}\njobs:\n  a:\n    runs-on: ubuntu-latest\n    steps:\n"
# Put together here, so that this file holds no text that looks like a secret.
SECRET = "ghp" + "_" + "9fK2xQ7bLm4Zt8Rw3Vc6Yh1Np5Sd0GjAe" + "TuX"


class Mistake(NamedTuple):
    check: str
    rule: str
    path: str
    text: str


MISTAKES = [
    Mistake("ruff", "invalid-syntax", CODE, "d = {'a': 1}\nx = f'{d['a']}'\n"),                         # Python 3.11 refuses this, 3.12 does not
    Mistake("ruff", "F821", CODE, "x = not_defined\n"),
    Mistake("ruff", "S307", CODE, "def f(x):\n    return eval(x)\n"),
    Mistake("mypy", "assignment", CODE, 'x: int = "text"\n'),
    Mistake("mypy", "attr-defined", CODE, 'x = "text".not_a_method()\n'),
    Mistake("actionlint", "expression", FLOW, HEAD + "      - run: echo\n        if: github.not_a_field\n"),
    Mistake("actionlint", "SC2086", FLOW, HEAD + "      - run: rm $FOLDER/x\n"),
    Mistake("zizmor", "unpinned-uses", FLOW, HEAD + "      - uses: someone/something@v1\n"),
    Mistake("zizmor", "template-injection", FLOW, HEAD + "      - run: echo ${{ github.head_ref }}\n"),
    Mistake("eslint", "no-undef", f"{run.PIPELINE}/nflpipe/google_sheet.gs", "\nfunction planted() { return notDefined + 1; }\n"),
    Mistake("powerquery", "not-valid-m", f"{run.PIPELINE}/nflpipe/pq/one/Planted.m", "let a = 1, in a"),
    Mistake("gitleaks", "github-pat", "NFL/planted.txt", f"token = {SECRET}\n"),
    Mistake("semgrep", "runs-text-as-code", CODE, "exec('x = 1')\n"),
    Mistake("semgrep", "runs-a-shell", CODE, "import subprocess\nsubprocess.run('ls', shell=True)\n"),
    Mistake("semgrep", "loads-objects-that-can-run-code", CODE, "import pickle\nx = pickle.loads(b'')\n"),
    Mistake("semgrep", "does-not-verify-the-server", CODE, "import ssl\nx = ssl._create_unverified_context()\n"),
    Mistake("semgrep", "unpacks-without-checking-the-paths", CODE, "import zipfile\nzipfile.ZipFile('x').extractall('y')\n"),
    Mistake("semgrep", "reads-from-a-work-branch", CODE, "x = 'https://raw.githubusercontent.com/wes-blue/sports-analysis/" + "agents/" + "some-name/NFL/'\n"),
    Mistake("semgrep", "needs-a-package", CODE, "import pandas\n"),
    Mistake("semgrep", "order-of-a-set", CODE, "x = [1]\nfor y in set(x):\n    print(y)\n"),
]


def commit(root: Path) -> None:
    git = ["git", "-c", "user.name=selftest", "-c", "user.email=selftest@example.invalid", "-c", "commit.gpgsign=false"]
    for words in (["init", "-q"], ["add", "-A", "-f"], ["commit", "-q", "--allow-empty", "-m", "copy"]):
        subprocess.run([*git, *words], cwd=root, check=True)


def copy(root: Path) -> None:
    skip = shutil.ignore_patterns("__pycache__", ".pytest_cache", "tests")
    shutil.copytree(run.REPOSITORY / run.PIPELINE, root / run.PIPELINE, ignore=skip)
    shutil.copytree(run.REPOSITORY / "NFL" / "maintainer" / "plan", root / "NFL" / "maintainer" / "plan", ignore=skip)
    (root / ".github" / "workflows").mkdir(parents=True)
    for name in run.workflows(run.REPOSITORY):
        shutil.copy(run.REPOSITORY / name, root / name)
    for name in ("README.md", ".claude/x"):                                  # gitleaks is asked for these paths
        (root / name).parent.mkdir(exist_ok=True)
        (root / name).write_text("x\n", encoding="utf-8")
    commit(root)


def selftest(say: Callable[[str], None] = print) -> int:
    bad = 0
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder).resolve()
        copy(root)
        known = {}
        for name in dict.fromkeys(m.check for m in MISTAKES):
            first, second = run.LISTS[name](root), run.LISTS[name](root)
            same = sorted(first) == sorted(second)
            bad += not same
            say(f"{'PASS' if same else 'FAIL'}  {name}: two runs give the same {len(first)} findings")
            known[name] = run.as_baseline(first, root)
        for m in MISTAKES:
            path = root / m.path
            before = path.read_bytes() if path.is_file() else None
            path.write_bytes((before or b"") + m.text.encode())
            if m.check == "gitleaks":
                commit(root)
            new, _gone = run.compare(run.LISTS[m.check](root), known[m.check], root)
            found = any(f.path == m.path and f.rule == m.rule for f in new)
            bad += not found
            say(f"{'PASS' if found else 'FAIL'}  {m.check}: reports {m.rule}" + ("" if found else f"; it reported {[(f.path, f.rule) for f in new]}"))
            if before is None:
                path.unlink()
            else:
                path.write_bytes(before)
    say(f"{bad} of the proofs failed" if bad else "every check finds its planted mistakes")
    return 1 if bad else 0
