---
name: usage
description: Report measured context and token usage.
disable-model-invocation: true
allowed-tools:
  - Bash(bash "${CLAUDE_PLUGIN_ROOT}/scripts/ud.sh":*)
  - Bash(bash ${CLAUDE_PLUGIN_ROOT}/scripts/ud.sh:*)
---
!`bash "${CLAUDE_PLUGIN_ROOT}/scripts/ud.sh" usage`

Relay this report as-is, keeping the "Measured" and "Estimated" labels. Run no other tools. For plan limits and remaining allowance refer the user to the native /usage command, and to /context for a breakdown of the context window.
