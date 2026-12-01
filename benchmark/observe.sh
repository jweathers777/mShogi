#!/usr/bin/env bash
# Fixed-depth observations of the historical mShogiConsole.
#
# usage: benchmark/observe.sh <console-binary> <output-dir>
#
# Every session is one fresh console process: the transposition tables are
# only reliably empty in a fresh process (see benchmark/README.md). A position
# is defined by the deterministic engine moves that the session plays before
# the observed search. The console prints the board only on stdin, so board
# diagrams are filtered out; the "Key =" lines (Zobrist hash) are kept.
set -uo pipefail

BIN=$1
OUT=$2
mkdir -p "$OUT"
LIMIT=${SESSION_TIMEOUT:-900}

strip_boards() {
  sed 's/^? //' | grep -v -E '^[a-p] \||^  \+-|^ +[0-9]+ +[0-9]+ ' | grep -v -E '^\? *$|^$'
}

# session <name> <command>... ; each command is one console line
session() {
  local name=$1
  shift
  printf '%s\n' "$@" quit | timeout "$LIMIT" "$BIN" 2>&1 | strip_boards > "$OUT/$name.txt"
  echo "session $name exit=${PIPESTATUS[1]}"
}

repeat() { # repeat <n> <command>
  local i
  for ((i = 0; i < $1; i++)); do echo "$2"; done
}

# ---- Chu Shogi -------------------------------------------------------------
for d in 1 2 3 4 5; do
  session chu-start-d$d "new chushogi" "depth $d" search
done
session chu-mid6-d4 "new chushogi" "depth 2" $(repeat 6 search) "depth 4" search
session chu-mid20-d4 "new chushogi" "depth 2" $(repeat 20 search) "depth 4" search history
session chu-opt-noquiescence-d4 "new chushogi" "quiescence off" "depth 4" search
session chu-opt-qdepth1-d4 "new chushogi" "qdepth 1" "depth 4" search
session chu-opt-hash1000-d4 "new chushogi" "sethashsize 1000" "depth 4" search
session chu-opt-pvm-d4 "new chushogi" "setsearch iter-deep-pvm" "depth 4" search
session chu-opt-alphabeta-d3 "new chushogi" "setsearch alpha-beta" "depth 3" search
session chu-opt-alphabetamem-d4 "new chushogi" "setsearch alpha-beta-memory" "depth 4" search
session chu-selfplay-d1 "new chushogi" "depth 1" "selfplay $OUT/chu-selfplay-d1.game 1"

# ---- Tenjiku Shogi ---------------------------------------------------------
for d in 1 2 3; do
  session tenjiku-start-d$d "new tenjikushogi" "depth $d" search
done
session tenjiku-mid6-d2 "new tenjikushogi" "depth 1" $(repeat 6 search) "depth 2" search
session tenjiku-mid20-d2 "new tenjikushogi" "depth 1" $(repeat 20 search) "depth 2" search history
session tenjiku-opt-noquiescence-d3 "new tenjikushogi" "quiescence off" "depth 3" search
session tenjiku-opt-qdepth1-d2 "new tenjikushogi" "qdepth 1" "depth 2" search
session tenjiku-opt-hash1000-d2 "new tenjikushogi" "sethashsize 1000" "depth 2" search
session tenjiku-opt-pvm-d2 "new tenjikushogi" "setsearch iter-deep-pvm" "depth 2" search
session tenjiku-opt-alphabeta-d2 "new tenjikushogi" "setsearch alpha-beta" "depth 2" search
session tenjiku-selfplay-d1 "new tenjikushogi" "depth 1" "selfplay $OUT/tenjiku-selfplay-d1.game 1"

# ---- Summary: one line per search ------------------------------------------
{
  for f in "$OUT"/*.txt; do
    n=$(basename "$f" .txt)
    [ "$n" = summary ] && continue
    grep -E '^(Making move|Nodes Searched|Quiescent Nodes Searched|Score Estimate|[0-9]+\. .* [0-9]+\. |Search Time)' "$f" |
      sed "s|^|$n: |"
  done
} > "$OUT/summary.txt"
