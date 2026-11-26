#!/usr/bin/env bash

set -euo pipefail

repo_root=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
workflow_input=${1:-}

if [[ -z "$workflow_input" ]]; then
  echo "Usage: scripts/release-workflow.sh <workflow-directory>" >&2
  exit 2
fi

if [[ -n "$(git -C "$repo_root" status --short)" ]]; then
  echo "Repository must be clean before release" >&2
  exit 1
fi

branch=$(git -C "$repo_root" branch --show-current)
if [[ "$branch" != "main" ]]; then
  echo "Release must run from main, current branch: $branch" >&2
  exit 1
fi

if [[ "$workflow_input" = /* ]]; then
  workflow_dir=$workflow_input
else
  workflow_dir="$repo_root/$workflow_input"
fi
workflow_dir=$(cd "$workflow_dir" && pwd)

slug=$(basename "$workflow_dir")
name=$(plutil -extract name raw "$workflow_dir/info.plist")
version=$(plutil -extract version raw "$workflow_dir/info.plist")
tag="$slug-v$version"
artifact="$repo_root/dist/$tag.alfredworkflow"

if git -C "$repo_root" rev-parse "$tag" >/dev/null 2>&1; then
  git -C "$repo_root" verify-tag "$tag"
else
  git -C "$repo_root" tag -s "$tag" -m "$name v$version"
  git -C "$repo_root" verify-tag "$tag"
fi

if [[ ! -f "$artifact" ]]; then
  "$repo_root/scripts/package-workflow.sh" "$workflow_dir" "$repo_root/dist"
fi

if ! git -C "$repo_root" ls-remote --exit-code --tags origin "refs/tags/$tag" \
  >/dev/null 2>&1; then
  git -C "$repo_root" push origin "$tag"
fi

gh release create "$tag" "$artifact" \
  --repo DropFan/alfred-workflows \
  --target main \
  --title "$name v$version" \
  --generate-notes
