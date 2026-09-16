#!/usr/bin/env bash
#
# wizard-retrieve.sh — Unified knowledge retrieval for the wizard orchestrator.
#
# Pure-shell replacement for the Python retrieval/ package (which broke on a
# cross-package relative import). Merges the same sources the old unified.py did:
#   1. LuceneDb   — pure-Java BM25/vector index over docs + code graph (primary)
#   2. relational — wizard-knowledge/graph.json doc-relationship edges (awk, no jq)
#   3. grep       — ripgrep/grep over source as a last-resort fallback
#
# Emits <knowledge_context source="..."> blocks on stdout, same contract as before,
# so the wizard agent can inject the output verbatim.
#
# Usage:  wizard-retrieve.sh "<task summary>" [working_dir]
#   working_dir defaults to the current directory.
set -uo pipefail

QUERY="${1:-}"
WORKDIR="${2:-$PWD}"
LIMIT="${WIZARD_RETRIEVE_LIMIT:-10}"

if [ -z "$QUERY" ]; then
  echo "usage: wizard-retrieve.sh \"<task summary>\" [working_dir]" >&2
  exit 2
fi

# --- Config (paths mirror ~/.wizard/config.json knowledge section) ---
JAR="C:/projects/LuceneDb/target/lucenedb.jar"
INDEX_DIR="C:/projects/lucenedb-index"
REL_GRAPH="C:/projects/wizard-knowledge/graph.json"
REL_BUDGET="${WIZARD_REL_BUDGET:-1500}"

# JDK 21 (vector API + the jar target); fall back to PATH java.
JAVA_BIN="C:/Program Files/Java/jdk-21.0.5.11/bin/java.exe"
[ -x "$JAVA_BIN" ] || JAVA_BIN="java"

emitted=0

# --- Source 1: LuceneDb ------------------------------------------------------
if [ -f "$JAR" ] && [ -d "$INDEX_DIR" ]; then
  lucene_out="$(
    "$JAVA_BIN" -Dfile.encoding=UTF-8 -Dstdout.encoding=UTF-8 -Dstderr.encoding=UTF-8 \
      -jar "$JAR" search "$QUERY" \
      --index-dir "$INDEX_DIR" --limit "$LIMIT" 2>/dev/null
  )"
  if [ -n "$lucene_out" ]; then
    printf '<knowledge_context source="lucenedb">\n%s\n</knowledge_context>\n\n' "$lucene_out"
    emitted=1
  fi
fi

# --- Source 2: relational knowledge graph ------------------------------------
# Extract meaningful query terms (>=3 chars, drop common stopwords), then match
# edges. awk state machine rebuilds each edge as: [relation] source -> target (label)
if [ -f "$REL_GRAPH" ]; then
  terms="$(
    printf '%s\n' "$QUERY" \
      | grep -oE '[A-Za-z][A-Za-z0-9_]{2,}' \
      | tr '[:upper:]' '[:lower:]' \
      | grep -viE '^(the|and|for|with|that|this|from|into|how|what|when|where|which|should|would|could|write|create|add|get|use)$' \
      | sort -u | head -10 | paste -sd'|' -
  )"
  if [ -n "$terms" ]; then
    rel_out="$(
      awk '
        /"source":/   { s=$0; sub(/.*"source": *"/,"",s);   sub(/".*/,"",s) }
        /"target":/   { t=$0; sub(/.*"target": *"/,"",t);   sub(/".*/,"",t) }
        /"relation":/ { r=$0; sub(/.*"relation": *"/,"",r); sub(/".*/,"",r) }
        /"label":/    { l=$0; sub(/.*"label": *"/,"",l);    sub(/".*/,"",l);
                        if (r!="" && s!="") { print "["r"] "s" -> "t" ("l")"; r=s=t=l="" } }
      ' "$REL_GRAPH" 2>/dev/null \
        | grep -iE "$terms" \
        | head -10 \
        | cut -c1-"$REL_BUDGET"
    )"
    if [ -n "$rel_out" ]; then
      printf '<knowledge_context source="knowledge-graph">\n%s\n</knowledge_context>\n\n' "$rel_out"
      emitted=1
    fi
  fi
fi

# --- Fallback: grep/ripgrep over source (only if nothing above hit) ----------
if [ "$emitted" -eq 0 ]; then
  terms_grep="$(
    printf '%s\n' "$QUERY" \
      | grep -oE '[A-Za-z][A-Za-z0-9_]{2,}' \
      | grep -viE '^(the|and|for|with|that|this|from|into|how|what|when)$' \
      | head -5 | paste -sd'|' -
  )"
  if [ -n "$terms_grep" ]; then
    if command -v rg >/dev/null 2>&1; then
      files="$(rg -l -i -e "$terms_grep" -g '*.{java,ts,md,py,json}' "$WORKDIR" 2>/dev/null | head -8)"
    else
      files="$(grep -rl -iE "$terms_grep" --include='*.java' --include='*.ts' --include='*.md' "$WORKDIR" 2>/dev/null | head -8)"
    fi
    if [ -n "$files" ]; then
      printf '<knowledge_context source="grep">\nRelevant files (grep):\n%s\n</knowledge_context>\n' "$files"
      emitted=1
    fi
  fi
fi

exit 0
