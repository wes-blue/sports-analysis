#!/usr/bin/env bash
# Open, update or close the one alert issue. Used by .github/workflows/nba-daily.yml.
#
# Needs: CODE (exit code of the update), JOB_STATUS, LOG (its output), RUN_URL, GUIDE_URL, GH_TOKEN, GH_REPO.
# The same problem is reported once, not at every run. The issue closes when a run finds no problem.
set -euo pipefail

label=nba-pipeline-alert
touch "$LOG"
all="$(grep -vE '^(PASS|NOTE|Changed files|Published data|Nothing new|Dry run)' "$LOG" | tr -d '`' | cut -c1-400 || true)"
details="$(head -n 120 <<< "$all")"

if grep -q '^SETTINGS' "$LOG"; then
  state="**A settings file has a mistake.** The published files are unchanged."
elif [[ "$CODE" == 4 ]]; then
  state="**The update was held.** The published files are unchanged."
elif [[ "$CODE" != 0 && "$CODE" != 3 ]]; then
  state="**The update failed.** The published files are unchanged."
  details="$(tail -n 60 <<< "$all")"       # the reason is at the end
elif [[ "$JOB_STATUS" != success ]]; then
  state="**The update was calculated, but a later step failed.** The new files may not be published."
elif grep -q '^ALERT' "$LOG"; then
  state="**The update went through, but someone should look at this.**"
else
  state=""
fi

# Only an issue opened by the workflow counts: anyone may open issues in a public repository.
issue="$(gh issue list --label "$label" --state open --author app/github-actions --json number --jq '.[0].number // empty')"

if [[ -z "$state" ]]; then
  if grep -q '^Nothing new at the source' "$LOG"; then
    exit 0                                 # this start stopped early and has checked nothing
  fi
  if [[ -n "$issue" ]]; then
    gh issue close "$issue" --comment "Solved. This run found no problem: $RUN_URL"
  fi
  exit 0
fi

last_report='[.body, (.comments[] | select(.author.login | IN("github-actions", "github-actions[bot]")) | .body)] | last'
# Compare everything, not only what is shown, without the name of the temporary folder.
mark="<!-- $(printf '%s\n%s' "$state" "$all" | sed 's#/tmp/nba-[A-Za-z0-9_]*#/tmp/nba#g' | sha256sum | cut -c1-16) -->"
body="$state

\`\`\`text
${details:-No details. See the log of the run.}
\`\`\`

What to do: $GUIDE_URL
Run: $RUN_URL
$mark"

if [[ -z "$issue" ]]; then
  gh label create "$label" --color B60205 --description "The NBA update needs attention" --force
  gh issue create --label "$label" --title "NBA update needs attention" --body "$body"
elif [[ "$(gh issue view "$issue" --json body,comments --jq "$last_report")" != *"$mark"* ]]; then
  gh issue comment "$issue" --body "$body"
else
  echo "Issue $issue already says this."
fi
