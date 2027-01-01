# NBA checks

Five tools look at the NBA code with fixed rules, without AI: the same files always give the same report. They run on GitHub on every pull request that touches the NBA ([`nba-checks.yml`](../../../.github/workflows/nba-checks.yml)), report, and block nothing.

| Tool | Looks at | Version stands in |
|---|---|---|
| [ruff](https://docs.astral.sh/ruff/) | The Python code: likely mistakes, leftovers, security | `requirements.txt`, rules in `ruff.toml` |
| [ShellCheck](https://www.shellcheck.net/) | The shell scripts | `requirements.txt` |
| [actionlint](https://github.com/rhysd/actionlint) | The workflows, and the shell code inside them | `nba-checks.yml` |
| [zizmor](https://docs.zizmor.sh/) | The security of the workflows | `requirements.txt` |
| [gitleaks](https://github.com/gitleaks/gitleaks) | Passwords and keys, in all commits | `nba-checks.yml` |

## Read the report

Open the pull request, **Checks**, **nba-checks**, **Summary**. "New" counts only what this pull request adds. If the same line stands in a file several times, the report may point at an older one. A finding is a hint, not always a mistake.

"Switched off" lists comments and files that silence a rule, so that this cannot happen unnoticed. The report also says when a pull request changes the checks themselves.

The run is green also with findings. It is red only when a tool did not work, because a broken check must not look like a clean one.

## Change something

- **A rule:** edit `ruff.toml`. Keep the reason next to every rule that is switched off.
- **A version:** edit it where the table says. A new version can have new rules, so the numbers may jump without a change of the code.

`check.py` runs the tools and writes the report. Its tests plant mistakes and look whether each tool finds them. Nothing here changes any code.
