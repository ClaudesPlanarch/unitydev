---
name: build
description: Implement a game feature.
argument-hint: <feature description>
disable-model-invocation: true
allowed-tools:
  - Bash(bash "${CLAUDE_PLUGIN_ROOT}/scripts/ud.sh":*)
  - Bash(bash ${CLAUDE_PLUGIN_ROOT}/scripts/ud.sh:*)
---
Feature: $ARGUMENTS

One pass, no restarts:
1. Recall: `ud recall <2-3 key terms>` (memory + code index in one call).
2. Locate the affected code with `ud find`/Grep; read only the relevant ranges.
3. Pick the mode by scope (ECO single file, BALANCED multi-file, MAX cross-system) and load only the matching unitydev domain skill(s).
4. Reuse existing systems and conventions; implement with targeted Edits; new scripts follow the project's namespaces, folders and asmdefs.
5. Validate: `ud errors` after Unity recompiles, or the static checks available; list what still needs testing in Play Mode.
6. Memory: `ud remember done "<feature>"` plus any decision or system worth keeping (one chained Bash call).
7. Reply: Implemented / Changed / Validation / Next.
Ask one concise question first only if an ambiguity would change the design; otherwise make a sensible assumption and state it.
`ud` = `bash "${CLAUDE_PLUGIN_ROOT}/scripts/ud.sh"`
