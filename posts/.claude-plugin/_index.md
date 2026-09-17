---
title: Claude Code Plugin Manifest
series: Inside the Wizard Plugin
published: false
tags: claudecode, ai, plugin, devtools
---

The `.claude-plugin/` directory is the manifest folder for Claude Code plugins. It contains metadata that tells Claude Code what the plugin is, its version, and its purpose. This single configuration file is all Claude Code needs to recognize and load the plugin into the IDE.

## plugin.json

The `plugin.json` file is the plugin's manifest — read by Claude Code on startup to identify the plugin by name, version, and description. It tells the IDE what this plugin does and how it will be invoked. This file is required for any Claude Code plugin to function.

```json
{
  "name": "wizard",
  "version": "1.0.0",
  "description": "Spec-driven task orchestrator: routes work through a mandatory spec -> plan -> code -> review pipeline (Blake/Archie/Quinn), with knowledge-graph context injection and per-task model tier selection. /wiz quick bypasses the pipeline for one-liners."
}
```

The manifest declares the plugin's three core attributes: name (the identifier used in commands like `/wiz`), version (following semantic versioning), and a description that summarizes its role and capabilities. When you invoke the `wizard` plugin from Claude Code, this manifest is what tells Claude Code that the command exists, what it does, and which version is installed. The description itself serves as the plugin's inline help.

[Back to main overview →](../index.md)
