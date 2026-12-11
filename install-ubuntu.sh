#!/usr/bin/env bash
# Install the new Midnight contract/runtime into a separate WSL directory. No sudo needed.
set -euo pipefail
PATCH_SOURCE="$(cd "$(dirname "$0")" && pwd)/midnight-hello"
FROM="${2:-$PATCH_SOURCE}"
PROJECT="${1:-$HOME/cleantender/midnight-hello-v3}"
for entry in src scripts contracts package.json yarn.lock tsconfig.json compose.yml; do
  if [ ! -e "$FROM/$entry" ]; then
    echo "Incomplete Midnight runtime source: $FROM/$entry is missing." >&2
    echo "Pass a complete compatible runtime source directory as the second argument." >&2
    exit 1
  fi
done
for cmd in node yarn compact docker; do
  command -v "$cmd" >/dev/null || { echo "Missing prerequisite: $cmd. Use your existing WSL installation; no packages will be installed by this script." >&2; exit 1; }
done
node -e 'if (+process.versions.node.split(".")[0] < 22) process.exit(1)' || { echo 'Node 22+ required'; exit 1; }
if [ -d "$PROJECT" ] && [ "$(ls -A "$PROJECT")" ]; then
  echo "Directory $PROJECT already exists. Refusing to overwrite it; supply a new empty directory." >&2; exit 1
fi
mkdir -p "$PROJECT"
cp -r "$FROM/src" "$FROM/scripts" "$FROM/contracts" "$FROM/package.json" "$FROM/yarn.lock" "$FROM/tsconfig.json" "$FROM/compose.yml" "$PROJECT/"
cp "$PATCH_SOURCE/scripts/deploy-tender.ts" "$PATCH_SOURCE/scripts/session.ts" "$PROJECT/scripts/"
if [ -f "$FROM/vitest.config.ts" ]; then cp "$FROM/vitest.config.ts" "$PROJECT/"; fi
cd "$PROJECT"
yarn install --frozen-lockfile
yarn compile
yarn test:unit
yarn env:up
# Separate wallet health check; if it fails do not fund a Cardano tender yet.
yarn wait:dust
echo "Midnight runtime installed and wallet synchronized at $PROJECT. Leave Docker running."
