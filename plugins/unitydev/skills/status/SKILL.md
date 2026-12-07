---
name: status
description: Show project status and environment checks.
disable-model-invocation: true
allowed-tools:
  - Bash(bash "${CLAUDE_PLUGIN_ROOT}/scripts/ud.sh":*)
  - Bash(bash ${CLAUDE_PLUGIN_ROOT}/scripts/ud.sh:*)
---
!`bash "${CLAUDE_PLUGIN_ROOT}/scripts/ud.sh" status`
!`bash "${CLAUDE_PLUGIN_ROOT}/scripts/ud.sh" doctor`

Relay the status above concisely without running other tools. Mention only WARN lines from the checks.
