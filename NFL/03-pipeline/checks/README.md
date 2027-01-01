# Code checks

These checks read the code of the NFL project with fixed rules. There is no AI in them: the same code and the same rules always give the same result. GitHub runs them on every pull request that touches the NFL project (workflow **nfl-code-checks**).

## What is checked

| Check | Tool | Looks for |
|---|---|---|
| `ruff` | Ruff | Python bugs, code that an older Python refuses, unsafe calls, slow loops, functions that are too complicated |
| `mypy` | mypy | Values of the wrong type |
| `actionlint` | actionlint with ShellCheck | Mistakes in the workflows and in the scripts inside them |
| `zizmor` | zizmor | Workflows that an outsider could misuse |
| `eslint` | ESLint | Mistakes in scripts for Google Sheets (`*.gs`) |
| `powerquery` | Microsoft's Power Query parser | Queries that Excel could not read |
| `gitleaks` | Gitleaks | Passwords and keys, in all earlier versions too |
| `semgrep` | Semgrep | The rules of this project, in `semgrep.yml` |
| `codeql` | CodeQL | Unsafe paths that data can take through the code; runs only on GitHub |
| `coverage` | coverage.py | Files of which the tests reach a smaller part than before |
| `calls` | Python's own profiler | Building the workbook takes over 10% more function calls than before |

## When a check is red

1. Open the red check. Each line gives the file, the line, the rule and what is wrong.
2. Correct the code. That is nearly always the answer.
3. If the rule is wrong about this line, accept it: run `python checks/run.py --update-baseline NAME` and commit `baseline.json`. The change to that file shows in the pull request what was accepted.

"could not run" means that a tool did not work. It never means that the code is fine.

## Only new findings count

`baseline.json` holds what the tools found on the day they were introduced. A finding is known by its file, its rule and the text of its line, so moving a line changes nothing. Whoever changes a line that has an old finding has to correct it.

For `coverage` the baseline is a percentage for each file; a new file needs 80%. Tests that need LibreOffice are left out of this measurement, so that the result is the same on every computer. For `calls` it is a number of function calls. That is not a time, because a time differs on every run.

## Running them on a computer

This needs Python 3.13, Node 22 or later and Go. From `NFL/03-pipeline`:

```
python checks/run.py install
python checks/run.py
python checks/run.py selftest
```

`selftest` plants one mistake after another in a copy of the code and confirms that the right check reports it.

## Changing a version

Every tool has an exact version: `requirements.txt` (with checksums), `package.json` and `package-lock.json`, `GO_TOOLS` in `run.py`, and the CodeQL lines in the workflow. Nothing updates by itself. After a change of version, run the checks and look at what is new before updating the baseline.
