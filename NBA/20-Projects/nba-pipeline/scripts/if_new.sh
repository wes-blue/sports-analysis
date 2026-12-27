#!/usr/bin/env bash
# May this start stop early when the source has nothing new? Used by .github/workflows/nba-daily.yml.
#
# Only when no alert is open and the last run succeeded. Otherwise this start does the full update, which repeats
# whatever a held, failed or cancelled run left undone. Needs: GH_TOKEN, GH_REPO. Prints if_new=true or if_new=false.
set -uo pipefail

open="$(gh issue list --label nba-pipeline-alert --state open --author app/github-actions --json number --jq length)" || open=unknown
last="$(gh run list --workflow nba-daily.yml --branch main --status completed --limit 1 --json conclusion --jq '.[0].conclusion')" || last=unknown
echo "Open alerts: $open. Last run: $last." >&2
[[ "$open" == 0 && "$last" == success ]] && echo if_new=true || echo if_new=false
