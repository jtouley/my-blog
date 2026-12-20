#!/usr/bin/env bash
# Starts both health-data-registry MCP servers at the same instant on the same catalog and ticks until each
# answers initialize and tools/list (mcp_first_answer.py times each from its own spawn). Recorded by
# mcp_startup.tape into assets/images/rewrite-mcp-startup.{mp4,gif}.
#   HDR  a health-data-registry checkout with its uv environment (the Python original)
#   LAB  sandbox's labs/day08_rust_health_data_registry after `make build` (the Go server on the Rust core)
#   LAKE a lake built by `python3 bench/dev_lake.py target/release/hdr LAKE` in LAB
# Both read the lab's four-dataset fixture catalog (crates/hdr-registry/tests/fixtures).
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
CAT="$LAB/crates/hdr-registry/tests/fixtures"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"; printf "\033[?25h"' EXIT
now_ms() { date +%s%3N; }
mkdir -p "$tmp/pylake"
START=$(now_ms)
( cd "$HDR" && HDR_REGISTRY="$CAT" HDR_LAKE="$tmp/pylake" HDR_HUB=off \
    python3 "$HERE/mcp_first_answer.py" -- uv run --frozen health-data-registry serve > "$tmp/py.out" ) &
( python3 "$HERE/mcp_first_answer.py" -- "$LAB/go/hdr-mcp" -root "$CAT" -lake "$LAKE" > "$tmp/rs.out" ) &
secs() { awk "BEGIN {printf \"%6.3f\", $1/1000}"; }
line() { # name colour file
  if [[ -s "$tmp/$3" ]]; then
    read -r ms tools < "$tmp/$3"
    printf "\033[38;5;%sm✓ %-16s %ss  first answer, %2s tools\033[0m\033[K" "$2" "$1" "$(secs "$ms")" "$tools"
  else
    printf "… %-16s %ss  starting...\033[K" "$1" "$(secs $(( $(now_ms) - START )))"
  fi
}
printf "\033[1mMCP server: start to first answer, same 4-dataset catalog\033[0m\n\n\033[?25l"
while [[ ! -s "$tmp/py.out" || ! -s "$tmp/rs.out" ]]; do
  printf "%s\n%s\033[1A\r" "$(line "Go on Rust port" 36 rs.out)" "$(line "Python original" 208 py.out)"
  sleep 0.04
done
wait
printf "%s\n%s\n" "$(line "Go on Rust port" 36 rs.out)" "$(line "Python original" 208 py.out)"
