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
        self.assertEqual(check.new_ones(new * 3, new), new * 2)

    def test_a_tool_that_does_not_work_is_never_a_clean_result(self):
        def broken(root):
            raise check.Broken("no answer")
        with mock.patch.dict(check.TOOLS, {"zizmor": (broken, "security of the workflows")}):
            code, text = self.check()
        self.assertEqual(code, 1)
        self.assertIn("1 of 6 checks did not work", text)
        with self.assertRaises(check.Broken):
            check.run(self.root, ["git", "no-such-command"], (0,))
        with self.assertRaises(check.Broken):
            check.run(self.root, ["no-such-program"], (0,))

    def broken(self) -> list[str]:
        code, text = self.check("--base", str(self.base))
        names = list(check.look(self.root)[1])
        self.assertEqual(code, 1 if names else 0)
        self.assertEqual("did not work" in text, bool(names))
        return names

    def test_a_workflow_that_a_tool_cannot_read_is_trouble(self):
        """zizmor would leave it out and say that all is well, as long as it can read another one."""
        commit(self.root, {".github/workflows/nba-fine.yml": WORKFLOW})
        commit(self.root, {".github/workflows/nba-odd.yaml": WORKFLOW.replace("  one:\n", "  one:\n    name: 2027\n")})
        self.assertIn("zizmor", self.broken())
        subprocess.run(["git", "pull", "-q"], cwd=self.base, check=True)
        (self.root / ".github/workflows/nba-odd.yaml").unlink()
        commit(self.root, {"NBA/good.py": "print('repaired')\n"})
        code, text = self.check("--base", str(self.base))           # the pull request that repairs it
        self.assertEqual(code, 0)
        self.assertIn("zizmor did not work on the earlier state", text)

    def test_a_history_with_gaps_is_trouble(self):
        """gitleaks would say that it found nothing."""
        commit(self.root, BAD)
        subprocess.run(["git", "clone", "-q", "--depth=1", f"file://{self.root}", f"{self.root}-shallow"], check=True)
        self.assertIn("gitleaks", check.look(Path(f"{self.root}-shallow"))[1])
        name = subprocess.run(["git", "rev-parse", "HEAD:NBA/settings.txt"], cwd=self.root, check=True, capture_output=True, text=True).stdout.strip()
        (self.root / ".git/objects" / name[:2] / name[2:]).unlink()
        self.assertEqual(list(check.look(self.root)[1]), ["gitleaks"])

    def test_a_key_that_was_removed_again_is_found(self):
        """On a side branch, whose merge changes nothing."""
        git = ["git", "-c", "user.name=Somebody", "-c", "user.email=somebody@example.com"]
        main = subprocess.run(["git", "branch", "--show-current"], cwd=self.root, check=True, capture_output=True, text=True).stdout.strip()
        subprocess.run(["git", "checkout", "-q", "-b", "side"], cwd=self.root, check=True)
        commit(self.root, {"NBA/settings.txt": f"access = {MADE_UP}\n"})
        (self.root / "NBA/settings.txt").unlink()
        commit(self.root, {"other.txt": "x\n"})
        subprocess.run(["git", "checkout", "-q", main], cwd=self.root, check=True)
        commit(self.root, {"more.txt": "x\n"})
        subprocess.run([*git, "merge", "-q", "--no-edit", "side"], cwd=self.root, check=True)
        self.assertEqual([(f.tool, f.file) for f in check.look(self.root)[0]], [("gitleaks", "NBA/settings.txt")])

    def test_another_mistake_in_the_same_shell_block_is_new(self):
        text = WORKFLOW.replace("      - run: echo ${{ steps.nothing.outputs.value }}\n", "      - run: |\n          MISTAKE\n")
        commit(self.root, {".github/workflows/nba-planted.yml": text.replace("MISTAKE", "echo $HOME")})
        subprocess.run(["git", "pull", "-q"], cwd=self.base, check=True)
        commit(self.root, {".github/workflows/nba-planted.yml": text.replace("MISTAKE", 'read answer; echo "$answer"')})
        new = [f for f in check.new_ones(check.look(self.root)[0], check.look(self.base)[0]) if f.tool == "actionlint"]
        self.assertEqual(len(new), 1)
        self.assertIn("SC2162", new[0].text)

    def test_nobody_switches_a_rule_off_unnoticed(self):
        no, disable, allow = "no" + "qa", "dis" + "able", "al" + "low"          # in two parts, or this file would be listed itself
        quiet = {"NBA/bad.py": f"import os  # {no}: F401\n", "NBA/bad.sh": f"#!/usr/bin/env bash\n# shellcheck {disable}=SC2086\necho $1\n", ".gitleaksignore": "x\n",
                 "NBA/settings.txt": f"access = {MADE_UP} # gitleaks:{allow}\n"}
        commit(self.root, quiet)
        found = {(f.tool, f.file) for f in check.look(self.root)[0]}
        self.assertEqual(found, {("gitleaks", "NBA/settings.txt"), *(("switched off", name) for name in quiet)})
        self.assertIn(f"{no}: F401", {f.text.removeprefix("# ") for f in check.look(self.root)[0]})

    def test_changed_rules_are_named(self):
        self.assertIn("changes the checks themselves** (check.py, requirements.txt, ruff.toml)", self.check("--base", str(self.base))[1])

    def test_the_gravest_come_first_in_a_long_list(self):
        commit(self.root, BAD | {"NBA/many.py": "import os\n" * 150})
        text = self.check()[1]
        self.assertLess(text.index("| gitleaks | NBA/settings.txt"), text.index("| ruff | NBA/"))
        self.assertIn("more are not shown", text)

    def test_text_from_a_file_cannot_change_the_report(self):
        self.assertEqual(check.cell("a_b & [c]"), "a&#95;b &#38; &#91;c&#93;")
        self.assertNotRegex(check.cell("a|b\n[x](http://y) <img src=z> `c` @someone #1"), r"[|\n\[<`@]")


if __name__ == "__main__":
    unittest.main()
