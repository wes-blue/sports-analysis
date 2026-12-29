#!/usr/bin/env bash
# Commit the new data files to main. Used by .github/workflows/nba-daily.yml.
#
# Needs: CODE (exit code of the update), GH_TOKEN. Only data/*.csv is ever committed.
# Without new data it makes an empty commit when main has been quiet for QUIET_DAYS, because GitHub
# switches schedules off after 60 days without activity.
set -euo pipefail

data=NBA/20-Projects/nba-pipeline/data
cd "$(git rev-parse --show-toplevel)"
export GIT_AUTHOR_NAME="github-actions[bot]" GIT_AUTHOR_EMAIL="41898282+github-actions[bot]@users.noreply.github.com"
export GIT_COMMITTER_NAME="$GIT_AUTHOR_NAME" GIT_COMMITTER_EMAIL="$GIT_AUTHOR_EMAIL"

# The token is used here only and is never written to .git/config.
auth="$(printf 'x-access-token:%s' "${GH_TOKEN:-}" | base64 -w0)"
echo "::add-mask::$auth"
remote_git() {
  git -c "http.${GITHUB_SERVER_URL:-https://github.com}/.extraheader=AUTHORIZATION: basic $auth" "$@"
}

start="$(git rev-parse HEAD)"
for attempt in 1 2 3 4; do
  remote_git fetch -q --depth=1 origin main
  if ! git diff --quiet "$start" FETCH_HEAD -- "$data" "$data/../config" "$data/../src"; then
    echo "::notice::The NBA files on main changed during this run. The next run publishes."
    exit 0
  fi
  git reset -q FETCH_HEAD                      # start from the newest main; the files on disk stay
  if [[ "$CODE" == 0 ]]; then
    git add -A -- "$data/*.csv"
  fi
  if ! git diff --cached --quiet; then
    git commit -q -m "NBA data through $(awk -F, 'NR == 2 { print $2 }' "$data/status.csv")"
  else
    days=$(( ($(date +%s) - $(git log -1 --format=%ct)) / 86400 ))
    if (( days < ${QUIET_DAYS:-21} )); then
      echo "Nothing to commit. The newest commit on main is $days days old."
      exit 0
    fi
    git commit -q --allow-empty -m "NBA: keep the daily update switched on (no file changes)"
  fi
  if remote_git push -q origin HEAD:refs/heads/main; then
    echo "Pushed: $(git log -1 --format=%s)"
    exit 0
  fi
  echo "The push was refused (attempt $attempt). Trying again on the newest main."
  sleep $(( attempt * ${RETRY_SECONDS:-10} ))
done
echo "::error::The new data could not be pushed to main."
exit 1
