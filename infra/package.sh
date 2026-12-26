#!/usr/bin/env bash
# Builds the folder and zip file that Azure Functions gets (ADR-0012i).
# Usage: infra/package.sh [output folder, dist by default]
set -euo pipefail

cd "$(dirname "$0")/.."
out=${1:-dist}

mkdir -p "$out"
# Never adds to an earlier build, which could leave deleted files in it.
mkdir "$out/app" || { echo "Remove $out/app and $out/app.zip first." >&2; exit 1; }

cp functions/function_app.py functions/host.json "$out/app/"
git ls-files -z src/freshrubric | while IFS= read -r -d '' file; do
  mkdir -p "$out/app/$(dirname "${file#src/}")"
  cp "$file" "$out/app/${file#src/}"
done
uv export --quiet --frozen --no-dev --no-emit-project --output-file "$out/app/requirements.txt" > /dev/null

(cd "$out/app" && zip --quiet --recurse-paths ../app.zip .)
echo "$out/app.zip"
