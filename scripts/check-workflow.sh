#!/usr/bin/env bash

set -euo pipefail

repo_root=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
workflow_input=${1:-}

if [[ -z "$workflow_input" ]]; then
  echo "Usage: scripts/check-workflow.sh <workflow-directory>" >&2
  exit 2
fi

if [[ "$workflow_input" = /* ]]; then
  workflow_dir=$workflow_input
else
  workflow_dir="$repo_root/$workflow_input"
fi

if [[ ! -d "$workflow_dir" ]]; then
  echo "Workflow directory not found: $workflow_dir" >&2
  exit 1
fi

workflow_dir=$(cd "$workflow_dir" && pwd)
plist="$workflow_dir/info.plist"
manifest="$workflow_dir/.package-files"

if [[ ! -f "$plist" ]]; then
  echo "Missing info.plist: $plist" >&2
  exit 1
fi

if [[ ! -f "$manifest" ]]; then
  echo "Missing package manifest: $manifest" >&2
  exit 1
fi

plutil -lint "$plist"
name=$(plutil -extract name raw "$plist")
version=$(plutil -extract version raw "$plist")

while IFS= read -r file || [[ -n "$file" ]]; do
  [[ -z "$file" || "$file" = \#* ]] && continue
  case "$file" in
    /*|../*|*/../*)
      echo "Unsafe package path: $file" >&2
      exit 1
      ;;
  esac
  if [[ ! -f "$workflow_dir/$file" ]]; then
    echo "Missing package file: $file" >&2
    exit 1
  fi
done < "$manifest"

if [[ -f "$workflow_dir/calendar_workflow.py" ]]; then
  /usr/bin/python3 "$workflow_dir/calendar_workflow.py" self-test
fi

if [[ -d "$workflow_dir/tests" ]]; then
  PYTHONDONTWRITEBYTECODE=1 /usr/bin/python3 -m unittest discover \
    -s "$workflow_dir/tests" \
    -p "test_*.py"
fi

if [[ -e "$workflow_dir/prefs.plist" ]]; then
  echo "Refusing to package personal prefs.plist" >&2
  exit 1
fi

echo "$name $version: checks passed"
