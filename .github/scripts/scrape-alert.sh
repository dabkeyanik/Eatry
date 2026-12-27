#!/usr/bin/env bash
# Opens, updates or closes one GitHub issue per scheduled workflow, so a
# broken scrape emails the repo owner instead of failing silently.
#
#   scrape-alert.sh fail   -> open an issue (or comment on the open one)
#   scrape-alert.sh ok     -> close the open issue, if any
#
# Needs GH_TOKEN (issues: write), GITHUB_REPOSITORY, GITHUB_WORKFLOW,
# GITHUB_SERVER_URL and GITHUB_RUN_ID, which Actions provides.
set -euo pipefail

mode="$1"
title="Scheduled run failing: ${GITHUB_WORKFLOW}"
run_url="${GITHUB_SERVER_URL}/${GITHUB_REPOSITORY}/actions/runs/${GITHUB_RUN_ID}"

existing=$(gh issue list --repo "$GITHUB_REPOSITORY" --state open \
  --search "\"${title}\" in:title" --json number,title \
  --jq ".[] | select(.title == \"${title}\") | .number" | head -n1)

case "$mode" in
  fail)
    if [ -n "$existing" ]; then
      gh issue comment "$existing" --repo "$GITHUB_REPOSITORY" \
        --body "Failed again on $(date -u +%Y-%m-%d): ${run_url}"
    else
      gh issue create --repo "$GITHUB_REPOSITORY" --title "$title" --body \
"The scheduled **${GITHUB_WORKFLOW}** run failed on $(date -u +%Y-%m-%d).

Run: ${run_url}

Open the run, find the red step, and check its log. This issue closes
itself the next time a scheduled run succeeds."
    fi
    ;;
  ok)
    if [ -n "$existing" ]; then
      gh issue close "$existing" --repo "$GITHUB_REPOSITORY" \
        --comment "Scheduled run succeeded on $(date -u +%Y-%m-%d): ${run_url}"
    fi
    ;;
  *)
    echo "usage: $0 fail|ok" >&2
    exit 2
    ;;
esac
