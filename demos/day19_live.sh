#!/usr/bin/env bash
# Day 19: the second push. Fetches the prepared one-line fix from the course's target repo
# and pushes it onto the pull request branch in your copy.
# Usage: demos/day19_live.sh ../oreilly-claude-review-target
set -e
target="${1:?Give the path to your clone of oreilly-claude-review-target}"
git -C "$target" remote get-url origin | grep -q "review-target" \
  || { echo "$target is not a clone of oreilly-claude-review-target."; exit 1; }
echo "Fetching the prepared one-line fix..."
git -C "$target" fetch -q https://github.com/keshawillz/oreilly-claude-review-target.git day19-fix-prepared
echo "Pushing it onto pr/day19-two-findings..."
git -C "$target" push origin FETCH_HEAD:refs/heads/pr/day19-two-findings
echo "Done. Watch the second workflow run on your pull request."
