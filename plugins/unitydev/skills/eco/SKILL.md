---
name: eco
description: ECO workflow (default): minimal context and tool calls.
argument-hint: [task]
disable-model-invocation: true
allowed-tools:
  - Bash(bash "${CLAUDE_PLUGIN_ROOT}/scripts/ud.sh":*)
  - Bash(bash ${CLAUDE_PLUGIN_ROOT}/scripts/ud.sh:*)
---
!`bash "${CLAUDE_PLUGIN_ROOT}/scripts/ud.sh" mode eco`

Use this mode rule from now on (it replaces rule 7 of the UnityDev rules). If a task follows, do it now: $ARGUMENTS
`ud` = `bash "${CLAUDE_PLUGIN_ROOT}/scripts/ud.sh"`
