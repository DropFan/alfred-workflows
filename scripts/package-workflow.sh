#!/usr/bin/env bash

set -euo pipefail

repo_root=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
workflow_input=${1:-}
output_input=${2:-"$repo_root/dist"}

if [[ -z "$workflow_input" ]]; then
  echo "Usage: scripts/package-workflow.sh <workflow-directory> [output-directory]" >&2
  exit 2
fi

if [[ "$workflow_input" = /* ]]; then
  workflow_dir=$workflow_input
else
  workflow_dir="$repo_root/$workflow_input"
fi

"$repo_root/scripts/check-workflow.sh" "$workflow_dir"
workflow_dir=$(cd "$workflow_dir" && pwd)

mkdir -p "$output_input"
output_dir=$(cd "$output_input" && pwd)
slug=$(basename "$workflow_dir")
version=$(plutil -extract version raw "$workflow_dir/info.plist")
artifact="$output_dir/$slug-v$version.alfredworkflow"

if [[ -e "$artifact" ]]; then
  echo "Artifact already exists: $artifact" >&2
  exit 1
fi

files=()
while IFS= read -r file || [[ -n "$file" ]]; do
  [[ -z "$file" || "$file" = \#* ]] && continue
  files+=("$file")
done < "$workflow_dir/.package-files"

(
  cd "$workflow_dir"
  /usr/bin/zip -q "$artifact" "${files[@]}"
)

echo "$artifact"
