"""
Wizard config reader/writer for ~/.wizard/config.json
"""
from __future__ import annotations

import json
from pathlib import Path

CONFIG_PATH = Path.home() / ".wizard" / "config.json"


def load() -> dict:
    if not CONFIG_PATH.exists():
        return {}
    try:
        return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return {}


def save(config: dict) -> None:
    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    CONFIG_PATH.write_text(json.dumps(config, indent=2, ensure_ascii=False), encoding="utf-8")


def get_working_dir(config: dict) -> Path:
    wd = config.get("workingDirectory", ".")
    return Path(wd).expanduser().resolve()


def get_knowledge_cfg(config: dict) -> dict:
    return config.get("knowledge", {})


def merge_knowledge_defaults(cfg: dict) -> dict:
    defaults = {
        "graphPath": "graphify-out/graph.json",
        "autoQuery": True,
        "fallbackGlob": "**/*.{md,txt,java,ts,py}",
        "maxContextTokens": 6000,
        "weights": {"graph": 0.5, "qmd": 0.3, "relational": 0.2},
        "lucenedb": {"enabled": True, "indexDir": "lucenedb-index"},
        "relational": {"enabled": False, "graphPath": "wizard-knowledge/graph.json", "autoExtractLinks": True},
    }
    return {**defaults, **cfg}
