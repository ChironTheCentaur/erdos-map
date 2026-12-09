#!/usr/bin/env bash
# Fetch the three public sources into $1. Needs git and gh (GH_TOKEN set) for the PR list.
set -euo pipefail
S="$1"; mkdir -p "$S"
git clone -q --depth 1 --filter=blob:none --sparse https://github.com/google-deepmind/formal-conjectures "$S/fc"
git -C "$S/fc" sparse-checkout set FormalConjectures/ErdosProblems
git clone -q --filter=blob:none https://github.com/ChironTheCentaur/formal-conjectures-proofs "$S/fcp"
: > "$S/prs.tsv"
for p in 1 2 3 4 5; do
  page=$(gh api "repos/ChironTheCentaur/formal-conjectures-proofs/pulls?state=all&per_page=100&page=$p" \
    --jq '.[]|[.number,.state,.draft,(.merged_at!=null),.head.ref,.title]|@tsv')
  [ -z "$page" ] && break
  printf '%s\n' "$page" >> "$S/prs.tsv"
done
refs=$(awk -F'\t' '$2=="open"{printf "+refs/pull/%s/head:refs/remotes/pr/%s ", $1, $1}' "$S/prs.tsv")
[ -n "$refs" ] && git -C "$S/fcp" fetch -q origin $refs
gh api repos/ChironTheCentaur/ChironTheCentaur/contents/README.md -H "Accept: application/vnd.github.raw" > "$S/tracker.md"
grep -q "UPSTREAM-TRACKER:BEGIN" "$S/tracker.md"    # refuse a tracker page without its block
echo "fc $(git -C "$S/fc" rev-parse HEAD)  fcp $(git -C "$S/fcp" rev-parse origin/main)  prs $(wc -l < "$S/prs.tsv")"
