---
name: review
description: Review changed or named code for bugs and Unity pitfalls.
argument-hint: [path | system | diff]
disable-model-invocation: true
allowed-tools:
  - Bash(bash "${CLAUDE_PLUGIN_ROOT}/scripts/ud.sh":*)
  - Bash(bash ${CLAUDE_PLUGIN_ROOT}/scripts/ud.sh:*)
---
Scope: $ARGUMENTS
Empty scope: uncommitted changes (`git diff --stat`, then `git diff` per relevant file). A system name: locate it with `ud find`.
Check in order: correctness and null/fake-null; lifecycle and execution order; serialization safety (renamed fields, .meta, prefab references); per-frame allocations and hot-path cost; physics vs Update timing; editor-only code in runtime assemblies; API fit for the project's Unity version; consistency with conventions (`ud recall pref`).
Report only real findings, most severe first, at most ~10: `severity · file:line · issue · fix`. No praise or restated code. Change code only if the user asks.
`ud` = `bash "${CLAUDE_PLUGIN_ROOT}/scripts/ud.sh"`
