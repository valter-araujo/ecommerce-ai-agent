#!/usr/bin/env bash
# Sprint panel: prints the board and writes tracking/panel.html. Works from any folder.
set -euo pipefail
cd "$(dirname "$0")/.."
exec python3 -m tracking.panel "$@"
