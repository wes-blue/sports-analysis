"""The checks find what is planted for them, always say the same, and never hide a tool that does not work."""

import io
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import check

MADE_UP = "AKIA" + "Q3XW7LTZ" + "5MPN2RKB"          # looks like a key, belongs to nobody
WORKFLOW = """name: nba-planted
on: pull_request
jobs:
  one:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - run: echo ${{ github.event.pull_request.title }} $HOME
      - run: echo ${{ steps.nothing.outputs.value }}
"""
GOOD = {"NBA/good.py": "print('fine')\n", "NBA/good.sh": "#!/usr/bin/env bash\necho fine\n"}
BAD = {"NBA/bad.py": "import os\nprint(missing)\n", "NBA/bad.sh": "#!/usr/bin/env bash\necho $1\n", ".github/workflows/nba-planted.yml": WORKFLOW,
       "NBA/settings.txt": f"access = {MADE_UP}\n"}
ELSEWHERE = {"NFL/bad.py": "import os\n", "NFL/bad.sh": "echo $1\n", ".github/workflows/nfl-planted.yml": WORKFLOW, "NFL/settings.txt": f"access = {MADE_UP[::-1]} {MADE_UP}\n"}


def commit(root: Path, files: dict[str, str]) -> None:
    for name, text in files.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text, encoding="utf-8")
    for command in (["add", "-A"], ["-c", "user.name=Somebody", "-c", "user.email=somebody@example.com", "commit", "-q", "-m", "planted"]):
        subprocess.run(["git", *command], cwd=root, check=True)


class Checks(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root, self.base = Path(folder.name).resolve() / "head", Path(folder.name).resolve() / "base"
        self.root.mkdir()
        subprocess.run(["git", "init", "-q"], cwd=self.root, check=True)
        commit(self.root, GOOD | ELSEWHERE)
        subprocess.run(["git", "clone", "-q", str(self.root), str(self.base)], check=True)

    def check(self, *more: str) -> tuple[int, str]:
        with mock.patch.dict(os.environ), redirect_stdout(io.StringIO()) as out:
            os.environ.pop("GITHUB_STEP_SUMMARY", None)
            code = check.main(["--root", str(self.root), *more])
        return code, out.getvalue()

    def test_clean_files_have_no_findings_and_other_folders_do_not_count(self):
        self.assertEqual(check.look(self.root), ([], {}))

    def test_every_tool_finds_what_is_planted_for_it(self):
        commit(self.root, BAD)
        found, broken = check.look(self.root)
        self.assertEqual(broken, {})
        rules = {(f.tool, f.file, f.rule) for f in found}
        for wanted in (("ruff", "NBA/bad.py", "F401"), ("ruff", "NBA/bad.py", "F821"), ("ShellCheck", "NBA/bad.sh", "SC2086"), ("gitleaks", "NBA/settings.txt", "aws-access-token"),
                       ("actionlint", ".github/workflows/nba-planted.yml", "expression"), ("actionlint", ".github/workflows/nba-planted.yml", "shellcheck"),
                       ("zizmor", ".github/workflows/nba-planted.yml", "template-injection"), ("zizmor", ".github/workflows/nba-planted.yml", "unpinned-uses")):
            self.assertIn(wanted, rules)
        self.assertFalse([f for f in found if "NFL" in f.file or "nfl" in f.file])

    def test_the_report_is_the_same_every_time_and_keeps_secrets(self):
        commit(self.root, BAD)
        code, text = self.check("--base", str(self.base))
        self.assertEqual((code, text), self.check("--base", str(self.base)))
        self.assertEqual(code, 0)
        self.assertIn("## New", text)
        for hidden in (MADE_UP, MADE_UP[4:12], "Somebody", "somebody@example.com"):
            self.assertNotIn(hidden, text)

    def test_only_new_findings_are_new(self):
        commit(self.root, BAD)
        subprocess.run(["git", "pull", "-q"], cwd=self.base, check=True)
        self.assertIn("**Nothing new.**", self.check("--base", str(self.base))[1])
        commit(self.root, {"NBA/bad.py": "import sys\n\n\n" + BAD["NBA/bad.py"]})       # the old ones move down
        new = check.new_ones(check.look(self.root)[0], check.look(self.base)[0])
        self.assertEqual([(f.tool, f.file, f.line, f.rule) for f in new], [("ruff", "NBA/bad.py", 1, "F401")])

    def test_a_tool_that_does_not_work_is_never_a_clean_result(self):
        def broken(root):
            raise check.Broken("no answer")
        with mock.patch.dict(check.TOOLS, {"zizmor": (broken, "security of the workflows")}):
            code, text = self.check()
        self.assertEqual(code, 1)
        self.assertIn("1 of 5 checks did not work", text)
        with self.assertRaises(check.Broken):
            check.run(self.root, ["git", "no-such-command"], (0,))
        with self.assertRaises(check.Broken):
            check.run(self.root, ["no-such-program"], (0,))

    def test_text_from_a_file_cannot_change_the_report(self):
        self.assertEqual(check.cell("a_b & [c]"), "a&#95;b &#38; &#91;c&#93;")
        self.assertNotRegex(check.cell("a|b\n[x](http://y) <img src=z> `c` @someone #1"), r"[|\n\[<`@]")


if __name__ == "__main__":
    unittest.main()
