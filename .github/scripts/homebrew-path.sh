#!/usr/bin/env bash
# Put Homebrew's python3.12 and node 22 on the PATH of the next steps. A LaunchAgent runner does not read
# the shell profile, so /opt/homebrew is not on its PATH. Does nothing on a machine without Homebrew.
set -euo pipefail

HOMEBREW_DIRS=(/opt/homebrew/bin /opt/homebrew/opt/python@3.12/bin /opt/homebrew/opt/node@22/bin)

for dir in "${HOMEBREW_DIRS[@]}"; do
  if [[ -d "$dir" && -n "${GITHUB_PATH:-}" ]]; then
    echo "$dir" >> "$GITHUB_PATH"
    echo "on the PATH from the next step: $dir"
  fi
done
