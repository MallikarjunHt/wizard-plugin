"""
Phase 9 — LuceneDb query wrapper.

Calls the LuceneDb CLI (pure Java, no Node/npm, no runtime network calls) and returns its
<knowledge_context> output directly. Replaces both graphify.py's subprocess call and qmd.py's
Node-CLI call with a single JVM invocation over a unified Lucene index (docs + graphify's
graph.json, ingested together).
"""
from __future__ import annotations

import subprocess
from pathlib import Path

_JAVA_HOME_CANDIDATES = [
    Path("C:/Program Files/Java/jdk-21.0.5.11"),
    Path("C:/Program Files/Java/jdk-21"),
]
_LUCENEDB_JAR = Path("C:/projects/LuceneDb/target/lucenedb.jar")
_BUDGET_DEFAULT = 3000


def _java_bin() -> str:
    for candidate in _JAVA_HOME_CANDIDATES:
        java_exe = candidate / "bin" / "java.exe"
        if java_exe.exists():
            return str(java_exe)
    return "java"


def available(jar_path: Path | None = None) -> bool:
    return (jar_path or _LUCENEDB_JAR).exists()


def query(
    question: str,
    index_dir: str | Path,
    limit: int = 10,
    jar_path: Path | None = None,
) -> str | None:
    """
    Run `lucenedb search` and return its <knowledge_context source="lucenedb"> output.
    Returns None if the jar/index is missing or the command fails — callers fall back to
    graphify/qmd/grep automatically, same contract as the other retrieval sources.
    """
    jar = jar_path or _LUCENEDB_JAR
    if not jar.exists():
        return None
    idx = Path(index_dir)
    if not idx.exists():
        return None

    try:
        result = subprocess.run(
            [
                _java_bin(), "-Dfile.encoding=UTF-8", "-Dstdout.encoding=UTF-8", "-Dstderr.encoding=UTF-8",
                "-jar", str(jar),
                "search", question,
                "--index-dir", str(idx),
                "--limit", str(limit),
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=30,
        )
        output = result.stdout.strip()
        return output if output else None
    except (subprocess.TimeoutExpired, FileNotFoundError, OSError, UnicodeDecodeError):
        return None


def index(
    source_dir: str | Path,
    source_label: str,
    index_dir: str | Path,
    graph_json: str | Path | None = None,
    jar_path: Path | None = None,
) -> tuple[bool, str]:
    """Runs `lucenedb index` to (re)build the index for one source. Returns (success, output)."""
    jar = jar_path or _LUCENEDB_JAR
    if not jar.exists():
        return False, f"lucenedb.jar not found at {jar} — run `mvn package` in LuceneDb/"

    args = [
        _java_bin(), "-Dfile.encoding=UTF-8", "-Dstdout.encoding=UTF-8", "-Dstderr.encoding=UTF-8",
        "-jar", str(jar),
        "index", str(source_dir),
        "--source", source_label,
        "--index-dir", str(index_dir),
    ]
    if graph_json:
        args += ["--graph", str(graph_json)]

    try:
        result = subprocess.run(
            args, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300,
        )
        output = (result.stdout or "") + (result.stderr or "")
        return result.returncode == 0, output.strip()
    except (subprocess.TimeoutExpired, FileNotFoundError, OSError, UnicodeDecodeError) as e:
        return False, str(e)


def stats(index_dir: str | Path, jar_path: Path | None = None) -> dict:
    jar = jar_path or _LUCENEDB_JAR
    idx = Path(index_dir)
    if not jar.exists() or not idx.exists():
        return {"available": False}
    try:
        result = subprocess.run(
            [_java_bin(), "-Dstdout.encoding=UTF-8", "-jar", str(jar), "doctor", "--index-dir", str(idx)],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30,
        )
        return {"available": True, "path": str(idx), "report": result.stdout.strip()}
    except (subprocess.TimeoutExpired, FileNotFoundError, OSError, UnicodeDecodeError):
        return {"available": True, "path": str(idx), "error": "doctor command failed"}
