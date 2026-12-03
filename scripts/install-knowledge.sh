#!/usr/bin/env bash
# Wizard knowledge install script
# Sets up LuceneDb (clone + jar), the relational graph, and optionally the LuceneDb index.
# Run once after the plugin install and /wizard-orchestrator:wiz setup. Safe to re-run.

set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
REPO_DIR="$(dirname -- "$SCRIPT_DIR")"

LUCENEDB_REMOTE="https://github.com/MallikarjunHt/LuceneDb.git"
LUCENEDB_DIR="${WIZARD_LUCENEDB_DIR:-$REPO_DIR/../LuceneDb}"
INDEX_MODE="ask"   # ask | yes | no

usage() {
  cat <<EOF
Usage: scripts/install-knowledge.sh [--index | --no-index] [-h]

Steps:
  1. Check prerequisites (git, JDK 21, Maven, Python)
  2. Clone or update LuceneDb
  3. Build target/lucenedb.jar
  4. Build the relational graph (needs ~/.wizard/config.json)
  5. Build the LuceneDb index (optional)

Options:
  --index       build the LuceneDb index without asking
  --no-index    skip the index build and print the command to run it later
  -h, --help    show this text

Environment:
  WIZARD_LUCENEDB_DIR   LuceneDb folder (default: <plugin-repo>/../LuceneDb)
  JAVA_HOME             JDK used for the check and the build (default: java on PATH)

Remote: $LUCENEDB_REMOTE
Without a flag, the index step asks only when run in a terminal.
EOF
}

while [ $# -gt 0 ]; do
  case "$1" in
    --index)    INDEX_MODE="yes" ;;
    --no-index) INDEX_MODE="no" ;;
    -h|--help)  usage; exit 0 ;;
    *)          echo "Unknown option: $1" >&2; usage >&2; exit 2 ;;
  esac
  shift
done

# A path that starts with "-" can act as an option for git, mvn, and the jar.
case "$LUCENEDB_DIR" in
  -*) echo "WIZARD_LUCENEDB_DIR must not start with '-': $LUCENEDB_DIR" >&2; exit 2 ;;
esac

# ---- Step bookkeeping -------------------------------------------------------
# STEP_NAMES[i] and STATUS[i] share one index. STATUS values: done | skipped | failed
STEP_NAMES=()
STATUS=()
NOTES=()
SKIP_REASON=""   # a step function sets this before it returns 3
EXIT_CODE=0
SUMMARY_ENABLED=0

# run_step <name> <function> [depends-on-step-index]
# Function return codes: 0 = done, 3 = skipped (reason in SKIP_REASON), other = failed.
# If the step it depends on did not finish as done, the step is skipped.
run_step() {
  local name="$1" func="$2" dep="${3:-}" idx rc=0
  idx=${#STEP_NAMES[@]}
  STEP_NAMES+=("$name")
  SKIP_REASON=""

  if [ -n "$dep" ] && [ "${STATUS[$dep]}" != "done" ]; then
    STATUS+=("skipped"); NOTES+=("depends on step $((dep + 1)): ${STEP_NAMES[$dep]}")
    return 0
  fi

  echo ""
  echo "[$((idx + 1))] $name"
  if "$func"; then rc=0; else rc=$?; fi

  case "$rc" in
    0) STATUS+=("done");    NOTES+=("") ;;
    3) STATUS+=("skipped"); NOTES+=("$SKIP_REASON") ;;
    *) STATUS+=("failed");  NOTES+=("exit code $rc")
       echo "  FAILED: step $((idx + 1)) ($name)" >&2
       EXIT_CODE=1 ;;
  esac
}

print_summary() {
  local i
  echo ""
  echo "Summary"
  echo "-------"
  for i in "${!STEP_NAMES[@]}"; do
    printf '  %d. %-34s %-8s %s\n' "$((i + 1))" "${STEP_NAMES[$i]}" "${STATUS[$i]}" "${NOTES[$i]}"
  done
}

on_exit() {
  local rc=$?
  [ "$SUMMARY_ENABLED" -eq 1 ] && print_summary
  [ "$rc" -eq 0 ] && rc=$EXIT_CODE
  exit "$rc"
}
trap on_exit EXIT

# ---- Steps (placeholders: later tasks replace the bodies) -------------------
PYTHON=""            # set by step_prerequisites: python3 or python
JAVA=""              # set by step_prerequisites: the java binary that passed
CHECKED_JAVA_HOME="" # set by step_prerequisites: JDK home for JAVA_HOME when mvn runs

# Print the JDK major version from a "java -version" text on stdin ("1.8.x" gives 8).
java_major() {
  local v
  v="$(sed -n 's/.* version "\([^"]*\)".*/\1/p' | head -n 1)"
  [ -n "$v" ] || return 1
  case "$v" in 1.*) v="${v#1.}" ;; esac
  v="${v%%[!0-9]*}"
  [ -n "$v" ] && echo "$v"
}

# Check git, mvn, Python, and JDK 21. Collect all problems, print them, then fail.
# Makes no change on disk. Sets PYTHON, JAVA, and CHECKED_JAVA_HOME.
step_prerequisites() {
  local problems=() out major home

  command -v git >/dev/null 2>&1 || problems+=("git: not found on PATH (needed to clone and update LuceneDb)")
  command -v mvn >/dev/null 2>&1 || problems+=("mvn: not found on PATH (needed to build lucenedb.jar)")

  if command -v python3 >/dev/null 2>&1; then PYTHON="python3"
  elif command -v python >/dev/null 2>&1; then PYTHON="python"
  else problems+=("python: neither python3 nor python found on PATH (needed for the relational graph and config)")
  fi

  # JDK: JAVA_HOME first, then PATH.
  if [ -n "${JAVA_HOME:-}" ]; then
    if [ -x "$JAVA_HOME/bin/java" ] || [ -x "$JAVA_HOME/bin/java.exe" ]; then JAVA="$JAVA_HOME/bin/java"
    else problems+=("JDK 21: JAVA_HOME is set to '$JAVA_HOME' but it has no bin/java (needed to build and run lucenedb.jar)")
    fi
  elif command -v java >/dev/null 2>&1; then JAVA="java"
  else problems+=("JDK 21: java not found (JAVA_HOME is not set and java is not on PATH; needed to build and run lucenedb.jar)")
  fi

  if [ -n "$JAVA" ]; then
    out="$("$JAVA" -XshowSettings:properties -version 2>&1 | tr -d '\r' || true)"
    major="$(printf '%s\n' "$out" | java_major || true)"
    if [ "$major" = "21" ]; then
      home="${JAVA_HOME:-}"
      [ -n "$home" ] || home="$(printf '%s\n' "$out" | sed -n 's/^ *java\.home = //p' | head -n 1)"
      CHECKED_JAVA_HOME="$home"
    else
      problems+=("JDK 21: required, found ${major:+version }${major:-an unreadable version} at '$JAVA' (set JAVA_HOME to a JDK 21)")
    fi
  fi

  if [ "${#problems[@]}" -gt 0 ]; then
    echo "  Missing or wrong prerequisites:" >&2
    printf '    - %s\n' "${problems[@]}" >&2
    return 1
  fi
  echo "  git, mvn, $PYTHON, JDK 21 ($CHECKED_JAVA_HOME): OK"
}

# Clone LuceneDb if absent, else update it with a fast-forward pull.
# Never deletes or discards anything. Step functions run inside "if", so errors are handled by hand.
step_clone_update() {
  local parent changes origin

  if [ ! -e "$LUCENEDB_DIR" ]; then
    parent="$(dirname -- "$LUCENEDB_DIR")"
    if [ ! -d "$parent" ] || [ ! -w "$parent" ]; then
      echo "  Cannot create '$LUCENEDB_DIR': '$parent' is missing or not writable." >&2
      echo "  Set WIZARD_LUCENEDB_DIR to a writable path and run again." >&2
      return 1
    fi
    echo "  Cloning $LUCENEDB_REMOTE"
    git clone -- "$LUCENEDB_REMOTE" "$LUCENEDB_DIR" || { echo "  git clone failed." >&2; return 1; }
    return 0
  fi

  # ".git" must be inside the folder itself, so a folder inside another repo does not pass.
  if [ ! -e "$LUCENEDB_DIR/.git" ] || ! git -C "$LUCENEDB_DIR" rev-parse --is-inside-work-tree >/dev/null 2>&1; then
    echo "  '$LUCENEDB_DIR' exists but is not a git clone. The script does not delete it." >&2
    echo "  Remove it by hand or set WIZARD_LUCENEDB_DIR to another path." >&2
    return 1
  fi

  # The fixed remote must match origin. Compare without a trailing ".git".
  if ! origin="$(git -C "$LUCENEDB_DIR" remote get-url origin 2>/dev/null)" || [ "${origin%.git}" != "${LUCENEDB_REMOTE%.git}" ]; then
    echo "  The origin of '$LUCENEDB_DIR' is not the expected remote. Nothing was changed." >&2
    echo "    expected: $LUCENEDB_REMOTE" >&2
    echo "    found:    ${origin:-<no origin remote>}" >&2
    return 1
  fi

  if ! changes="$(git -C "$LUCENEDB_DIR" status --porcelain)"; then
    echo "  git status failed in '$LUCENEDB_DIR'." >&2
    return 1
  fi
  if [ -n "$changes" ]; then
    echo "  WARNING: '$LUCENEDB_DIR' has local changes. Skip the pull; the jar can be old." >&2
    return 0
  fi

  echo "  Updating $LUCENEDB_DIR (git pull --ff-only)"
  if ! git -C "$LUCENEDB_DIR" pull --ff-only; then
    if [ ! -f "$LUCENEDB_DIR/target/lucenedb.jar" ]; then
      echo "  git pull failed and target/lucenedb.jar is missing." >&2
      return 1
    fi
    echo "  WARNING: git pull failed. Continue with the existing files." >&2
  fi
}

# Build target/lucenedb.jar with the checked JDK. Runs on every run (mvn package is incremental).
# Fails if the jar is missing afterward.
step_build_jar() {
  echo "  Running mvn -q package. The LuceneDb tests run on each build and take about 1 to 3 minutes."
  if ! ( cd -- "$LUCENEDB_DIR" && JAVA_HOME="$CHECKED_JAVA_HOME" mvn -q package ); then
    echo "  mvn package failed in '$LUCENEDB_DIR'." >&2
    return 1
  fi
  if [ ! -f "$LUCENEDB_DIR/target/lucenedb.jar" ]; then
    echo "  Build finished but '$LUCENEDB_DIR/target/lucenedb.jar' does not exist." >&2
    return 1
  fi
  echo "  Jar ready: $LUCENEDB_DIR/target/lucenedb.jar"
}

# ---- Config (read only) -----------------------------------------------------
# Set by load_config. Empty WORKING_DIR means "no usable config". Paths are absolute.
WORKING_DIR=""
INDEX_DIR=""         # <workingDirectory>/<knowledge.lucenedb.indexDir, default lucenedb-index>
REL_GRAPH_PATH=""    # <workingDirectory>/<knowledge.relational.graphPath>, or empty
GRAPHIFY_PATH=""     # <workingDirectory>/<knowledge.graphPath>, or empty

# Read ~/.wizard/config.json with the Python from step 1. Never writes. Never invents values.
# A missing or invalid file, or no workingDirectory, leaves WORKING_DIR empty.
load_config() {
  local out=() cfg="$HOME/.wizard/config.json"
  [ -n "$PYTHON" ] && [ -f "$cfg" ] || return 0
  mapfile -t out < <("$PYTHON" -I -c '
import json, os, sys
try:
    with open(sys.argv[1], encoding="utf-8") as f:
        c = json.load(f)
    wd = c["workingDirectory"]
    k = c.get("knowledge") or {}
    g = lambda d, key: d.get(key) if isinstance(d, dict) and isinstance(d.get(key), str) else ""
    j = lambda p: os.path.join(wd, p) if p else ""
    if not isinstance(wd, str) or not wd:
        raise ValueError
except (OSError, ValueError, KeyError, TypeError, AttributeError):
    sys.exit(1)
print(wd)
print(j(g(k.get("lucenedb"), "indexDir") or "lucenedb-index"))
print(j(g(k.get("relational"), "graphPath")))
print(j(g(k, "graphPath")))
' "$cfg" 2>/dev/null | tr -d '\r')
  WORKING_DIR="${out[0]:-}"; INDEX_DIR="${out[1]:-}"
  REL_GRAPH_PATH="${out[2]:-}"; GRAPHIFY_PATH="${out[3]:-}"
  if [ -n "$WORKING_DIR" ] && [ ! -d "$WORKING_DIR/graphify-out" ]; then
    echo "Note: '$WORKING_DIR/graphify-out/' is absent. This script does not install graphify."
  fi
}

# Steps 4 and 5 call this first. Returns 3 (skipped) when load_config found no working directory.
# Returns 1 (failed) when the working directory starts with "-" (it could act as an option).
require_config() {
  case "$WORKING_DIR" in
    -*) echo "  workingDirectory in the config must not start with '-': $WORKING_DIR" >&2; return 1 ;;
  esac
  [ -n "$WORKING_DIR" ] && return 0
  SKIP_REASON="Run /wizard-orchestrator:wiz setup"
  return 3
}

# Build the relational graph with the plugin's own module. Needs the Python from step 1.
# Writes only the graph file (default <workingDirectory>/wizard-knowledge/graph.json).
# Fails if the file is missing afterward.
step_graph() {
  require_config || return $?
  local args=("$WORKING_DIR") graph="$WORKING_DIR/wizard-knowledge/graph.json"
  if [ -n "$REL_GRAPH_PATH" ]; then args+=(--graph "$REL_GRAPH_PATH"); graph="$REL_GRAPH_PATH"; fi

  echo "  Scanning '$WORKING_DIR'"
  if ! ( cd -- "$REPO_DIR/scripts" && "$PYTHON" -m wizard.knowledge.build "${args[@]}" ); then
    echo "  wizard.knowledge.build failed." >&2
    return 1
  fi
  if [ ! -f "$graph" ]; then
    echo "  Build finished but '$graph' does not exist." >&2
    return 1
  fi
  echo "  Graph ready: $graph"
}

# Build the LuceneDb index. Flags win; else ask in a terminal; else skip.
# The jar loads ./models/model.onnx, so it must run with the LuceneDb folder as cwd.
# Skip or "no" prints the command to copy. Fails if the jar run fails.
step_index() {
  require_config || return $?
  # Same graph rule as cmd_index in wizard/cli.py: default graphify-out/graph.json.
  local graph="${GRAPHIFY_PATH:-$WORKING_DIR/graphify-out/graph.json}" answer="" cmd show
  cmd=("$JAVA" -jar target/lucenedb.jar index "$WORKING_DIR" --source "$(basename -- "$WORKING_DIR")" --index-dir "$INDEX_DIR")
  [ -f "$graph" ] && cmd+=(--graph "$graph")
  show="cd -- $(printf '%q' "$LUCENEDB_DIR") && $(printf '%q ' "${cmd[@]}")"

  case "$INDEX_MODE" in
    yes) ;;
    no)  SKIP_REASON="--no-index given" ;;
    *)   if [ -t 0 ] && [ -t 1 ]; then
           read -r -p "  Build the LuceneDb index for '$WORKING_DIR' now? [y/N] " answer || answer=""
           case "$answer" in [yY]|[yY][eE][sS]) INDEX_MODE="yes" ;; *) SKIP_REASON="declined" ;; esac
         else
           SKIP_REASON="no terminal and no --index flag"
         fi ;;
  esac

  if [ "$INDEX_MODE" != "yes" ]; then
    echo "  To build the index later, run:"
    echo "    $show"
    return 3
  fi

  if [ ! -f "$LUCENEDB_DIR/models/model.onnx" ]; then
    echo "  WARNING: $LUCENEDB_DIR/models/model.onnx is missing, so search uses keywords only (BM25). See $LUCENEDB_DIR/models/README.md." >&2
  fi
  echo "  Indexing '$WORKING_DIR'. This can take a while on a large folder."
  if ! ( cd -- "$LUCENEDB_DIR" && "${cmd[@]}" ); then
    echo "  lucenedb.jar index failed." >&2
    return 1
  fi
  echo "  Index ready: $INDEX_DIR"
}

# ---- Main -------------------------------------------------------------------
SUMMARY_ENABLED=1
echo "Wizard knowledge install (LuceneDb folder: $LUCENEDB_DIR)"

run_step "Check prerequisites"       step_prerequisites
run_step "Clone or update LuceneDb"  step_clone_update  0
run_step "Build lucenedb.jar"        step_build_jar     1
load_config
run_step "Build relational graph"    step_graph         0
run_step "Build LuceneDb index"      step_index         2
