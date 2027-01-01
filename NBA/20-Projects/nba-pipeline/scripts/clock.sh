#!/usr/bin/env bash
# One tick of the clock: start the next one, then start the update if the source has new files.
# Used by .github/workflows/nba-clock.yml, after a wait of 30 minutes.
#
# Needs: GH_TOKEN, GH_REPO, GITHUB_RUN_ID, GITHUB_RUN_NUMBER, SETTINGS_URL.
# Times are read by jq, because "date -d" takes an empty text for midnight.
set -euo pipefail

label=nba-clock-alert
least=$(( 20 * 60 ))                       # seconds. A shorter wait means that the setting is missing.
quiet=$(( 5 * 60 ))                        # the source needs about 6 minutes for its files, at most 4 between two of them
most=8                                     # updates in 24 hours that the clock or a person started
sources="$(dirname "${BASH_SOURCE[0]}")/../data/sources.csv"

again() {                                  # GitHub fails now and then, and one failure would stop the clock
  local pause answer
  for pause in 10 30 60 0; do
    if answer="$(timeout 60 "$@")"; then   # gh prints an answer also when it fails: only the last one counts
      printf '%s\n' "$answer"
      return
    fi
    sleep "$pause"
  done
  return 1
}
say() { echo "$1" | tee -a "${GITHUB_STEP_SUMMARY:-/dev/null}"; }
open_issue() { again gh issue list --label "$label" --state open --author app/github-actions --json number --jq '.[0].number // empty'; }

began="$(again gh api "repos/$GH_REPO/actions/runs/$GITHUB_RUN_ID" --jq '.run_started_at | fromdateiso8601')"
waited=$(( $(date +%s) - began ))
say "Waited $(( waited / 60 )) minutes."

# Without the wait the clock would start itself again every few seconds, without end. So it stops here.
if (( waited < least )); then
  issue="$(open_issue)"
  if [[ -z "$issue" ]]; then
    again gh label create "$label" --color B60205 --description "The clock of the NBA update has stopped" --force
    again gh issue create --label "$label" --title "NBA clock stopped: it did not wait 30 minutes" --body "The clock looks for new games every half hour. It stopped, because GitHub did not make it wait. Until it runs again, new games may come only in the afternoon.

1. Open $SETTINGS_URL and click **nba-clock**.
2. Tick **Wait timer**, type **30** and click **Save protection rules**. If 30 is already there, somebody skipped the wait, and only the next step is needed.
3. Open **Actions**, **nba-clock**, and click **Run workflow**.

This issue closes by itself about 30 minutes later."
  fi
  echo "::error::The wait timer of the environment nba-clock is not set, or somebody skipped the wait."
  exit 1
fi

# Exactly one clock goes on: of several, the one that started last. Its run has the highest number.
month=$(( 10#$(date -u +%m) ))
if (( month >= 7 && month <= 9 )); then
  say "No games from July to September: the clock rests until October."
else
  later="$(again gh run list --workflow nba-clock.yml --branch main --limit 50 --json number,status \
    --jq "[.[] | select(.number > $GITHUB_RUN_NUMBER and .status != \"completed\")] | length")"
  if (( later > 0 )); then
    say "Another clock is already waiting. This one ends."
  else
    again gh workflow run nba-clock.yml --ref main
    say "Started the next one."
  fi
fi

look() {                                   # newest: when the source last changed a file of the latest season
  local url modified at
  newest=0
  while read -r url; do
    modified="$(curl -fsSIL --retry 3 --max-time 60 -o /dev/null -w '%header{last-modified}' "$url")" || continue
    at="$(jq -Rr 'strptime("%a, %d %b %Y %H:%M:%S GMT") | mktime' <<< "$modified")" || continue
    if (( at > newest )); then newest=$at; fi
  done < <(awk -F, 'NR > 1 { if ($1 > last) last = $1; urls[$1] = urls[$1] $3 "\n" } END { printf "%s", urls[last] }' "$sources")
  if (( newest == 0 )); then
    echo "::error::The source does not answer."
    exit 1
  fi
}
# Every start of the update counts, also one that was held or failed. Otherwise the clock would repeat it every half
# hour. The timer of nba-daily repeats it.
updates() {                                # last: when the latest one started; count: how many without the timer in 24 hours
  read -r last count < <(again gh run list --workflow nba-daily.yml --branch main --limit 50 --json createdAt,event --jq \
    '[(.[0].createdAt // "1970-01-01T00:00:00Z" | fromdateiso8601), ([.[] | select(.event == "workflow_dispatch" and (.createdAt | fromdateiso8601) > now - 86400)] | length)] | join(" ")')
}

updates
look
if (( newest > last )); then
  for _ in {1..10}; do                     # the source may be in the middle of it
    if (( $(date +%s) - newest >= quiet )); then break; fi
    sleep 60
    look
  done
  updates                                  # its own timer may have started it meanwhile
fi
if (( newest <= last )); then
  say "Nothing new at the source since the last update."
elif (( count >= most )); then
  say "New files at the source, but $count updates in 24 hours are enough. The timer of nba-daily goes on."
else
  again gh workflow run nba-daily.yml --ref main
  say "New files at the source. Started the update."
fi

issue="$(open_issue)"                      # last, because nothing above may depend on it
if [[ -n "$issue" ]]; then
  gh issue close "$issue" --comment "Solved: the clock waits again."
fi
