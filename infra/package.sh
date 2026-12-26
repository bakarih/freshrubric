#!/usr/bin/env bash
# Builds the folder and zip file that Azure Functions gets (ADR-0012i).
# Usage: infra/package.sh [output folder, dist by default]
set -euo pipefail

cd "$(dirname "$0")/.."
out=${1:-dist}

mkdir -p "$out"
# Never adds to an earlier build, which could leave deleted files in it.
mkdir "$out/app" || { echo "Remove $out/app and $out/app.zip first." >&2; exit 1; }

# Only what's committed, so an unfinished edit is never published.
git archive HEAD:functions | tar -x -C "$out/app"
git archive HEAD:src freshrubric | tar -x -C "$out/app"
project=$(mktemp -d)
git archive HEAD pyproject.toml uv.lock | tar -x -C "$project"
uv export --quiet --frozen --no-dev --no-emit-project --project "$project" \
  --output-file "$out/app/requirements.txt" > /dev/null

(cd "$out/app" && zip --quiet --recurse-paths ../app.zip .)
echo "$out/app.zip"
