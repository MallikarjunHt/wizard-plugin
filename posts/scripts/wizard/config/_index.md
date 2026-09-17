---
title: "Wizard Plugin Configuration Defaults"
series: "Inside the Wizard Plugin"
published: false
tags: claudecode, ai, plugin, devtools
---

The `scripts/wizard/config/` folder holds the default configuration that drives the wizard CLI and knowledge pipeline. These settings define how the orchestrator selects models, how the knowledge graph is built and queried, which specialist agents are enabled, and what tools and permissions are available out of the box.

### `default.json`

**Role:** This JSON file defines the default configuration loaded by the wizard CLI and Python knowledge pipeline when no local overrides are present. The wizard CLI reads this file at startup to set model selection strategy, knowledge graph paths and weights, tool permissions, and team role availability. Both the orchestrator (`wizard.md`) and specialist agents refer to these settings when deciding routing, model tier, and retrieval strategy.

```json
{
  "version": 1,
  "workingDirectory": "",
  "model": {
    "mode": "auto",
    "fixedModel": "claude-sonnet-4-6",
    "autoTiers": {
      "simple":  "claude-haiku-4-5-20251001",
      "medium":  "claude-sonnet-4-6",
      "complex": "claude-opus-4-8"
    }
  },
  "knowledge": {
    "graphPath": "graphify-out/graph.json",
    "autoQuery": true,
    "fallbackGlob": "**/*.{md,txt,java,ts,py}",
    "maxContextTokens": 6000,
    "weights": {
      "graph": 0.5,
      "qmd": 0.3,
      "relational": 0.2
    },
    "lucenedb": {
      "enabled": true,
      "indexDir": "lucenedb-index"
    },
    "relational": {
      "enabled": false,
      "graphPath": "wizard-knowledge/graph.json",
      "autoExtractLinks": true,
      "scanPaths": []
    },
    "reranker": {
      "enabled": false,
      "model": "zerank-2",
      "topN": 10
    }
  },
  "tools": {
    "permissionsConfigured": false,
    "globalAllowlist": []
  },
  "team": {
    "enabled": true,
    "roles": {
      "architect":   { "enabled": true,  "modelOverride": null },
      "seniorDev":   { "enabled": true,  "modelOverride": null },
      "javaDev":     { "enabled": true,  "modelOverride": null },
      "angularDev":  { "enabled": true,  "modelOverride": null },
      "uiDev":       { "enabled": true,  "modelOverride": null },
      "reactDev":    { "enabled": false, "modelOverride": null },
      "pythonDev":   { "enabled": false, "modelOverride": null },
      "devops":      { "enabled": false, "modelOverride": null },
      "qa":          { "enabled": true,  "modelOverride": null },
      "ba":          { "enabled": true,  "modelOverride": null },
      "dba":         { "enabled": true,  "modelOverride": null },
      "securityEng": { "enabled": false, "modelOverride": null }
    }
  }
}
```

**Explanation:** The config is organized into five main sections. The `model` section controls which Claude model the wizard uses: it defaults to `auto` mode, which routes tasks to haiku (simple), sonnet (medium), or opus (complex) based on estimated task complexity; alternatively, a fixed model can be pinned. The `knowledge` section configures the knowledge graph retrieval system: it loads from a built graph file, auto-queries when relevant, weights retrieval results from the knowledge graph, qualitative metadata, and relational sources, and optionally enables LuceneDB (fast full-text search index) or reranking to refine results. The `tools` section tracks whether tool permissions have been configured and maintains an allowlist; by default, no permissions are explicitly set. The `team` section enables or disables each specialist agent role and allows per-role model overrides — in this default setup, architect, senior dev, java dev, angular dev, UI dev, QA, BA, and DBA are enabled, while react dev, python dev, devops, and security are disabled.

---

**See also:**
- [Inside the Wizard Plugin](../../../index.md) — overview and series index
- [Scripts: Installation and CLI](../../_index.md) — parent folder (top-level install/uninstall entry points and wizard CLI package)
