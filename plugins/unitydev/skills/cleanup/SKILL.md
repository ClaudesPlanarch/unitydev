---
name: cleanup
description: Remove duplicate and obsolete memory.
argument-hint: [--dry-run]
disable-model-invocation: true
allowed-tools:
  - Bash(bash "${CLAUDE_PLUGIN_ROOT}/scripts/ud.sh":*)
  - Bash(bash ${CLAUDE_PLUGIN_ROOT}/scripts/ud.sh:*)
---
!`bash "${CLAUDE_PLUGIN_ROOT}/scripts/ud.sh" cleanup --dry-run`

Above: what the deterministic cleanup would change. Arguments: $ARGUMENTS
Unless the arguments contain --dry-run, apply it with `ud cleanup`. For entries listed as possibly obsolete, check cheaply (Glob/Grep for the renamed file or type) and remove the truly obsolete ones with `ud forget "<unique substring>"` or update them with `ud remember`. If project.md is over budget, move detail bullets into architecture.md or systems.md.
Report in at most 6 lines.
`ud` = `bash "${CLAUDE_PLUGIN_ROOT}/scripts/ud.sh"`
